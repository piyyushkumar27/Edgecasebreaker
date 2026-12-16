"""Build static/browser_lab.html from the source template and Python runner text."""
from __future__ import annotations

import ast
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'edgebreaker' / 'browser_lab.html'
RUNNER = ROOT / 'edgebreaker' / 'browser_runner.txt'
OUT = ROOT / 'static' / 'browser_lab.html'
MARKER = '__PY_RUNNER_B64__'

HTML_HEAD = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Edge-Case Breaker · Browser Lab</title>
  <style>
    html, body {
      margin: 0;
      padding: 12px;
      background: #080d12;
      color: #e8f0f4;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
  </style>
</head>
<body>
"""

HTML_TAIL = """
</body>
</html>
"""


def build() -> Path:
    source = TEMPLATE.read_text(encoding='utf-8')
    if MARKER not in source:
        raise ValueError(f'Template {TEMPLATE} is missing marker {MARKER}')
    runner_bytes = RUNNER.read_bytes()
    ast.parse(runner_bytes.decode('utf-8'))
    encoded = base64.b64encode(runner_bytes).decode('ascii')
    fragment = source.replace(MARKER, encoded)
    if MARKER in fragment:
        raise ValueError(f'Marker {MARKER} still present after substitution')
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(HTML_HEAD + fragment + HTML_TAIL, encoding='utf-8')
    return OUT


if __name__ == '__main__':
    out = build()
    print(f'Wrote {out} ({out.stat().st_size} bytes)')
