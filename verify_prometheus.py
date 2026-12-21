"""Transient local integration test with real Prometheus, both processes are cleaned up."""
import json
from pathlib import Path
from subprocess import Popen
from tempfile import TemporaryDirectory
import sys
import time
from urllib.request import urlopen
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
API = "http://127.0.0.1:9094/api/v1/"


def get(path):
    with urlopen(API + path, timeout=2) as r:
        return json.load(r)["data"]


def monitor(folder, children):
    children.append(Popen(["prometheus", "--config.file=prometheus/prometheus.yml",
                           "--storage.tsdb.path="+folder, "--web.listen-address=127.0.0.1:9094"],
                          cwd=ROOT))
    children.append(Popen([sys.executable, "-u", "exporter.py", "--baseline-seconds", "14"], cwd=ROOT))
    history = []
    t0 = time.monotonic()
    while time.monotonic()-t0 < 48:
        time.sleep(1)
        if any(c.poll() is not None for c in children):
            raise RuntimeError("Prometheus or exporter failed. Check ports 8004, 9094.")
        try:
            rule = get("rules")["groups"][0]["rules"][0]
            series = get("query?" + urlencode({"query": "credit_f1"}))["result"]
        except (OSError, IndexError):
            continue
        vals = {row["metric"]["window"]: float(row["value"][1]) for row in series}
        if len(vals) < 2 or (history and history[-1]["state"] == rule["state"]):
            continue
        history.append(dict(seconds=round(time.monotonic()-t0, 1), state=rule["state"], **vals))
        print(history[-1], flush=True)
        if rule["state"] == "firing":
            assert [r["state"] for r in history] == ["inactive", "pending", "firing"]
            assert history[0]["current"] == history[0]["reference"]
            assert vals["current"] < .8 * vals["reference"]
            (ROOT / "results/prometheus.json").write_text(json.dumps(
                dict(history=history, rule=rule, series=series), indent=2, ensure_ascii=False))
            return
    raise TimeoutError("CreditF1Drop did not fire")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        children = []
        try:
            monitor(folder, children)
        finally:
            for c in children:
                c.terminate()
                c.wait(timeout=10)
