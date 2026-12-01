# Release train: mechanics and lessons

Worked example: Manacost-Labs/hs-manacost.ru (WordPress), 2026-12-01. Adapt names to the repo
at hand; verify every command against the current workflows before relying on it.

## Pipeline shape

`Quality` (GitHub-hosted, push to main) → `Deploy staging` (`workflow_run`, self-hosted,
deploys the exact Quality `head_sha`, records an exact-SHA staging deployment) →
`Promote production` (dispatched automatically by staging; deploys only a staging-verified SHA,
skips itself unless newer than production and staged after the last manual promotion).
`Retry main Quality once` (despite the name, up to two re-runs: attempts 1 and 2; stale
events are skipped) re-runs the failed jobs of a failed attempt on main, then
waits up to 10 min for the exact-SHA staging record; it never deploys itself and fails with an
explicit error if staging did not follow (then dispatch Deploy staging for that SHA by hand).
Verified live: a re-run started with `GITHUB_TOKEN` does trigger the `workflow_run` staging.
Deploy staging first cancels automatic admin-performance runs of the outgoing revision (their
load made the staging smoke check return 503) and refuses to deploy if they do not stop.

Merge → live: 25 min median when a coordinator dispatched promotions; 9–10 min with
auto-promotion; ~4–5 min after parallel checks, sharded visual tests and no repeated gates
(Quality ~3.5 min, staging ~30 s, production ~1 min; measured 4 min 11 s on 8fbd2665).
Flaky suites, not the pipeline, are now the main source of delay.

## Where the truth is

| Question | Source |
|---|---|
| What is on production? | `gh api "repos/R/deployments?environment=production&per_page=5" --jq '[.[]|select(.ref==.sha)][0]'` and the deploy job line `Deployed <sha> to production` |
| Is my commit live? | `gh api repos/R/compare/<my-sha>...<live-sha> --jq .status` → `ahead` or `identical` |
| Was a SHA staged? | staging deployments with `ref == sha` and a `success` status |
| Why did staging not run? | a `cancelled` Deploy staging run with zero jobs = replaced in a concurrency group |

Do not read the deployed SHA from a `workflow_run`/`workflow_dispatch` run's `headSha`.

## Kill switch and rollback

- Pause automatic promotion: repository variable `MANACOST_AUTO_PROMOTE=false`, then cancel
  queued `Promote production` runs (a queued run may keep the old variable value).
- Rollback: pause, let running Deploy staging/Promote finish, dispatch `Promote production`
  with the staging-verified SHA, wait for success (redispatch if cancelled). The manual record
  blocks older automatic requests even if the rollback fails. Delete the variable once
  production is verified and main is fixed.

## Known flakes (re-run failed jobs once)

- `Could not setup wp-cli` / `wp: command not found` (download; fixed by retrying install).
- packagist security-advisories HTTP 502 in `quality-audit`.
- editor-ai `waitForFocusReturn` timeout; card-changes "overlap 1 of 4" or login `waitForURL`
  90 s timeout; WebKit internal error.
- Admin performance article-save p95 over budget with a normal median (shared host noise).
- A new npm advisory can turn `npm audit --audit-level=high` red for every PR at once: fix the
  lockfile in one small PR, merge it first, then ask sessions to update their branches.

## Pitfalls that cost time

- A workflow-level `concurrency` group admits runs whose only job is later skipped; they can
  replace a pending real deployment. Put the group on the job that has the `if`.
- `GITHUB_TOKEN` can dispatch `workflow_dispatch` runs but other events it causes do not start
  workflows; a dispatch path that requires `SHA == main` fails if main moves meanwhile.
- `gh run rerun --failed` is refused while any job of the run is still running.
- Old local `gh` lacks `--event/--status` on `gh run list`, and `attempt` in `--json`.
- Parallel matrix jobs multiply setup downloads: make each download retry and verify a
  pinned checksum, and install host browsers (`playwright install --with-deps`, apt) only in
  suites that drive a browser on the runner.
- Parallel `make -j` widens timing races in tests (e.g. connecting as soon as a unix socket
  file exists, before the server listens): retry the connect until a deadline.
- One self-hosted runner serializes staging, measurement and production: give long
  non-gating jobs (performance measurement) their own runner label, and then stop them
  before replacing the environment they measure (steps must use `!cancelled()`, not
  `always()`, or cancellation does not stop them).
