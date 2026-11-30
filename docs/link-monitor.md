# k12comp-web link monitor (K12-LINK-MONITOR-001)

A weekly GitHub Actions run checks every external source link cited on the /nj/ pages (the same set as `docs/nj-link-baseline.md`) and keeps
one GitHub issue per link that stays dead or unverifiable. The workflow, `tools/link_monitor.py`, its tests, this document, the state
branch `link-monitor-state` and the monitor issues all live in this repo (k12comp-web), not in k12comp-meta. k12comp-meta holds only the cycle docs.

## Schedule

`.github/workflows/k12-link-monitor.yml`: Mondays 09:41 UTC (`41 9 * * 1`) and manual `workflow_dispatch` with a boolean input `count`
(default false). One run at a time (concurrency group `k12-link-monitor`, never cancelled in progress); 10-minute timeout; `ubuntu-latest`.
The step records the exact checked-out commit (`git rev-parse HEAD`) and passes it to `python3 tools/link_monitor.py`, which runs
`tools/nj_link_baseline.py` in live mode with `--recheck-after 60`, `--json`, `--log` and `--report`. The monitor never rewrites the baseline.
The request log is uploaded as a 7-day artifact. Permissions are `contents: write` (the state branch) and `issues: write` only.

## Classes

PASS, WARN, FAIL and SKIP-ROBOTS, as in `docs/nj-link-baseline.md`. After the main pass, each FAIL or timeout is rechecked once, at least
60 s later, and the second result is final. A FAIL that came from a robots.txt DNS, TLS or connection failure is not rechecked, and
neither is a SKIP-ROBOTS URL. For the streaks:

- **FAIL** counts toward `fail_streak`.
- **Unverified** is WARN (401, 403, 429, timeout, source changed), or SKIP-ROBOTS. It counts toward `unverified_streak`.
- A PASS resets both streaks. A FAIL resets `unverified_streak`; a WARN or SKIP-ROBOTS resets `fail_streak`.

## robots.txt

The tool reads each host's robots.txt first (RFC 9309, product token `k12comp-linkcheck`, once per host per run, never cached). 2xx is
parsed; 4xx allows all; 5xx, timeout or a redirect loop skips the host (SKIP-ROBOTS, "robots.txt unavailable"); DNS, TLS or connection
failure is a FAIL (host unreachable); a disallowed path is SKIP-ROBOTS and is never requested; a `Crawl-delay` above 1.1 s is honored and
above 30 s skips the host. Details: `docs/nj-link-baseline.md`.

## Counting rule

Only counted runs move streaks and open or change per-URL issues.

- A scheduled run always counts.
- A manual run counts only when its `count` input is true and the last counted run is 6 or more days old.
- A manual run with `count` false, or `count` true inside 6 days of the last counted run, is not counted: it refreshes `latest.md`, the run
  file and each URL's last class, leaves every streak unchanged, and opens no streak-based issue. Baseline-drift issues (below) and
  "no longer cited" closures do not depend on streaks and run on every run.

## Issue lifecycle

One issue per URL, found by a hidden marker `<!-- k12-link-monitor:url=<sha256-12> -->` (first 12 hex characters of the SHA-256 of the URL)
in the body, so a renamed title never causes a duplicate. No assignee and no `@mention` in any issue or comment. Labels `link-monitor` plus
`link-dead` or `link-unverified` (created when missing). Title: `[link-monitor] FAIL <host> <path tail>` or `[link-monitor] UNVERIFIED <host> <path tail>`.
The body has the URL, pages citing it, an example page, the classification and reasons, the redirect chain, the first-failed date, the
streak, the k12comp-web sha and the run link.

| event (counted runs) | action |
|---|---|
| FAIL, first week (`fail_streak` 1) | none |
| FAIL, second consecutive week (2) | open the issue (`link-monitor`, `link-dead`) |
| FAIL, third and later weeks | one comment per run |
| PASS while the issue is open | "recovered" comment, close |
| FAIL again after that | reopen the same issue (found by marker), comment |
| 3 consecutive counted WARN / SKIP-ROBOTS / timeout runs | open one `link-unverified` issue |
| any weeks of WARN, then one FAIL | no dead issue (`fail_streak` is 1) |
| the URL leaves the scanned tree and the baseline | removed from state; its open issue is closed "no longer cited" |

A baseline problem found by the offline pass on main (an unbaselined URL, a stale row, an unresolved local ref) opens one
`link-baseline-drift` issue at once, with no streak; it closes with a comment when the problems are gone. If the GitHub API fails during
a run, `state.json` is still written and the issue sync is retried on the next run (every step is idempotent by marker).

## State branch

Only the orphan branch `link-monitor-state` of this repo is ever pushed (a fast-forward; a rejected push is re-fetched and retried once,
then the run records `monitor-error`). It holds:

- `state.json`: `{"version":1, "last_run_utc", "last_counted_run_utc", "web_sha", "status":"ok|monitor-error",
  "summary":{"pass","warn","skip_robots","fail","offline_problems"},
  "urls":{"<url>":{"class","reasons","final_url","status","fail_streak","unverified_streak","first_fail_utc","issue"}},
  "drift_issue"}`
- `latest.md`: a human summary. Its first line is `links: <PASS>/<total>, FAIL streaks <n>, open issues <n>, last run <date ET>`; it also lists
  the open issue numbers and every non-PASS URL.
- `runs/YYYY-MM-DD.md`: the run's summary and report. Only the newest 26 files are kept.

The process exits 0 whenever the monitor ran to completion, findings or not (a job turns red only when the monitor code itself crashes; it
first writes status `monitor-error` to `state.json` when it can).

## Daily-run read command

In the k12comp-web cache clone:

```
git fetch origin link-monitor-state
git show FETCH_HEAD:latest.md
git show FETCH_HEAD:state.json
```

The report is STALE when `last_run_utc` in `state.json` is more than 8 days old, and `status` `monitor-error` means the last run crashed.

GitHub automatically disables scheduled workflows in a public repository after 60 days without repository activity. When that happens,
this workflow no longer runs on Mondays, `last_run_utc` stops advancing, and the daily run reports STALE once that timestamp is more
than 8 days old. Re-enable it from the Actions tab (k12-link-monitor, Enable workflow) or with `gh workflow enable k12-link-monitor.yml`.
Scheduled runs then resume at the next Monday 09:41 UTC; a manual `workflow_dispatch` can be used immediately. This is separate from
pausing the workflow on purpose (below).

## Cost: $0

The repo is public, so Actions minutes are free. The run uses only the default `GITHUB_TOKEN` of the job (no repository secret, no personal
access token) with the two permissions above. Checkout sets `persist-credentials: false`. The token is passed to the orchestrator as
`GITHUB_TOKEN` in the step environment (`github.token`, not a repository secret), read from that environment, never printed or logged,
and never put in a URL. The `link-monitor-state` push authenticates with that same token through an HTTP header the orchestrator sets
in the environment, not with credentials from checkout.

## Pausing it

Disable the workflow (Actions tab, "k12-link-monitor", Disable workflow, or `gh workflow disable k12-link-monitor.yml`). State, issues and the
state branch stay as they are; enabling it again resumes (the first counted run after a long pause sees old streaks, so a stale
`last_counted_run_utc` simply makes the next manual count eligible).
