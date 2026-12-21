#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$PWD/.tools/usr/bin:$PATH"
.venv/bin/python monitor.py
promtool check config prometheus/prometheus.yml | tee results/promtool.txt
.venv/bin/python verify_prometheus.py
.venv/bin/python -m unittest -v test_monitor
