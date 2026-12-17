# Isolated card media origin

The public nginx forwards only the case-sensitive /v1/renders/ subtree.
Place the regex before the generic v1 regex. A prefix proxy location would
also redirect the bare /v1/renders URL. No URI rewrite, retries or second
proxy cache. The existing public location keeps its CORS and cache policy.
The additional rotating nginx log records timing and PID without query strings.
The 10 s timeout is between reads, not a deadline for the entire transfer.

The local nginx binds only to 127.0.0.1:18197. Its four workers alone perform
filesystem lookups on the read-only mount. A blocked mount can still delay
media. Monitor the mount separately and restart this instance after remount.
A late timeout after response headers can truncate a transfer.

## Release gates

1. Confirm the mount is read-only and available to www-data. Check the port
   and new paths are free. Use systemd-analyze verify and an isolated pair of
   nginx processes with separate runtime directories. Validate both with
   nginx -t. Pin a direct origin baseline using a fresh private output path.
   Keep the same baseline through rollout. Existing files are read only.

       python3 check.py origin "$ORIGIN_IP" "$baseline"
       python3 check.py http://127.0.0.1:18198 unused "$baseline"

   The second command targets a test frontend using the patched location.
   Verify neighboring URLs, failure with the backend stopped, and a slow
   local upstream while another route responds. Reverse the patch on a copy
   and compare bytes. Require independent review before deployment.
2. Save the original api.hs-manacost.ru.conf with cp -a in a dated root-only
   backup outside nginx includes. Record hashes and initial service states.
   Apply api.hs-manacost.ru.patch with patch --fuzz=0 to a candidate copy,
   require no offset and inspect the exact diff. Abort on any drift.
3. Install nginx.conf under /etc/hs-render-origin and the service under
   /etc/systemd/system as root-owned regular files. Run systemctl daemon-reload,
   then start hs-render-origin.service. ExecStartPre tests the configuration
   with the service identity and runtime directory. Verify loopback binding,
   hashes, Range and a 404 outside the subtree before switching traffic.
4. Atomically replace only the vhost preserving owner and mode. Run nginx -t
   and systemctl reload nginx. Check service state, timing log, the direct
   origin comparison above, public URLs, JSON API, docs, bare path and HTML.
   Enable the service for boot and recheck. Keep the backup.

## Rollback on any failure

Before switching, leave the original frontend intact. After switching, restore
the backup atomically with original metadata, run nginx -t and systemctl reload
nginx, then check the original SHA256, direct baseline and public site again.
Only once the old route is active and old workers have drained, disable and
stop the new instance. Move newly installed files into the private backup and
daemon-reload. Never stop the shared nginx or alter the mount, media or DNS.
