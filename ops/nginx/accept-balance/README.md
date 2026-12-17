# TCP accept balance

Only change multi_accept on to off in the main nginx events block.
This affects all shared nginx listeners. No socket rebinding or limit increases.
Run python3 bench.py as a regular user on an isolated loopback host with
at least 512 available descriptors. Four workers, four batches per setting,
320 simultaneous idle clients per batch, then one HTTP 200 per client.
Local scheduling is not production throughput. Watch for accept queue
overflow, new 5xx and latency. PID reports refer only to this benchmark.

Check for concurrent edits and preserve the original nginx.conf with cp -a
in a private backup. Apply events.patch without fuzz to a copy, check exact
diff and nginx -t -c on a sibling candidate, then atomically replace, nginx -t
and reload. Verify new workers, listen drops and HTTP site/API responses.
Rollback on regression by atomically restoring the saved file with metadata,
nginx -t, reload and repeat checks. Do not terminate draining workers.
