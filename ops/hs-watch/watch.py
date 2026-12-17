"""One read-only observation. Only the private sample history is writable."""
import concurrent.futures
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

EDGES = {"eu": "57.129.183.118", "msk": "91.198.220.213", "nsk": "186.246.28.244"}
HOST = "hs-manacost.ru"
TARGETS = [(region + path, HOST, ip, path) for region, ip in EDGES.items()
           for path in ("/library/", "/library/wild/")]
TARGETS.append(("api", "api." + HOST, None, "/v1/cards?limit=1"))


def probe(target):
    name, host, ip, path = target
    args = ["curl", "-q", "--noproxy", "*", "--compressed", "-s", "-o", "/dev/null",
            "--max-time", "9", "-w", "%{http_code} %{time_starttransfer} %{time_pretransfer} %header{x-proxy-cache}"]
    if ip:
        args += ["--resolve", f"{host}:443:{ip}"]
    result = subprocess.run(args + ["https://" + host + path], capture_output=True, timeout=12)
    fields = result.stdout.decode("ascii", "replace").split()
    if result.returncode or len(fields) < 3 or fields[0] != "200":
        return name, {"error": result.returncode or int(fields[0] if fields else 0)}
    return name, {"ms": round(float(fields[1])*1000), "setup": round(float(fields[2])*1000),
                  "cache": fields[3] if len(fields) == 4 and fields[3].isalpha() else "-"}


def recent(path, now):
    # Combined log, no URLs, headers or client addresses retained.
    with path.open("rb") as stream:
        start = max(0, os.fstat(stream.fileno()).st_size - 8*1024*1024)
        stream.seek(start)
        if start:
            stream.readline()
        count = errors = 0
        stamps = {}
        for line in stream:
            match = re.search(rb'\[([^]]{1,40})\] "[^"]*" (\d{3}) ', line)
            if not match:
                continue
            stamp, status = match.groups()
            if stamp not in stamps:
                stamps[stamp] = dt.datetime.strptime(stamp.decode(), "%d/%b/%Y:%H:%M:%S %z").timestamp()
            if 0 <= now - stamps[stamp] < 300:
                count += 1
                errors += status.startswith(b"5")
    return count, errors, not stamps or min(stamps.values()) > now-300


def exhausted(path, now):
    with path.open("rb") as stream:
        stream.seek(max(0, os.fstat(stream.fileno()).st_size - 1024*1024))
        return sum(1 for line in stream if b"worker_connections are not enough" in line
                   and re.match(rb"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d", line)
                   and 0 <= now-time.mktime(time.strptime(line[:19].decode(), "%Y/%m/%d %H:%M:%S")) < 300)


def blocked():
    masters = subprocess.check_output(
        ["systemctl", "show", "-p", "MainPID", "--value", "nginx", "hs-render-origin"],
        text=True, timeout=4).split()
    if len(masters) != 2 or "0" in masters:
        raise RuntimeError("nginx service unavailable")
    ids = set()
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = path.read_text(errors="ignore").split()
            if fields[1:3] == ["(nginx)", "D"] and fields[3] in masters:
                ids.add((fields[0], fields[21]))
        except (OSError, IndexError):
            continue
    return ids


def assess(history, rows, logs, stuck):
    alerts = []
    stats = {}
    for host, (count, errors, short) in logs.items():
        if errors:
            alerts.append(f"{host}:5xx={errors}")
        if short or not count:
            alerts.append(host + ":coverage")
    if stuck:
        alerts.append(f"nginx:D={stuck}")
    for key, row in rows.items():
        if "error" in row:
            alerts.append(f"{key}:probe={row['error']}")
        values = sorted(r[key]["ms"] for _, r in history if key in r and "ms" in r[key])
        if values:
            p95 = values[math.ceil(.95*len(values))-1]
            stats[key] = [len(values), p95]
            if len(values) >= 20 and p95 > 2000:
                alerts.append(f"{key}:p95={p95}")
    return alerts, stats


def transition(previous, alerts, stats):
    active = {item.split("=")[0] for item in alerts}
    for key in previous:
        host = key.split(":")[0]
        if host + ":coverage" in active and key == host + ":5xx":
            active.add(key)
        if key.endswith(":p95") and stats.get(host, [0])[0] < 20:
            active.add(key)
    return {"opened": sorted(active - previous), "closed": sorted(previous - active),
            "active": sorted(active)}


def main(state):
    ack = state.with_suffix(".ack")
    pending = state.with_suffix(".pending")
    if len(sys.argv) == 3 and sys.argv[2] == "--ack":
        pending.replace(ack)
        return 0
    previous = set(json.loads(ack.read_text())) if ack.exists() else set()
    before = blocked()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        future = [pool.submit(probe, x) for x in TARGETS]
        time.sleep(3)
        stuck = len(before & blocked())
        rows = dict(f.result() for f in future)
    now = int(time.time())
    logs = {h: recent(Path("/var/www/httpd-logs") / (h+".access.log"), now)
            for h in (HOST, "api."+HOST)}
    history = json.loads(state.read_text()) if state.exists() else []
    history = [(t, r) for t, r in history if 0 <= now-t < 3600][-59:] + [(now, rows)]
    alerts, stats = assess(history, rows, logs, stuck)
    for host in logs:
        failures = exhausted(Path("/var/www/httpd-logs") / (host+".error.log"), now)
        if failures:
            alerts.append(f"{host}:worker_connections={failures}")
    tmp = state.with_suffix(".tmp")
    tmp.write_text(json.dumps(history))
    tmp.replace(state)
    changes = transition(previous, alerts, stats)
    tmp.write_text(json.dumps(changes["active"]))
    tmp.replace(pending)
    print(json.dumps(dict(timestamp=now, alerts=alerts, changes=changes, samples_p95_ms=stats,
                          probes=rows, requests_errors_short=logs)))
    return int(bool(changes["active"]))


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main(Path(sys.argv[1])))
