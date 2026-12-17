import tempfile
import time
import unittest
from pathlib import Path
from watch import assess, recent, exhausted, transition


class Watch(unittest.TestCase):
    def test_thresholds(self):
        rows = {"eu": {"ms": 2000}}
        history = [(i, rows) for i in range(19)]
        self.assertEqual(assess(history + [(19, {"eu": {"ms": 8000}})], rows, {}, 0)[0], [])
        rows = {"eu": {"ms": 3500}, "api": {"error": 28}}
        alerts, _ = assess([(i, rows) for i in range(20)], rows, {"site": (3, 1, False)}, 2)
        self.assertEqual(set(alerts), {"eu:p95=3500", "api:probe=28", "site:5xx=1", "nginx:D=2"})

    def test_log(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "access"
            path.write_text('x [01/Jan/1970:00:00:00 +0000] "GET /" 502 1\n'
                            'x [01/Jan/1970:00:05:01 +0000] "GET /" 200 1\n'
                            'x [01/Jan/1970:00:05:02 +0000] "GET /" 504 1\n')
            self.assertEqual(recent(path, 303), (2, 1, False))

    def test_connections(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "error"
            path.write_text("2026/12/17 11:18:00 4096 worker_connections are not enough\n")
            now = time.mktime((2026, 12, 17, 11, 18, 30, 0, 0, -1))
            self.assertEqual(exhausted(path, now), 1)
            self.assertEqual(exhausted(path, now+300), 0)

    def test_rotation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "access"
            path.write_text('x [01/Jan/1970:00:05:01 +0000] "GET /" 200 1\n')
            self.assertEqual(recent(path, 303), (1, 0, True))
            event = transition({"site:5xx"}, ["site:coverage"], {})
            self.assertEqual(event["closed"], [])
            self.assertIn("site:5xx", event["active"])

    def test_alert_cycle(self):
        previous = set()
        events = []
        for n in (1, 2, 0):
            change = transition(previous, [f"site:5xx={n}"] if n else [], {})
            events.append((change["opened"], change["closed"]))
            previous = set(change["active"])
        self.assertEqual(events, [(["site:5xx"], []), ([], []), ([], ["site:5xx"])])

    def test_p95_recovery(self):
        previous = {"api:p95", "api:probe"}
        for n in (1, 19, 20):
            rows = {"api": {"ms": 1000}}
            history = [(0, {"api": {"ms": 3500}})] + [(i, rows) for i in range(1, n)]
            alerts, stats = assess(history, rows, {}, 0)
            change = transition(previous, alerts, stats)
            self.assertEqual("api:p95" in change["closed"], n == 20)
            previous = set(change["active"])
