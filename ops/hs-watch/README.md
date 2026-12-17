# HS latency watch

One read-only check on 151. No daemon or remote notifications. Run as debian,
never root, from a reviewed checkout. Use one writer, a dedicated private
directory (0700), and a persistent state path. No URL input, cookies or secrets.

    cd ops/hs-watch
    python3 -B -m unittest
    python3 -B watch.py "$HOME/.local/state/hs-watch/state.json"

For a trial use a fresh mktemp -d directory. Requires Python 3, curl with
header output, systemctl, readable nginx logs, /proc, and server local time.
Use OpenBot once per 2 minutes with no overlap. Relay alert transitions
and recovery only. Missing JSON, nonzero without JSON or a missed check
is a monitor failure, never an all-clear. Exit 1 with alerts means investigate.
Disable the OpenBot routine to roll back. No nginx reload or app writes.

Each observation reads two libraries on three pinned edges and public cards.
Regional timings are from 151, not end-user timings. Setup includes DNS,
TCP and TLS. For each target report successful count and nearest-rank p95
in ms over the last hour (up to 60 observations). Alert above 2 s once
20 successes exist. Any failed probe alerts immediately. Default thresholds
are proposals. Five-minute access log counts cover both vhosts independently
(8 MiB tail each, partial or empty window alerts). Check log rotation manually.
One 5xx triggers an alert. Check error logs for exhausted connections
(last MiB). Count nginx tasks in uninterruptible sleep at both snapshots
three seconds apart, matching PID and start tick under either nginx master.
This is a stall signal, not proof of deadlock. Short stalls and user-space
loops can escape sampling. Inspect render timing and FPM status separately.
Compare setup vs TTFB, cache state, request volume and errors before tuning.
No raw request lines are returned or persisted.

Use state.json as shown. Serialize probe, delivery and acknowledgement.
Report changes.opened and changes.closed only when nonempty. Only after
successful delivery, before the next observation, acknowledge that snapshot
by appending --ack to the same command. This replaces state.ack with
state.pending. Do not acknowledge missing JSON or failed delivery. Unsent
changes repeat on the next observation if still active. Counts are not keys.
A tail that does not reach five minutes back, including a newly rotated
file, raises coverage and retains previous 5xx alerts until coverage returns.
Worker exhaustion is independently sampled from the current error file only.
