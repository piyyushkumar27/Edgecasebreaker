from __future__ import annotations
import json
import os
import resource
import subprocess
import sys
from pathlib import Path

WORKER = Path(__file__).with_name('sandbox_worker.py')


def _limits():
    # Applied in the child immediately before exec'ing the isolated worker.
    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if hasattr(resource, 'RLIMIT_NPROC'):
        resource.setrlimit(resource.RLIMIT_NPROC, (1, 1))


def run_candidate(source, entry_point, contract, cases, per_test_timeout=0.2, wall_timeout=8.0):
    """Run one candidate in a fresh, resource-limited process with seccomp.

    The worker's seccomp policy denies file opens, sockets/network, process
    creation/exec, mounts, and tracing. Limits are per child, not global.
    """
    payload = json.dumps({
        'source': source, 'entry_point': entry_point, 'contract': contract,
        'cases': cases, 'per_test_timeout': per_test_timeout,
    }, ensure_ascii=False, allow_nan=False).encode('utf-8')
    try:
        p = subprocess.run(
            [sys.executable, '-I', '-S', str(WORKER)],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=wall_timeout, check=False, preexec_fn=_limits,
            cwd=str(WORKER.parent.parent), env={'PYTHONHASHSEED': '0'},
        )
    except subprocess.TimeoutExpired:
        return {'status': 'timeout', 'message': f'worker exceeded {wall_timeout:.1f}s wall limit'}
    if p.returncode != 0:
        return {'status': 'crash', 'message': f'worker exited {p.returncode}; stderr={p.stderr[:300].decode("utf-8", "replace")}'}
    try:
        out = json.loads(p.stdout.decode('utf-8'))
        if len(out.get('results', [])) != len(cases):
            return {'status': 'crash', 'message': 'worker returned an incomplete result list'}
        return {'status': 'ok', 'results': out['results']}
    except Exception as exc:
        return {'status': 'crash', 'message': f'invalid worker response: {type(exc).__name__}; stdout={p.stdout[:300]!r}'}
