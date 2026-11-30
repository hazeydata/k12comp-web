#!/usr/bin/env python3
"""K12-LINK-MONITOR-001: weekly link monitor orchestrator (stdlib only). See docs/link-monitor.md.

Runs tools/nj_link_baseline.py in live mode with a recheck pass (never the baseline-writing mode), reads its JSON, advances per-URL streaks
on counted runs, syncs one GitHub issue per URL (marker-based, idempotent) and writes state.json, latest.md and runs/YYYY-MM-DD.md to the
orphan branch link-monitor-state of this repo (a fast-forward push; no other branch is ever pushed).

Exit code: 0 whenever the monitor ran to completion, findings or not. Only a crash of the monitor code exits 1, after a best-effort
state.json with status "monitor-error". GITHUB_TOKEN / GH_TOKEN come from the environment only and are never printed or put in a URL.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "nj_link_baseline.py")
BRANCH = "link-monitor-state"
KEEP_RUNS = 26
COUNT_GAP_DAYS = 6
FAIL_WEEKS = 2
UNVERIFIED_WEEKS = 3
RECHECK_S = 60
LABELS = {"link-monitor": ("0e8a16", "K12 link monitor"), "link-dead": ("b60205", "Cited link is dead"),
          "link-unverified": ("fbca04", "Cited link could not be verified"),
          "link-baseline-drift": ("5319e7", "Link baseline out of step with the tree")}
DRIFT_MARKER = "<!-- k12-link-monitor:drift -->"
MARKER_RE = re.compile(r"<!-- k12-link-monitor:(url=[0-9a-f]{12}|drift) -->")
CRASH_ENV = "K12_LINK_MONITOR_TEST_CRASH"


class ApiError(Exception):
    pass


class StateError(Exception):
    pass


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)


def et_date(dt):
    try:
        import zoneinfo
        return dt.astimezone(zoneinfo.ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
    except Exception:
        return (dt - datetime.timedelta(hours=5)).strftime("%Y-%m-%d")


def redact(text, env):
    for k in ("GITHUB_TOKEN", "GH_TOKEN"):
        if env.get(k):
            text = text.replace(env[k], "***")
    return text


def no_mentions(text):
    return text.replace("@", "@​")


def url_marker(url):
    return f"<!-- k12-link-monitor:url={hashlib.sha256(url.encode('utf-8')).hexdigest()[:12]} -->"


def is_true(v):
    return str(v or "").strip().lower() in ("true", "1", "yes")


def counts_this_run(event, count_flag, last_counted, now):
    """OQ-6: a scheduled run always counts; a manual run counts only with count=true and >= 6 days after the last counted run."""
    if event == "schedule":
        return True
    if not is_true(count_flag):
        return False
    return not last_counted or now - parse_iso(last_counted) >= datetime.timedelta(days=COUNT_GAP_DAYS)


def prune_runs(names, keep=KEEP_RUNS):
    """Run files (runs/YYYY-MM-DD.md) to delete so that only the newest `keep` remain."""
    runs = sorted(n for n in names if re.fullmatch(r"runs/\d{4}-\d\d-\d\d\.md", n))
    return runs[:-keep] if len(runs) > keep else []


# --- state ------------------------------------------------------------------------------------------------------------------------------
def new_state():
    return {"version": 1, "last_run_utc": None, "last_counted_run_utc": None, "web_sha": None, "status": "ok",
            "summary": {"pass": 0, "warn": 0, "skip_robots": 0, "fail": 0, "offline_problems": 0}, "urls": {}, "drift_issue": None}


def update_state(prev, result, counted, now, web_sha):
    """The next state.json from the previous one and the tool's JSON. Streaks move only on a counted run."""
    state = new_state()
    state.update(last_run_utc=iso(now), last_counted_run_utc=iso(now) if counted else prev.get("last_counted_run_utc"),
                 web_sha=web_sha, drift_issue=prev.get("drift_issue"))
    s = result["summary"]
    state["summary"] = {"pass": s["pass"], "warn": s["warn"], "skip_robots": s["skip_robots"], "fail": s["fail"],
                        "offline_problems": len(result["offline_problems"])}
    for r in result["urls"]:
        old = prev.get("urls", {}).get(r["url"], {})
        fail, unv, first = old.get("fail_streak", 0), old.get("unverified_streak", 0), old.get("first_fail_utc")
        if counted:
            was_clean = fail + unv == 0
            if r["class"] == "PASS":
                fail, unv, first = 0, 0, None
            elif r["class"] == "FAIL":
                fail, unv = fail + 1, 0
            else:
                fail, unv = 0, unv + 1
            if r["class"] != "PASS" and (was_clean or not first):
                first = iso(now)
        state["urls"][r["url"]] = {"class": r["class"], "reasons": r["reasons"], "final_url": r["final_url"], "status": r["status"],
                                   "fail_streak": fail, "unverified_streak": unv, "first_fail_utc": first, "issue": old.get("issue")}
    return state


# --- GitHub issues ----------------------------------------------------------------------------------------------------------------------
class GitHubApi:
    def __init__(self, base, repo, token):
        self.base, self.repo, self.token = base.rstrip("/"), repo, token

    def call(self, method, path, body=None):
        if not self.token:
            raise ApiError("no GITHUB_TOKEN in the environment")
        req = urllib.request.Request(self.base + path, method=method, data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                                              "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "k12comp-link-monitor",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            raise ApiError(f"{method} {path}: HTTP {e.code}")
        except (urllib.error.URLError, OSError) as e:
            raise ApiError(f"{method} {path}: {type(e).__name__}")
        return json.loads(data) if data else None

    def pages(self, path):
        out, n = [], 1
        while True:
            chunk = self.call("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={n}")
            out += chunk
            if len(chunk) < 100:
                return out
            n += 1

    def list_issues(self):
        raw = self.pages(f"/repos/{self.repo}/issues?labels=link-monitor&state=all")
        return [{"number": i["number"], "state": i["state"], "title": i["title"], "body": i.get("body") or ""}
                for i in raw if "pull_request" not in i]

    def list_labels(self):
        return [x["name"] for x in self.pages(f"/repos/{self.repo}/labels")]

    def create_label(self, name, color, description):
        self.call("POST", f"/repos/{self.repo}/labels", {"name": name, "color": color, "description": description})

    def create_issue(self, title, body, labels):
        return self.call("POST", f"/repos/{self.repo}/issues", {"title": title, "body": body, "labels": labels})["number"]

    def comment(self, number, body):
        self.call("POST", f"/repos/{self.repo}/issues/{number}/comments", {"body": body})

    def set_state(self, number, state):
        self.call("PATCH", f"/repos/{self.repo}/issues/{number}", {"state": state})


def issue_title(kind, url):
    p = urllib.parse.urlsplit(url)
    tail = (p.path.rstrip("/").rsplit("/", 1)[-1] or "/")[:50]
    return no_mentions(f"[link-monitor] {kind} {p.hostname} {tail}")


def url_body(url, entry, detail, info, ctx):
    chain = " -> ".join(f"{u} ({s})" for u, s in detail.get("chain", [])) or "none"
    streak = (f"{entry['fail_streak']} consecutive counted FAIL runs" if entry["class"] == "FAIL"
              else f"{entry['unverified_streak']} consecutive counted unverified runs")
    first = entry.get("first_fail_utc") or "n/a"
    lines = [f"- URL: {url}", f"- Pages citing it: {info.get('pages', 0)} (example page: {info.get('example', 'n/a')})",
             f"- Classification: {entry['class']}", f"- Reasons: {'; '.join(entry['reasons']) or 'none'}",
             f"- Redirect chain: {chain}", f"- First failed: {first[:10] if first != 'n/a' else first}", f"- Streak: {streak}",
             f"- k12comp-web sha: {ctx['web_sha']}", f"- Run: {ctx['run_link']}"]
    return no_mentions("\n".join(lines)) + "\n\n" + url_marker(url) + "\n"


class IssueSync:
    """One issue per URL, found by its hidden marker (a renamed title does not matter). Every call may raise ApiError; the caller keeps going."""

    def __init__(self, api, ctx):
        self.api, self.ctx = api, ctx
        self.by_marker, self.labels_ready = {}, False

    def load(self):
        for i in sorted(self.api.list_issues(), key=lambda i: (i["state"] != "open", i["number"])):
            m = MARKER_RE.search(i["body"])
            if m:
                self.by_marker.setdefault(m.group(0), i)

    def ensure_labels(self):
        if not self.labels_ready:
            have = set(self.api.list_labels())
            for name, (color, desc) in LABELS.items():
                if name not in have:
                    self.api.create_label(name, color, desc)
            self.labels_ready = True

    def open_issue(self, marker, title, body, labels):
        self.ensure_labels()
        n = self.api.create_issue(title, body, ["link-monitor", *labels])
        self.by_marker[marker] = {"number": n, "state": "open", "title": title, "body": body}
        return n

    def comment(self, issue, text, state=None):
        self.api.comment(issue["number"], no_mentions(text))
        if state:
            self.api.set_state(issue["number"], state)
            issue["state"] = state

    def sync_url(self, url, entry, detail, info):
        marker, issue, cls = url_marker(url), self.by_marker.get(url_marker(url)), entry["class"]
        run = self.ctx["run_link"]
        if cls == "FAIL":
            if issue is None:
                if entry["fail_streak"] >= FAIL_WEEKS:
                    self.open_issue(marker, issue_title("FAIL", url), url_body(url, entry, detail, info, self.ctx), ["link-dead"])
            elif issue["state"] == "closed":
                self.comment(issue, f"Failing again (FAIL streak {entry['fail_streak']}): {'; '.join(entry['reasons'])}. Run: {run}", "open")
            else:
                self.comment(issue, f"Still failing, FAIL streak {entry['fail_streak']}: {'; '.join(entry['reasons'])}. Run: {run}")
        elif cls == "PASS":
            if issue and issue["state"] == "open":
                self.comment(issue, f"Recovered: the link passes again. Run: {run}", "closed")
        elif entry["unverified_streak"] >= UNVERIFIED_WEEKS:
            if issue is None:
                self.open_issue(marker, issue_title("UNVERIFIED", url), url_body(url, entry, detail, info, self.ctx), ["link-unverified"])
            elif issue["state"] == "closed":
                self.comment(issue, f"Unverified again ({entry['unverified_streak']} counted runs). Run: {run}", "open")
        return self.by_marker.get(marker, {}).get("number", entry.get("issue"))

    def close_gone(self, url):
        issue = self.by_marker.get(url_marker(url))
        if issue and issue["state"] == "open":
            self.comment(issue, "No longer cited: the URL is gone from the scanned tree and the baseline.", "closed")

    def sync_drift(self, problems):
        issue = self.by_marker.get(DRIFT_MARKER)
        if problems:
            shown = "\n".join(f"- {p}" for p in problems[:50]) + (f"\n- ... and {len(problems) - 50} more" if len(problems) > 50 else "")
            body = no_mentions(f"The link baseline and the tree disagree ({len(problems)} problem(s)):\n\n{shown}\n\n"
                               f"- k12comp-web sha: {self.ctx['web_sha']}\n- Run: {self.ctx['run_link']}") + "\n\n" + DRIFT_MARKER + "\n"
            if issue is None:
                self.open_issue(DRIFT_MARKER, "[link-monitor] BASELINE DRIFT", body, ["link-baseline-drift"])
            elif issue["state"] == "closed":
                self.comment(issue, f"Baseline drift again ({len(problems)} problem(s)). Run: {self.ctx['run_link']}", "open")
        elif issue and issue["state"] == "open":
            self.comment(issue, f"Resolved: the baseline matches the tree. Run: {self.ctx['run_link']}", "closed")
        return self.by_marker.get(DRIFT_MARKER, {}).get("number")

    def open_numbers(self):
        return sorted(i["number"] for i in self.by_marker.values() if i["state"] == "open")


def sync_issues(api, state, prev, result, counted, info, ctx):
    """Updates state in place (issue numbers). Returns (open issue numbers by marker, error messages). An API failure never aborts the run."""
    sync, errors = IssueSync(api, ctx), []
    details = {r["url"]: r for r in result["urls"]}
    try:
        sync.load()
    except ApiError as e:
        known = sorted({u["issue"] for u in state["urls"].values() if u["issue"]} | ({state["drift_issue"]} if state["drift_issue"] else set()))
        return known, [f"issue list failed ({e}); issue sync retried next run"]

    def attempt(label, fn):
        try:
            return fn()
        except ApiError as e:
            errors.append(f"{label}: {e}; retried next run")
        return None
    for url in sorted(set(prev.get("urls", {})) - set(state["urls"])):
        attempt(f"close {url}", lambda url=url: sync.close_gone(url))
    if counted:
        for url, entry in state["urls"].items():
            n = attempt(url, lambda url=url, entry=entry: sync.sync_url(url, entry, details.get(url, {}), info.get(url, {})))
            entry["issue"] = n if n else entry["issue"]
    drift = attempt("drift", lambda: sync.sync_drift(result["offline_problems"]))
    state["drift_issue"] = drift if drift else state["drift_issue"]
    return sync.open_numbers(), errors


# --- state branch -----------------------------------------------------------------------------------------------------------------------
class GitStateStore:
    """The orphan branch link-monitor-state of this repo. Files are overwritten wholesale; the push is a fast-forward of that one branch."""

    def __init__(self, remote, env):
        self.remote, self.env = remote, env

    def git(self, wd, *args, check=True):
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        token = self.env.get("GITHUB_TOKEN") or self.env.get("GH_TOKEN")
        if token and self.remote.startswith("https://"):
            basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.extraHeader", GIT_CONFIG_VALUE_0=f"Authorization: Basic {basic}")
        p = subprocess.run(["git", *args], cwd=wd, env=env, capture_output=True, text=True)
        if check and p.returncode:
            raise StateError(redact(f"git {args[0]} failed: {p.stderr.strip()[-300:]}", self.env))
        return p

    def checkout(self, wd):
        """Fresh clone state in wd: the remote branch's head, or an empty orphan branch when it does not exist yet. True when it exists."""
        self.git(wd, "init", "-q", "-b", BRANCH)
        self.git(wd, "remote", "add", "origin", self.remote)
        heads = self.git(wd, "ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}").stdout.strip()
        if not heads:
            return False
        self.git(wd, "fetch", "-q", "origin", BRANCH)
        self.git(wd, "checkout", "-q", "-B", BRANCH, "FETCH_HEAD")
        return True

    def load(self):
        wd = tempfile.mkdtemp(prefix="k12-link-state-")
        try:
            files = {}
            if self.checkout(wd):
                for d, dirs, names in os.walk(wd):
                    dirs[:] = [x for x in dirs if x != ".git"]
                    for n in names:
                        p = os.path.join(d, n)
                        with open(p, encoding="utf-8") as fh:
                            files[os.path.relpath(p, wd).replace(os.sep, "/")] = fh.read()
            return files
        finally:
            shutil.rmtree(wd, ignore_errors=True)

    def before_push(self, attempt):
        """Test seam: nothing."""

    def attempt(self, n, files, delete, message):
        wd = tempfile.mkdtemp(prefix="k12-link-state-")
        try:
            self.checkout(wd)
            for name in delete:
                if os.path.exists(os.path.join(wd, name)):
                    os.remove(os.path.join(wd, name))
            for name, text in files.items():
                p = os.path.join(wd, *name.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
            self.git(wd, "add", "-A")
            self.git(wd, "-c", "user.name=k12-link-monitor", "-c", "user.email=k12-link-monitor@users.noreply.github.com",
                     "commit", "-q", "--allow-empty", "-m", message)
            self.before_push(n)
            return self.git(wd, "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}", check=False).returncode == 0
        finally:
            shutil.rmtree(wd, ignore_errors=True)

    def save(self, files, delete, message):
        """Push files (and the deletions) as one commit. A rejected push is re-fetched, re-applied and retried once, then StateError."""
        for n in (1, 2):
            if self.attempt(n, files, delete, message):
                return
        raise StateError(f"push to {BRANCH} was rejected twice")


# --- reports ----------------------------------------------------------------------------------------------------------------------------
def latest_text(state, open_numbers, counted, ctx, errors):
    urls = state["urls"]
    now = parse_iso(state["last_run_utc"])
    head = (f"links: {sum(1 for u in urls.values() if u['class'] == 'PASS')}/{len(urls)}, "
            f"FAIL streaks {sum(1 for u in urls.values() if u['fail_streak'] > 0)}, open issues {len(open_numbers)}, last run {et_date(now)} ET")
    lines = [head, "", "# k12comp-web link monitor", "",
             f"- status: {state['status']}", f"- last run (UTC): {state['last_run_utc']} ({'counted' if counted else 'not counted'})",
             f"- last counted run (UTC): {state['last_counted_run_utc'] or 'never'}", f"- k12comp-web sha: {state['web_sha']}",
             f"- run: {ctx['run_link']}",
             "- summary: " + ", ".join(f"{k} {v}" for k, v in state["summary"].items()),
             "- open issues: " + (", ".join(f"#{n}" for n in open_numbers) or "none")]
    lines += [f"- sync problem: {e}" for e in errors]
    bad = [(u, e) for u, e in sorted(urls.items()) if e["class"] != "PASS"]
    if bad:
        lines += ["", "| class | fail streak | unverified streak | issue | url | reasons |", "|---|---|---|---|---|---|"]
        lines += [f"| {e['class']} | {e['fail_streak']} | {e['unverified_streak']} | {('#' + str(e['issue'])) if e['issue'] else ''} | {u} | "
                  f"{'; '.join(e['reasons'])} |" for u, e in bad]
    return no_mentions("\n".join(lines)) + "\n"


def record_error(store, now, web_sha, message, env):
    """Best effort: state.json status monitor-error (and a one-line latest.md). Never raises."""
    try:
        files = store.load()
        state = json.loads(files["state.json"]) if "state.json" in files else new_state()
        state.update(status="monitor-error", last_run_utc=iso(now), web_sha=web_sha)
        text = f"links: monitor-error, last run {et_date(now)} ET\n\n{no_mentions(redact(message, env))}\n"
        store.save({"state.json": json.dumps(state, indent=2, sort_keys=True) + "\n", "latest.md": text}, [], "link monitor: monitor-error")
    except Exception:
        pass


def default_runner(argv):
    return subprocess.run(argv, check=False).returncode


def pages_info(root):
    try:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import nj_link_baseline as L
        s = L.scan(root)
        return {u: {"pages": len(e["pages"]), "example": (sorted(e["pages"]) or sorted(e["files"]) or ["n/a"])[0]} for u, e in s["urls"].items()}
    except Exception:
        return {}


def run(a, env, now, api, store, runner):
    files = store.load()
    prev = json.loads(files["state.json"]) if "state.json" in files else new_state()
    argv = [sys.executable, TOOL, "--live", "--recheck-after", str(RECHECK_S), "--json", a.json, "--log", a.log, "--report", a.report]
    if a.root_given:
        argv += ["--root", a.root]
    runner(argv)
    try:
        with open(a.json, encoding="utf-8") as fh:
            result = json.load(fh)
    except (OSError, ValueError) as e:
        raise RuntimeError(f"the link tool wrote no readable JSON ({type(e).__name__})")
    if env.get(CRASH_ENV):
        raise RuntimeError("forced crash (test hook)")
    counted = counts_this_run(a.event, a.count, prev.get("last_counted_run_utc"), now)
    state = update_state(prev, result, counted, now, a.web_sha)
    server = env.get("GITHUB_SERVER_URL", "https://github.com")
    run_id = env.get("GITHUB_RUN_ID")
    ctx = {"web_sha": a.web_sha, "run_link": f"{server}/{a.repo}/actions/runs/{run_id}" if run_id else "(local run)"}
    open_numbers, errors = sync_issues(api, state, prev, result, counted, pages_info(a.root), ctx)
    report = ""
    if os.path.exists(a.report):
        with open(a.report, encoding="utf-8") as fh:
            report = fh.read()
    latest = latest_text(state, open_numbers, counted, ctx, errors)
    day = now.strftime("%Y-%m-%d")
    out = {"state.json": json.dumps(state, indent=2, sort_keys=True) + "\n", "latest.md": latest,
           f"runs/{day}.md": latest + "\n" + no_mentions(report)}
    store.save(out, prune_runs(set(files) | set(out)), f"link monitor {day} ({'counted' if counted else 'not counted'})")
    print(latest.splitlines()[0])
    return state


def main(argv=None, env=None, api=None, store=None, runner=None, now=None):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--web-sha", default=env.get("WEB_SHA", "unknown"), help="the exact k12comp-web commit that was scanned")
    ap.add_argument("--event", default=env.get("GITHUB_EVENT_NAME", ""), help="schedule counts; anything else is a manual run")
    ap.add_argument("--count", default=env.get("LINK_MONITOR_COUNT", ""), help="manual runs: true to try to count")
    ap.add_argument("--repo", default=env.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--api-base", default=env.get("GITHUB_API_URL", "https://api.github.com"))
    ap.add_argument("--remote", help="git remote of the state branch (default: https://github.com/REPO.git)")
    ap.add_argument("--json", default="link-monitor.json")
    ap.add_argument("--log", default="link-monitor-requests.log")
    ap.add_argument("--report", default="link-monitor-report.md")
    ap.add_argument("--root")
    a = ap.parse_args(argv)
    a.root_given, a.root = bool(a.root), os.path.abspath(a.root or ROOT)
    now = now or datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    token = env.get("GITHUB_TOKEN") or env.get("GH_TOKEN")
    api = api or GitHubApi(a.api_base, a.repo, token)
    store = store or GitStateStore(a.remote or f"{env.get('GITHUB_SERVER_URL', 'https://github.com')}/{a.repo}.git", env)
    try:
        run(a, env, now, api, store, runner or default_runner)
    except Exception as e:
        message = f"{type(e).__name__}: {e}"
        print("monitor-error: " + redact(message, env))
        record_error(store, now, a.web_sha, message, env)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
