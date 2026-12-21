#!/usr/bin/env bash
# Tested with uv, Linux x86_64, CPython 3.11.
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v uv >/dev/null; then
    echo "Install uv first: python3 -m pip install uv"
    exit 1
fi
if [[ ! -x .venv/bin/python ]]; then uv venv --python 3.11 .venv; fi
uv pip install --python .venv/bin/python -r requirements.lock
if command -v prometheus >/dev/null && command -v promtool >/dev/null; then exit 0; fi
if [[ $(uname -sm) != "Linux x86_64" ]]; then
    echo "Add prometheus and promtool to PATH before running the demo."
    exit 0
fi
mkdir -p .tools
cd .tools
for pkg in prometheus promtool; do
    if [[ -x usr/bin/$pkg ]]; then continue; fi
    curl -fsSL "https://deb.debian.org/debian/pool/main/p/prometheus/${pkg}_2.53.3+ds1-2_amd64.deb" -o "$pkg.deb"
    if [[ $pkg == "prometheus" ]]; then
        echo '58c3e6a86c56cb3bfd71032fa48d65945d526441a212f5815dfe5ed9cb787ecc  prometheus.deb' | sha256sum --check
    else
        echo 'ff27654eacc95abd846d344e91fe4ba3b4f0588a50d606ed1d2f09ad3408722f  promtool.deb' | sha256sum --check
    fi
    dpkg-deb -x "$pkg.deb" .
done
