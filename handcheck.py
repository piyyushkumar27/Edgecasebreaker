from __future__ import annotations
import json
from pathlib import Path

from edgebreaker.dataset import load_tasks
from edgebreaker.evaluate import equal, make_reference, _safe_for_bruteforce
from edgebreaker.edgecases import contract_ok
from edgebreaker.oracles import oracle
from edgebreaker.sandbox import run_candidate

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'data' / 'results' / 'results.json'
OUT = ROOT / 'data' / 'results' / 'handcheck.json'


def main(limit=20):
    report = json.loads(RESULTS.read_text(encoding='utf-8'))
    tasks = load_tasks()
    refs = {task_id: make_reference(task) for task_id, task in tasks.items()}
    # Prefer distinct task/model/category combinations so the audit is not 20
    # copies of one bug pattern. The original input remains available in report.
    picked, seen = [], set()
    for row in report['failures']:
        key = (row['evaluation_id'], json.dumps(row['minimized_input'], sort_keys=True, ensure_ascii=False))
        if key in seen or not _safe_for_bruteforce(row['minimized_input']): continue
        seen.add(key); picked.append(row)
        if len(picked) == limit: break
    checks = []
    for row in picked:
        task = tasks[row['task_id']]
        _, ref_fn, ref_ns = refs[row['task_id']]
        args = row['minimized_input']
        item = {'evaluation_id': row['evaluation_id'], 'task_id': row['task_id'],
                'model_key': row['model_key'], 'category': row['category'], 'input': args}
        try:
            valid = contract_ok(ref_fn, task.get('contract', ''), args, ref_ns)
            expected = ref_fn(*args)
            brute = oracle(row['task_id'], args)
            item.update({'contract_valid': valid, 'reference': expected, 'brute_force': brute,
                         'reference_matches_bruteforce': equal(expected, brute, max(1e-8, float(task.get('atol', 0))))})
            result = run_candidate(row['solution'], task['entry_point'], task.get('contract', ''), [args], per_test_timeout=0.2, wall_timeout=5)
            if result.get('status') == 'ok':
                actual = result['results'][0]
                item['replay'] = actual
                if actual['status'] == 'ok':
                    item['candidate_differs_from_reference'] = not equal(actual.get('value'), expected, max(1e-8, float(task.get('atol', 0))))
                else:
                    item['candidate_differs_from_reference'] = True
            else:
                item['replay'] = result
                item['candidate_differs_from_reference'] = True
            if not valid or not item['reference_matches_bruteforce']:
                item['verdict'] = 'CHECKER_ERROR_OR_INVALID_CASE'
            elif item['candidate_differs_from_reference']:
                item['verdict'] = 'CONFIRMED_CANDIDATE_FAILURE'
            else:
                item['verdict'] = 'NOT_REPRODUCED'
        except Exception as exc:
            item['verdict'] = 'AUDIT_ERROR'
            item['audit_error'] = f'{type(exc).__name__}: {exc}'
        checks.append(item)
    counts = {}
    for item in checks:
        counts[item['verdict']] = counts.get(item['verdict'], 0) + 1
    output = {
        'requested_hand_checks': limit, 'checked': len(checks), 'verdict_counts': counts,
        'checker_errors': counts.get('CHECKER_ERROR_OR_INVALID_CASE', 0),
        'confirmed_candidate_failures': counts.get('CONFIRMED_CANDIDATE_FAILURE', 0),
        'checks': checks,
    }
    OUT.write_text(json.dumps(output, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    print(json.dumps({k: output[k] for k in ('requested_hand_checks', 'checked', 'verdict_counts', 'checker_errors', 'confirmed_candidate_failures')}, indent=2))


if __name__ == '__main__': main()
