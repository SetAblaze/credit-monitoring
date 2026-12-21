"""Supply the last computed F1 values to a local Prometheus."""
import argparse
import json
from pathlib import Path
import time
from prometheus_client import Gauge, start_http_server

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-seconds", type=int, default=0,
                        help="Play the reference window first, for this many seconds")
    args = parser.parse_args()
    path = Path(__file__).resolve().parent / "results/metrics.json"
    values = Gauge("credit_f1", "F1 for bad credit", ["window"])
    started = time.monotonic()
    start_http_server(8004, addr="127.0.0.1")
    while True:
        report = json.loads(path.read_text(encoding="utf-8"))
        active = "reference" if time.monotonic()-started < args.baseline_seconds else "current"
        values.labels("reference").set(report["reference"]["f1"])
        values.labels("current").set(report[active]["f1"])
        time.sleep(1)
