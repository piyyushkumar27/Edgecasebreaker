#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python -m edgebreaker.evaluate
python handcheck.py
python update_readme_results.py
