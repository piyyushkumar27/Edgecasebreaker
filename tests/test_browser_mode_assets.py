import ast
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_browser_runner_is_syntax_valid_static_python_only():
    runner = (ROOT / 'edgebreaker' / 'browser_runner.txt').read_text(encoding='utf-8')
    ast.parse(runner)
    # Parsing is static: candidate code is not executed by the app or this test.


def test_built_browser_page_has_worker_limits_and_no_template_marker():
    page = (ROOT / 'static' / 'browser_lab.html').read_text(encoding='utf-8')
    assert '__PY_RUNNER_B64__' not in page
    assert 'maxMemoryBytes' in page and '128 * 1024 * 1024' in page
    assert 'TIMEOUT_MS = 6000' in page
    assert "new Worker(URL.createObjectURL(blob), {type:'module'})" in page
    assert 'clipboard.writeText(lastPytest)' in page
    assert 'edge-case-breaker-result.json' in page
    assert 'localStorage' not in page and 'sessionStorage' not in page


def test_static_runner_matches_source_template():
    source = (ROOT / 'edgebreaker' / 'browser_lab.html').read_text(encoding='utf-8')
    runner = (ROOT / 'edgebreaker' / 'browser_runner.txt').read_bytes()
    baked = base64.b64encode(runner).decode('ascii')
    built = (ROOT / 'static' / 'browser_lab.html').read_text(encoding='utf-8')
    assert '__PY_RUNNER_B64__' in source
    assert baked in built
