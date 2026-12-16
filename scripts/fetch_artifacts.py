"""Download any missing EvalPlus artifacts listed in SOURCES.json and verify SHA-256 checksums."""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgebreaker.dataset import MODEL_SOURCES  # noqa: E402

URLS = {
    'data/benchmarks/HumanEvalPlus.jsonl.gz': (
        'https://github.com/evalplus/humanevalplus_release/releases/download/v0.1.10/HumanEvalPlus.jsonl.gz'
    ),
    'data/benchmarks/HUMANEVAL_MIT_LICENSE': (
        'https://raw.githubusercontent.com/openai/human-eval/master/LICENSE'
    ),
    'data/benchmarks/LICENSE.txt': (
        'https://raw.githubusercontent.com/evalplus/humanevalplus_release/main/LICENSE'
    ),
    'data/raw/EVALPLUS_APACHE_LICENSE.txt': (
        'https://raw.githubusercontent.com/evalplus/evalplus/v0.1.0/LICENSE'
    ),
}
for source in MODEL_SOURCES:
    URLS[f"data/raw/{source['source_file']}"] = source['source_url']


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    sources = json.loads((ROOT / 'SOURCES.json').read_text(encoding='utf-8'))
    failed = False
    for artifact in sources['artifacts']:
        rel_path = artifact['path']
        target = ROOT / rel_path
        expected_bytes = artifact['bytes']
        expected_sha = artifact['sha256']
        if not target.exists():
            url = URLS.get(rel_path)
            if not url:
                print(f'MISSING (no URL configured): {rel_path}')
                failed = True
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            print(f'Downloading {rel_path} from {url} ...', flush=True)
            try:
                urllib.request.urlretrieve(url, target)
            except Exception as exc:
                print(f'FAILED download {rel_path}: {exc}')
                if target.exists():
                    target.unlink()
                failed = True
                continue
        actual_bytes = target.stat().st_size
        actual_sha = sha256_file(target)
        if actual_bytes != expected_bytes or actual_sha != expected_sha:
            print(
                f'CHECKSUM MISMATCH {rel_path}: '
                f'bytes {actual_bytes}/{expected_bytes}, sha256 {actual_sha}/{expected_sha}'
            )
            failed = True
        else:
            print(f'OK {rel_path} ({actual_bytes} bytes)')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
