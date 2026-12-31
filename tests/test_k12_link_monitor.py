"""K12-LINK-MONITOR-001: tools/link_monitor.py (state machine, issues, state branch) and .github/workflows/k12-link-monitor.yml.
No sockets and no real GitHub: a fake GitHub API, an in-memory state store (plus a local bare git repo for the real store) and a fake runner
standing in for tools/nj_link_baseline.py."""
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import link_monitor as LM  # noqa: E402

WORKFLOW = os.path.join(ROOT, ".github", "workflows", "k12-link-monitor.yml")
SHA = "a1b2c3d4" * 5
TOKEN = "test-token-not-a-credential-xxxxxxxx"
A = "https://a.example/docs/one.pdf"
B = "https://b.example/two.csv"
PASS = ("PASS", [])
FAIL = ("FAIL", ["status 404"])
W403 = ("WARN", ["status 403 (chain 403)"])
TIMEOUT = ("WARN", ["timeout: re-run"])
SKIP = ("SKIP-ROBOTS", ["disallowed by robots.txt"])
MENTION = re.compile(r"@\w")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class FakeGitHub:
    def __init__(self):
        self.issues, self.labels, self.down = [], set(), False

    def _up(self):
        if self.down:
            raise LM.ApiError("GitHub is down")

    def issue(self, n):
        return self.issues[n - 1]

    def list_issues(self):
        self._up()
        return [{k: i[k] for k in ("number", "state", "title", "body")} for i in self.issues]

    def list_labels(self):
        self._up()
        return sorted(self.labels)

    def create_label(self, name, color, description):
        self._up()
        self.labels.add(name)

    def create_issue(self, title, body, labels):
        self._up()
        assert set(labels) <= self.labels, "labels are created before the issue"
        self.issues.append({"number": len(self.issues) + 1, "state": "open", "title": title, "body": body, "labels": list(labels),
                            "comments": [], "assignees": []})
        return len(self.issues)

    def comment(self, number, body):
        self._up()
        self.issue(number)["comments"].append(body)

    def set_state(self, number, state):
        self._up()
        self.issue(number)["state"] = state

    def texts(self):
        return [t for i in self.issues for t in [i["title"], i["body"], *i["comments"]]]


class MemStore:
    def __init__(self):
        self.files, self.saves = {}, []

    def load(self):
        return dict(self.files)

    def save(self, files, delete, message):
        for n in delete:
            self.files.pop(n, None)
        self.files.update(files)
        self.saves.append(message)


class Monitor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.site = os.path.join(self.tmp.name, "site")
        self.gh, self.store, self.argvs = FakeGitHub(), MemStore(), []
        self.t, self.started, self.rows, self.offline = datetime.datetime(2026, 11, 30, 9, 41, tzinfo=datetime.timezone.utc), False, {}, []
        self.out = ""

    def tearDown(self):
        self.tmp.cleanup()

    def runner(self, argv):
        self.argvs.append(argv)
        if self.rows is None:
            return 2
        urls = [{"url": u, "class": c, "status": "404" if c == "FAIL" else "", "final_url": u, "chain": [[u, "404"]], "reasons": list(r),
                 "checked_at_utc": "2026-11-30T09:41:00Z"} for u, (c, r) in sorted(self.rows.items())]
        count = lambda k: sum(1 for c, _ in self.rows.values() if c == k)  # noqa: E731
        doc = {"urls": urls, "summary": {"pass": count("PASS"), "warn": count("WARN"), "skip_robots": count("SKIP-ROBOTS"), "fail": count("FAIL")},
               "offline_problems": list(self.offline)}
        for flag, text in (("--json", json.dumps(doc, indent=2, sort_keys=True) + "\n"), ("--log", "log\n"), ("--report", "# report\n")):
            with open(argv[argv.index(flag) + 1], "w", encoding="utf-8") as fh:
                fh.write(text)
        return 1 if count("FAIL") else 0

    def go(self, rows, event="schedule", count="", days=7, offline=(), env=None, expect_rc=0):
        if self.started:
            self.t += datetime.timedelta(days=days)
        self.started, self.rows, self.offline = True, rows, list(offline)
        os.makedirs(os.path.join(self.site, "nj"), exist_ok=True)
        with open(os.path.join(self.site, "nj", "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<html><body>" + "".join(f'<a href="{u}">x</a>' for u in sorted(rows or {})) + "</body></html>")
        argv = ["--web-sha", SHA, "--event", event, "--count", count, "--repo", "o/r", "--root", self.site,
                "--json", os.path.join(self.tmp.name, "r.json"), "--log", os.path.join(self.tmp.name, "r.log"),
                "--report", os.path.join(self.tmp.name, "r.md")]
        env = {"GITHUB_TOKEN": TOKEN, "GITHUB_RUN_ID": "42", **(env or {})}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = LM.main(argv, env=env, api=self.gh, store=self.store, runner=self.runner, now=self.t)
        self.out += buf.getvalue()
        self.assertEqual(rc, expect_rc, buf.getvalue())
        return rc

    def state(self):
        return json.loads(self.store.files["state.json"])

    # --- the state machine ----------------------------------------------------------------------------------------------------------
    def test_fail_week1_none_week2_opens_week3_comments_pass_closes_fail_reopens(self):
        self.go({A: FAIL})
        self.assertEqual(self.gh.issues, [])  # week 1: streak 1, no issue; and the process exited 0 with a FAIL
        self.assertEqual(self.state()["urls"][A]["fail_streak"], 1)
        self.go({A: FAIL})
        self.assertEqual(len(self.gh.issues), 1)
        issue = self.gh.issue(1)
        self.assertEqual(issue["labels"], ["link-monitor", "link-dead"])
        self.assertEqual(issue["assignees"], [])
        self.assertTrue(issue["title"].startswith("[link-monitor] FAIL a.example one.pdf"), issue["title"])
        self.assertTrue(LM.url_marker(A) in issue["body"])
        self.assertRegex(LM.url_marker(A), r"^<!-- k12-link-monitor:url=[0-9a-f]{12} -->$")
        for want in (f"URL: {A}", "Pages citing it: 1 (example page: nj/index.html)", "Classification: FAIL", "Reasons: status 404",
                     f"Redirect chain: {A} (404)", "First failed: 2026-11-30", "Streak: 2 consecutive counted FAIL runs",
                     f"k12comp-web sha: {SHA}", "https://github.com/o/r/actions/runs/42"):
            self.assertIn(want, issue["body"])
        self.assertEqual(self.state()["urls"][A]["issue"], 1)
        self.assertEqual(self.gh.labels, set(LM.LABELS))  # created when missing
        self.assertEqual(issue["comments"], [])
        self.go({A: FAIL})
        self.assertEqual((len(self.gh.issues), len(issue["comments"])), (1, 1))
        self.go({A: PASS})
        self.assertEqual((issue["state"], len(issue["comments"])), ("closed", 2))
        self.assertIn("Recovered", issue["comments"][-1])
        self.assertEqual(self.state()["urls"][A]["fail_streak"], 0)
        self.go({A: FAIL})  # after recovery: the same issue comes back, no second issue
        self.assertEqual((len(self.gh.issues), issue["state"], len(issue["comments"])), (1, "open", 3))

    def test_three_unverified_runs_open_one_unverified_issue(self):
        self.go({A: W403})
        self.go({A: SKIP})
        self.assertEqual(self.gh.issues, [])
        self.go({A: TIMEOUT})
        self.assertEqual(len(self.gh.issues), 1)
        self.assertEqual(self.gh.issue(1)["labels"], ["link-monitor", "link-unverified"])
        self.assertTrue(self.gh.issue(1)["title"].startswith("[link-monitor] UNVERIFIED a.example one.pdf"))
        self.go({A: W403})
        self.assertEqual(len(self.gh.issues), 1)
        self.assertEqual(self.state()["urls"][A]["unverified_streak"], 4)
        self.go({A: PASS})
        self.assertEqual((self.gh.issue(1)["state"], self.state()["urls"][A]["unverified_streak"]), ("closed", 0))

    def test_two_weeks_of_warn_then_one_fail_is_not_dead(self):
        self.go({A: W403})
        self.go({A: W403})
        self.go({A: FAIL})
        self.assertEqual(self.gh.issues, [])
        u = self.state()["urls"][A]
        self.assertEqual((u["fail_streak"], u["unverified_streak"]), (1, 0))

    def test_offline_problems_open_one_drift_issue_at_once(self):
        problem = "FAIL no baseline row: https://x.example/y.pdf (on 1 pages, 0 api/data files, e.g. nj/index.html)"
        self.go({A: PASS}, offline=[problem])
        self.assertEqual(len(self.gh.issues), 1)
        self.assertEqual(self.gh.issue(1)["labels"], ["link-monitor", "link-baseline-drift"])
        self.assertIn(problem, self.gh.issue(1)["body"])
        self.assertEqual(self.state()["drift_issue"], 1)
        self.go({A: PASS}, offline=[problem])
        self.assertEqual((len(self.gh.issues), self.gh.issue(1)["state"]), (1, "open"))
        self.go({A: PASS})
        self.assertEqual(self.gh.issue(1)["state"], "closed")
        self.assertIn("Resolved", self.gh.issue(1)["comments"][-1])

    def test_drift_is_not_streak_based_so_a_manual_uncounted_run_opens_it(self):
        self.go({A: PASS}, event="workflow_dispatch", count="false", offline=["FAIL stale baseline row (on no page, JSON or data file): " + B])
        self.assertEqual(len(self.gh.issues), 1)

    def test_a_url_that_disappears_is_removed_and_its_issue_closed(self):
        self.go({A: FAIL, B: PASS})
        self.go({A: FAIL, B: PASS})
        self.assertEqual(self.gh.issue(1)["state"], "open")
        self.go({B: PASS})
        self.assertEqual(sorted(self.state()["urls"]), [B])
        self.assertEqual(self.gh.issue(1)["state"], "closed")
        self.assertIn("No longer cited", self.gh.issue(1)["comments"][-1])

    def test_one_issue_per_url(self):
        self.go({A: FAIL, B: FAIL})
        self.go({A: FAIL, B: FAIL})
        self.assertEqual(len(self.gh.issues), 2)
        self.assertEqual(len({LM.MARKER_RE.search(i["body"]).group(0) for i in self.gh.issues}), 2)

    # --- counting ---------------------------------------------------------------------------------------------------------------------
    def test_uncounted_manual_runs_leave_streaks_and_open_nothing(self):
        self.go({A: FAIL})  # counted (schedule)
        first = self.state()["last_counted_run_utc"]
        self.go({A: FAIL}, event="workflow_dispatch", count="false", days=1)
        self.assertEqual(self.state()["urls"][A]["fail_streak"], 1)
        self.go({A: FAIL}, event="workflow_dispatch", count="true", days=1)  # count=true, but 2 days after the last counted run
        self.assertEqual(self.state()["urls"][A]["fail_streak"], 1)
        self.assertEqual((self.state()["last_counted_run_utc"], self.gh.issues), (first, []))
        self.assertTrue(self.state()["last_run_utc"] > first)  # still a run: state, latest.md and a run file are written
        self.assertTrue(self.store.files["latest.md"].startswith("links: 0/1, FAIL streaks 1, open issues 0, last run 2026-12-02 ET\n"))
        self.assertIn("runs/2026-12-02.md", self.store.files)
        self.go({A: FAIL}, event="workflow_dispatch", count="true", days=4)  # exactly 6 days after the counted run: counts
        self.assertEqual(self.state()["urls"][A]["fail_streak"], 2)
        self.assertEqual(len(self.gh.issues), 1)

    def test_scheduled_runs_always_count(self):
        self.go({A: FAIL})
        self.go({A: FAIL}, days=1)
        self.assertEqual(len(self.gh.issues), 1)

    def test_counting_rule_unit(self):
        t = datetime.datetime(2026, 11, 30, tzinfo=datetime.timezone.utc)
        old, recent = LM.iso(t - datetime.timedelta(days=6)), LM.iso(t - datetime.timedelta(days=5, hours=23))
        self.assertTrue(LM.counts_this_run("schedule", "", recent, t))
        self.assertFalse(LM.counts_this_run("workflow_dispatch", "", old, t))
        self.assertFalse(LM.counts_this_run("workflow_dispatch", "false", old, t))
        self.assertFalse(LM.counts_this_run("workflow_dispatch", "true", recent, t))
        self.assertTrue(LM.counts_this_run("workflow_dispatch", "true", old, t))
        self.assertTrue(LM.counts_this_run("workflow_dispatch", "true", None, t))

    # --- issues -----------------------------------------------------------------------------------------------------------------------
    def test_dedupe_is_by_marker_even_after_a_title_edit(self):
        self.go({A: FAIL})
        self.go({A: FAIL})
        self.gh.issue(1)["title"] = "renamed by a person"
        self.go({A: FAIL})
        self.assertEqual(len(self.gh.issues), 1)
        self.assertEqual(len(self.gh.issue(1)["comments"]), 1)

    def test_an_api_outage_still_writes_state_and_the_next_run_catches_up(self):
        self.go({A: FAIL})
        self.gh.down = True
        self.go({A: FAIL})
        self.assertEqual(self.gh.issues, [])
        self.assertEqual((self.state()["urls"][A]["fail_streak"], self.state()["urls"][A]["issue"], self.state()["status"]), (2, None, "ok"))
        self.assertIn("sync problem", self.store.files["latest.md"])
        self.gh.down = False
        self.go({A: FAIL})
        self.assertEqual(len(self.gh.issues), 1)
        self.assertEqual(self.state()["urls"][A]["issue"], 1)
        self.go({A: FAIL})
        self.assertEqual(len(self.gh.issues), 1)  # idempotent by marker

    def test_no_at_mentions_anywhere(self):
        weird = "https://user@a.example/p@q.pdf"
        self.go({weird: ("FAIL", ["contact me@host or @someone"])}, offline=["FAIL no baseline row: https://u@x.example/@y"])
        self.go({weird: ("FAIL", ["contact me@host or @someone"])}, offline=["FAIL no baseline row: https://u@x.example/@y"])
        self.go({weird: ("FAIL", ["contact me@host or @someone"])})
        self.assertEqual(len(self.gh.issues), 2)
        for text in self.gh.texts() + [self.store.files["latest.md"]]:
            self.assertIsNone(MENTION.search(text), text)

    # --- state, reports, errors -------------------------------------------------------------------------------------------------------
    def test_state_json_schema_and_the_recorded_sha(self):
        self.go({A: FAIL, B: PASS})
        s = self.state()
        self.assertEqual(sorted(s), sorted(["version", "last_run_utc", "last_counted_run_utc", "web_sha", "status", "summary", "urls", "drift_issue"]))
        self.assertEqual((s["version"], s["status"], s["web_sha"], s["drift_issue"]), (1, "ok", SHA, None))
        self.assertEqual(s["summary"], {"pass": 1, "warn": 0, "skip_robots": 0, "fail": 1, "offline_problems": 0})
        self.assertEqual(sorted(s["urls"][A]), sorted(["class", "reasons", "final_url", "status", "fail_streak", "unverified_streak",
                                                       "first_fail_utc", "issue"]))
        self.assertEqual((s["urls"][A]["class"], s["urls"][A]["first_fail_utc"]), ("FAIL", "2026-11-30T09:41:00Z"))
        self.assertEqual(s["last_run_utc"], s["last_counted_run_utc"])
        self.assertRegex(s["last_run_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_latest_md_one_line_and_open_issue_numbers(self):
        self.go({A: FAIL, B: PASS})
        self.go({A: FAIL, B: PASS})
        text = self.store.files["latest.md"]
        self.assertEqual(text.splitlines()[0], "links: 1/2, FAIL streaks 1, open issues 1, last run 2026-12-07 ET")
        self.assertIn("open issues: #1", text)
        self.assertIn(f"k12comp-web sha: {SHA}", text)

    def test_prune_runs(self):
        names = [f"runs/2026-{m:02d}-{d:02d}.md" for m in (1, 2) for d in range(1, 16)] + ["state.json", "latest.md"]
        gone = LM.prune_runs(names)
        self.assertEqual(gone, [f"runs/2026-01-{d:02d}.md" for d in range(1, 5)])
        self.assertEqual(LM.prune_runs(names[:26]), [])

    def test_a_run_prunes_the_state_branch_to_26_run_files(self):
        for i in range(1, 27):
            self.store.files[f"runs/2026-06-{i:02d}.md"] = "old\n"
        self.go({A: PASS})
        runs = sorted(n for n in self.store.files if n.startswith("runs/"))
        self.assertEqual(len(runs), 26)
        self.assertNotIn("runs/2026-06-01.md", runs)
        self.assertIn("runs/2026-11-30.md", runs)

    def test_a_forced_crash_writes_monitor_error_and_exits_1(self):
        self.go({A: FAIL})
        before = self.state()
        self.go({A: FAIL}, env={LM.CRASH_ENV: "1"}, expect_rc=1)
        s = self.state()
        self.assertEqual(s["status"], "monitor-error")
        self.assertEqual(s["urls"], before["urls"])
        self.assertTrue(s["last_run_utc"] > before["last_run_utc"])
        self.assertTrue(self.store.files["latest.md"].startswith("links: monitor-error"))
        self.assertIn("monitor-error", self.out)
        self.assertEqual(self.gh.issues, [])

    def test_a_tool_that_writes_no_json_is_a_monitor_error(self):
        self.go(None, expect_rc=1)
        self.assertEqual(self.state()["status"], "monitor-error")

    def test_the_tool_is_run_live_with_recheck_and_never_writes_the_baseline(self):
        self.go({A: PASS})
        argv = self.argvs[0]
        self.assertEqual(os.path.basename(argv[1]), "nj_link_baseline.py")
        self.assertIn("--live", argv)
        self.assertEqual(argv[argv.index("--recheck-after") + 1], "60")
        for flag in ("--json", "--log", "--report"):
            self.assertIn(flag, argv)
        self.assertNotIn("--write-baseline", argv)
        self.assertNotIn("--write-baseline", read(os.path.join(ROOT, "tools", "link_monitor.py")))

    def test_the_token_is_never_printed_stored_or_sent_to_a_runner(self):
        self.go({A: FAIL})
        self.go({A: FAIL}, env={LM.CRASH_ENV: "1"}, expect_rc=1)
        blobs = [self.out, *self.gh.texts(), *self.store.files.values(), json.dumps(self.argvs)]
        for b in blobs:
            self.assertNotIn(TOKEN, b)
        self.assertEqual(LM.redact(f"x {TOKEN} y", {"GITHUB_TOKEN": TOKEN}), "x *** y")

    def test_the_real_store_never_puts_the_token_in_a_command_or_url(self):
        store = LM.GitStateStore("https://github.com/o/r.git", {"GITHUB_TOKEN": TOKEN})
        seen = []

        def fake_run(argv, **kw):
            seen.append((argv, kw["env"]))
            return subprocess.CompletedProcess(argv, 0, "refs/heads/link-monitor-state\n", "")
        with mock.patch.object(LM.subprocess, "run", fake_run), tempfile.TemporaryDirectory() as wd:
            store.checkout(wd)
        self.assertTrue(seen)
        for argv, env in seen:
            self.assertNotIn(TOKEN, " ".join(argv))
            self.assertIn("http.extraHeader", env["GIT_CONFIG_KEY_0"])
        self.assertIn(["git", "remote", "add", "origin", "https://github.com/o/r.git"], [a for a, _ in seen])

    def test_the_api_client_needs_a_token_before_it_touches_the_network(self):
        with self.assertRaises(LM.ApiError):
            LM.GitHubApi("http://127.0.0.1:9", "o/r", None).call("GET", "/x")


class RealStateStore(unittest.TestCase):
    """The real store against a local bare repository (no network)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bare = os.path.join(self.tmp.name, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", self.bare], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def refs(self):
        return subprocess.run(["git", "-C", self.bare, "for-each-ref", "--format=%(refname)"], capture_output=True, text=True,
                              check=True).stdout.split()

    def test_creates_the_orphan_branch_then_fast_forwards_it(self):
        store = LM.GitStateStore(self.bare, {})
        self.assertEqual(store.load(), {})
        store.save({"state.json": "{}\n", "runs/2026-01-01.md": "a\n"}, [], "first")
        self.assertEqual(self.refs(), ["refs/heads/link-monitor-state"])  # nothing else is ever pushed
        self.assertEqual(store.load(), {"state.json": "{}\n", "runs/2026-01-01.md": "a\n"})
        store.save({"state.json": "{\"a\":1}\n", "latest.md": "x\n"}, ["runs/2026-01-01.md"], "second")
        self.assertEqual(store.load(), {"state.json": "{\"a\":1}\n", "latest.md": "x\n"})
        self.assertEqual(self.refs(), ["refs/heads/link-monitor-state"])
        count = subprocess.run(["git", "-C", self.bare, "rev-list", "--count", "link-monitor-state"], capture_output=True, text=True).stdout
        self.assertEqual(count.strip(), "2")
        parents = subprocess.run(["git", "-C", self.bare, "rev-list", "--max-parents=0", "link-monitor-state"], capture_output=True, text=True).stdout
        self.assertEqual(len(parents.split()), 1)  # one root: an orphan branch

    def test_a_rejected_push_is_refetched_and_retried_once(self):
        other = LM.GitStateStore(self.bare, {})
        other.save({"state.json": "{}\n"}, [], "seed")

        class Racing(LM.GitStateStore):
            rounds = 1

            def before_push(self, attempt):
                if attempt <= self.rounds:
                    other.save({"latest.md": f"racer {attempt}\n"}, [], "racer")
        store = Racing(self.bare, {})
        store.save({"state.json": "{\"mine\":1}\n"}, [], "mine")
        self.assertEqual(store.load(), {"state.json": "{\"mine\":1}\n", "latest.md": "racer 1\n"})
        Racing.rounds = 2
        with self.assertRaises(LM.StateError):
            store.save({"state.json": "{\"mine\":2}\n"}, [], "mine again")


# --- the workflow file (text checks: stdlib only, no YAML parser) ---------------------------------------------------------------------
def block(text, key):
    """The lines of the top-level `key:` block."""
    lines, out, on = text.splitlines(), [], False
    for ln in lines:
        if re.match(r"^\S", ln):
            on = ln.startswith(key + ":")
            continue
        if on and ln.strip():
            out.append(ln)
    return out


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(WORKFLOW)

    def test_triggers_are_schedule_and_dispatch_only(self):
        keys = [m.group(1) for ln in block(self.text, "on") for m in [re.match(r"^  (\w+):", ln)] if m]
        self.assertEqual(keys, ["schedule", "workflow_dispatch"])
        self.assertEqual(re.findall(r"cron: (.*)", self.text), ['"41 9 * * 1"'])
        self.assertRegex(self.text, r"inputs:\n\s+count:\n(\s+\w+: .*\n)*?\s+type: boolean\n(\s+\w+: .*\n)*?\s+default: false\n")
        self.assertEqual(len(re.findall(r"^\s+\w+:\n\s+description:", self.text, re.M)), 1)  # count is the only input

    def test_permissions_concurrency_runner_and_timeout(self):
        self.assertEqual([ln.strip() for ln in block(self.text, "permissions")], ["contents: write", "issues: write"])
        self.assertEqual([ln.strip() for ln in block(self.text, "concurrency")], ["group: k12-link-monitor", "cancel-in-progress: false"])
        self.assertEqual(re.findall(r"timeout-minutes: (\d+)", self.text), ["10"])
        self.assertEqual(re.findall(r"runs-on: (.*)", self.text), ["ubuntu-latest"])
        self.assertNotIn("self-hosted", self.text)

    def test_no_secrets_no_token_echo_no_forbidden_flags(self):
        self.assertNotIn("secrets.", self.text)
        self.assertNotIn("K12_DATA_READ_TOKEN", self.text)
        self.assertNotIn("echo", self.text)
        self.assertNotIn("set -x", self.text)
        self.assertNotRegex(self.text, r"(?i)(echo|printf|print)[^\n]*(token|GH_|GITHUB_)")
        self.assertNotIn("--live", self.text)
        self.assertNotIn("--write-baseline", self.text)
        self.assertNotRegex(self.text, r"(?m)^\s+token:")  # checkout takes no token input

    def test_the_step_runs_the_orchestrator_with_the_exact_sha(self):
        self.assertEqual(re.findall(r"python3 (\S+)", self.text), ["tools/link_monitor.py"])
        self.assertIn('WEB_SHA="$(git rev-parse HEAD)"', self.text)
        self.assertIn('--web-sha "$WEB_SHA"', self.text)
        self.assertIn("EVENT_NAME: ${{ github.event_name }}", self.text)
        self.assertIn("COUNT_INPUT: ${{ inputs.count }}", self.text)
        self.assertIn("actions/checkout@v4", self.text)
        self.assertIn("persist-credentials: false", self.text)

    def test_the_request_log_is_a_seven_day_artifact_even_after_a_crash(self):
        i = self.text.index("actions/upload-artifact@v4")
        step = self.text[self.text.rindex("- name:", 0, i):]
        self.assertIn("if: always()", step)
        self.assertIn("retention-days: 7", step)
        self.assertIn("link-monitor-requests.log", step)

    def test_the_monitor_is_one_new_workflow_file(self):
        names = sorted(os.listdir(os.path.dirname(WORKFLOW)))
        self.assertEqual(names, ["ci.yml", "jekyll-build.yml", "k12-link-monitor.yml", "release-build.yml", "wa-site.yml"])  # K12-WA-SITE-001


if __name__ == "__main__":
    unittest.main()
