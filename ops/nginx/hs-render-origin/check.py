"""Read-only comparison against an origin snapshot. No redirects or stored media."""
import concurrent.futures
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

FILES = ["VAC_446/normal_512.webp?v=192505ac0a25",
         "VAC_446/diamond-37285e7116381142.webm?v=3228f38ec199"]


def request(base, path, mode):
    args = ["curl", "-sS", "--max-time", "15", "--noproxy", "*"]
    if base == "origin":
        base = "https://api.hs-manacost.ru"
        args += ["--resolve", "api.hs-manacost.ru:443:" + sys.argv[2]]
    if mode == "HEAD":
        args += ["-I"]
    if mode == "range":
        args += ["-r", "0-127"]
    with tempfile.TemporaryDirectory() as d:
        headers = Path(d) / "headers"
        body = subprocess.check_output(args + ["-D", str(headers), base + path])
        lines = headers.read_text().splitlines()
    status = int(lines[0].split()[1])
    h = {k.lower(): v.strip() for k, v in (s.split(":", 1) for s in lines[1:] if ":" in s)}
    if mode == "html":
        if status != 200 or "text/html" not in h.get("content-type", "") or not body:
            raise ValueError("HTML unavailable")
        return {"status": status}
    expected = {"range": 206, "missing": 404}.get(mode, 200)
    if status != expected or h.get("access-control-allow-origin") != "*":
        raise ValueError((mode, status, "check response and CORS"))
    if expected == 404:
        return {"status": status}
    mime = "image/webp" if ".webp?" in path else "video/webm"
    if h.get("content-type") != mime or h.get("cache-control") != "public, max-age=2592000, immutable":
        raise ValueError((mode, "metadata mismatch"))
    if mode == "range" and (len(body) != 128 or not h.get("content-range", "").startswith("bytes 0-127/")):
        raise ValueError("range mismatch")
    result = {k: h.get(k) for k in ("content-length", "content-range", "etag", "last-modified")}
    result["status"] = status
    if mode != "HEAD":
        result["sha256"] = hashlib.sha256(body).hexdigest()
    return result


if __name__ == "__main__":
    base, _, output = sys.argv[1:]
    cases = [(base, "/v1/renders/" + f, mode) for f in FILES for mode in ("GET", "HEAD", "range")]
    cases += [(base, "/v1/renders/VAC_446/not-a-rendition.webp", "missing"),
              ("https://hs-manacost.ru", "/library/", "html")]
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(lambda x: request(*x), cases))
    for i in (0, 3):
        if rows[i]["content-length"] != rows[i+1]["content-length"]:
            raise ValueError("HEAD size mismatch")
    dest = Path(output)
    if dest.exists():
        if rows != json.loads(dest.read_text()):
            raise ValueError("origin baseline differs")
    elif base == "origin":
        dest.write_text(json.dumps(rows, indent=2))
    else:
        raise ValueError("missing baseline")
    print([x["status"] for x in rows], [x["sha256"] for x in rows if x.get("status") == 200 and "sha256" in x])
