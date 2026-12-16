from __future__ import annotations
import json
import math
import random
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from .dataset import DATA, MODEL_SOURCES, load_model_samples, load_tasks
from .edgecases import CATEGORIES, build_generated_cases, contract_ok
from .oracles import oracle
from .sandbox import run_candidate

SEEDS = [1729, 2718, 31415]
SAMPLES_PER_COHORT = 8


def equal(a, b, atol=1e-8):
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-8, abs_tol=atol)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(equal(x, y, atol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k], atol) for k in a)
    return type(a) is type(b) and a == b


def jsonable(value):
    if isinstance(value, tuple): return [jsonable(x) for x in value]
    if isinstance(value, list): return [jsonable(x) for x in value]
    if isinstance(value, dict): return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)): return repr(value)
    return value


def make_reference(task):
    ns = {'__name__': '__trusted_reference__'}
    source = task['prompt'] + task['canonical_solution']
    exec(compile(source, '<EvalPlus canonical reference>', 'exec'), ns, ns)
    return source, ns[task['entry_point']], ns


def _safe_for_bruteforce(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return abs(value) <= 10000
    if isinstance(value, str): return len(value) <= 1000
    if isinstance(value, (list, tuple)):
        return len(value) <= 100 and all(_safe_for_bruteforce(x) for x in value)
    if isinstance(value, dict): return len(value) <= 100 and all(_safe_for_bruteforce(k) and _safe_for_bruteforce(v) for k, v in value.items())
    return True


def validate_references(tasks, refs):
    checked = 0
    mismatches = []
    for task_id, task in tasks.items():
        _, fn, ns = refs[task_id]
        inputs = list(task['base_input'])
        # Official base tests are used first; edge probes use bounded first seeds.
        generated, _ = build_generated_cases(task, fn, ns)
        inputs += [x['args'] for x in generated]
        for args in inputs:
            try:
                if not _safe_for_bruteforce(args):
                    continue
                if not contract_ok(fn, task.get('contract', ''), args, ns):
                    continue
                got = fn(*args)
                brute = oracle(task_id, args)
                if not equal(got, brute, max(1e-8, float(task.get('atol', 0)))):
                    mismatches.append({'task_id': task_id, 'args': jsonable(args), 'reference': jsonable(got), 'brute_force': jsonable(brute)})
                checked += 1
            except Exception as exc:
                mismatches.append({'task_id': task_id, 'args': jsonable(args), 'error': f'{type(exc).__name__}: {exc}'})
    return checked, mismatches


def shrink_proposals(args):
    proposals = []
    def add(value):
        if value != args and value not in proposals:
            proposals.append(value)
    def replacements(v):
        out = []
        if isinstance(v, list):
            n = len(v)
            for chunk in [max(1, n // 2), 1]:
                if chunk >= n and n: out.append([])
                else:
                    for start in range(0, n, chunk): out.append(v[:start] + v[start + chunk:])
            for i, item in enumerate(v):
                for shrunk in replacements(item): out.append(v[:i] + [shrunk] + v[i + 1:])
        elif isinstance(v, str):
            n = len(v)
            for chunk in [max(1, n // 2), 1]:
                if n:
                    for start in range(0, n, chunk): out.append(v[:start] + v[start + chunk:])
            for simple in ['', 'a', '0', ' ']:
                if simple != v: out.append(simple)
        elif isinstance(v, int) and not isinstance(v, bool):
            for x in (0, 1 if v > 0 else -1, v // 2):
                if x != v: out.append(x)
        elif isinstance(v, float):
            for x in (0.0, 1.0 if v > 0 else -1.0, v / 2):
                if x != v: out.append(x)
        return out
    for i, arg in enumerate(args):
        for repl in replacements(arg):
            candidate = list(args); candidate[i] = repl; add(candidate)
    # Prefer inputs with less total content, then stable lexical order.
    def size(x):
        if isinstance(x, (list, tuple)): return 1 + sum(size(y) for y in x)
        if isinstance(x, str): return len(x)
        return 1
    proposals.sort(key=lambda x: (sum(size(v) for v in x), len(json.dumps(x, ensure_ascii=False))))
    return proposals[:24]


def minimize_failure(task, ref_fn, ref_ns, source, failure, max_rounds=5):
    args = failure['args']
    actual = failure.get('actual')
    kind = failure['kind']
    attempts = 0
    for _ in range(max_rounds):
        candidates = []
        expected_values = []
        for trial in shrink_proposals(args):
            if not _safe_for_bruteforce(trial):
                continue
            if not contract_ok(ref_fn, task.get('contract', ''), trial, ref_ns):
                continue
            try:
                expected = ref_fn(*trial)
                brute = oracle(task['task_id'], trial)
                if not equal(expected, brute, max(1e-8, float(task.get('atol', 0)))):
                    continue
            except Exception:
                continue
            candidates.append(trial); expected_values.append(expected)
        if not candidates: break
        response = run_candidate(source, task['entry_point'], task.get('contract', ''), candidates, per_test_timeout=0.2, wall_timeout=5)
        attempts += len(candidates)
        if response.get('status') != 'ok': break
        selected = None
        for trial, expected, result in zip(candidates, expected_values, response['results']):
            status = result['status']
            failed = status != 'ok' or not equal(result.get('value'), expected, max(1e-8, float(task.get('atol', 0))))
            if failed:
                selected = (trial, result, status)
                break
        if selected is None: break
        args, result, status = selected
        actual = jsonable(result.get('value')) if status == 'ok' else f"<{status}: {result.get('error', '')}: {result.get('message', '')}>"
        kind = ('wrong_output' if status == 'ok' else status)
    return args, actual, kind, attempts


def select_cohorts(samples, task_id, model_key):
    ids = sorted(samples.get(task_id, {}))
    if model_key == 'gpt4-1106-greedy':
        return {0: ids[:1]}
    if len(ids) < SAMPLES_PER_COHORT * len(SEEDS):
        raise RuntimeError(f'{task_id}/{model_key}: expected >= {SAMPLES_PER_COHORT * len(SEEDS)} samples, found {len(ids)}')
    # Fixed, disjoint public-sample cohorts. Each cohort uses its own seed; this
    # varies which released completions are measured, not fresh model generation.
    remaining = list(ids)
    cohorts = {}
    task_no = int(task_id.rsplit('/', 1)[1])
    model_salt = sum(map(ord, model_key))
    for i, seed in enumerate(SEEDS):
        rng = random.Random(seed + task_no * 101 + model_salt)
        chosen = rng.sample(remaining, SAMPLES_PER_COHORT)
        cohorts[i] = chosen
        chosen_set = set(chosen)
        remaining = [sample_id for sample_id in remaining if sample_id not in chosen_set]
    return cohorts


def run():
    out_dir = DATA / 'results'
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = load_tasks()
    (out_dir / 'prompts.json').write_text(json.dumps({k: v['prompt'] for k, v in tasks.items()}, indent=2, ensure_ascii=False), encoding='utf-8')
    refs = {task_id: make_reference(task) for task_id, task in tasks.items()}
    checked, checker_errors = validate_references(tasks, refs)
    (out_dir / 'reference_audit.json').write_text(json.dumps({
        'checked_cases': checked, 'mismatches': checker_errors,
        'result': 'PASS' if not checker_errors else 'FAIL',
    }, indent=2, ensure_ascii=False), encoding='utf-8')
    if checker_errors:
        raise RuntimeError(f'Brute-force audit found {len(checker_errors)} disagreement(s); see reference_audit.json. Evaluation stopped.')

    generated = {}
    generated_unavailable = {}
    for task_id, task in tasks.items():
        _, fn, ns = refs[task_id]
        cases, unavailable = build_generated_cases(task, fn, ns)
        generated[task_id] = cases
        generated_unavailable[task_id] = unavailable

    evaluations, failures = [], []
    counters = defaultdict(Counter)
    category_stats = defaultdict(Counter)
    problem_stats = defaultdict(Counter)
    task_names = {task_id: task['entry_point'] for task_id, task in tasks.items()}
    total = 0
    start = time.time()
    for model in MODEL_SOURCES:
        model_samples = load_model_samples(model['key'])
        for task_id, task in tasks.items():
            source_ref, ref_fn, ref_ns = refs[task_id]
            base_cases = list(task['base_input'])
            edge_cases = generated[task_id]
            # Precompute expected outputs from the trusted reference.
            base_expected = [ref_fn(*args) for args in base_cases]
            edge_expected = [c['expected'] for c in edge_cases]
            cohorts = select_cohorts(model_samples, task_id, model['key'])
            for cohort, sample_ids in cohorts.items():
                for sample_id in sample_ids:
                    source = model_samples[task_id][sample_id]
                    all_args = base_cases + [c['args'] for c in edge_cases]
                    response = run_candidate(source, task['entry_point'], task.get('contract', ''), all_args)
                    total += 1
                    rec = {
                        'evaluation_id': f"{model['key']}:{task_id}:{sample_id}:run{cohort}",
                        'task_id': task_id, 'problem': task_names[task_id],
                        'model_key': model['key'], 'model': model['display'],
                        'model_name': model['model_name'], 'model_version': model['model_version'],
                        'artifact': model['artifact'], 'artifact_url': model['source_url'],
                        'temperature': model['temperature'], 'top_p': model.get('top_p'),
                        'settings_source': model['artifact'], 'published_sample_id': sample_id,
                        'cohort': f'run-{cohort + 1}',
                    }
                    if response.get('status') != 'ok':
                        base_pass = False
                        rec.update({'sample_pass': False, 'base_failure_kind': response['status'],
                                    'base_failure': response.get('message', '')})
                        counters[(model['key'], rec['cohort'])]['total'] += 1
                        counters[(model['key'], rec['cohort'])]['sample_fail'] += 1
                        problem_stats[(task_id, model['key'])]['total'] += 1
                        problem_stats[(task_id, model['key'])]['sample_fail'] += 1
                        evaluations.append(rec)
                        continue
                    results = response['results']
                    base_results = results[:len(base_cases)]
                    edge_results = results[len(base_cases):]
                    base_pass = True
                    for args, expected, actual in zip(base_cases, base_expected, base_results):
                        if actual['status'] != 'ok' or not equal(actual.get('value'), expected, max(1e-8, float(task.get('atol', 0)))):
                            base_pass = False
                            rec['base_failure_kind'] = actual['status'] if actual['status'] != 'ok' else 'wrong_output'
                            rec['base_failure'] = actual.get('message', '')
                            break
                    rec['sample_pass'] = base_pass
                    counters[(model['key'], rec['cohort'])]['total'] += 1
                    problem_stats[(task_id, model['key'])]['total'] += 1
                    if not base_pass:
                        counters[(model['key'], rec['cohort'])]['sample_fail'] += 1
                        problem_stats[(task_id, model['key'])]['sample_fail'] += 1
                        evaluations.append(rec)
                        continue
                    counters[(model['key'], rec['cohort'])]['sample_pass'] += 1
                    problem_stats[(task_id, model['key'])]['sample_pass'] += 1
                    rec['generated_failures'] = 0
                    for category_case, expected, actual in zip(edge_cases, edge_expected, edge_results):
                        cat = category_case['category']
                        category_stats[(model['key'], cat)]['eligible'] += 1
                        if actual['status'] == 'ok' and equal(actual.get('value'), expected, max(1e-8, float(task.get('atol', 0)))):
                            continue
                        if actual['status'] == 'ok':
                            kind = 'wrong_output'
                            actual_value = jsonable(actual.get('value'))
                        elif actual['status'] == 'output_too_large':
                            kind = 'crash'; actual_value = '<output too large>'
                        else:
                            kind = actual['status']
                            actual_value = f"<{kind}: {actual.get('error', '')}: {actual.get('message', '')}>"
                        failure = {'category': cat, 'args': category_case['args'], 'actual': actual_value, 'kind': kind}
                        minimized, min_actual, min_kind, shrink_attempts = minimize_failure(
                            task, ref_fn, ref_ns, source, failure)
                        row = {
                            **rec, 'category': cat, 'initial_failure_kind': kind, 'failure_kind': min_kind,
                            'original_input': jsonable(category_case['args']),
                            'minimized_input': jsonable(minimized),
                            'expected_output': jsonable(ref_fn(*minimized)),
                            'actual_output': min_actual,
                            'shrink_attempts': shrink_attempts,
                            'shrink_method': 'bounded greedy reduction (up to 5 rounds; not a proof of global minimality)',
                            'solution': source,
                        }
                        failures.append(row)
                        rec['generated_failures'] += 1
                        category_stats[(model['key'], cat)]['failures'] += 1
                        category_stats[(model['key'], cat)][kind] += 1
                        problem_stats[(task_id, model['key'])]['generated_failures'] += 1
                    if rec['generated_failures']:
                        counters[(model['key'], rec['cohort'])]['edge_fail'] += 1
                        problem_stats[(task_id, model['key'])]['edge_fail'] += 1
                    evaluations.append(rec)
                print(f'[{total}] {model["key"]} {task_id} complete', flush=True)

    # Aggregate denominators and rates only from candidates passing every base input.
    aggregate = defaultdict(Counter)
    for (model_key, cohort), c in counters.items():
        for k, v in c.items(): aggregate[model_key][k] += v
    report = {
        'metadata': {
            'question': 'Among selected published solutions that pass HumanEval base_input, what share fail these generated edge probes?',
            'dataset': 'EvalPlus HumanEval+ v0.1.10; selected HumanEval/0-31, /33-38, /40, and /43 (40 tasks), each with canonical reference, contract, base_input, plus_input.',
            'sample_source_release': 'EvalPlus v0.1.0 pre-generated HumanEval+ code artifacts',
            'sampling': {'samples_per_cohort_per_model_per_problem': SAMPLES_PER_COHORT,
                         'cohort_seeds': SEEDS,
                         'note': 'Three disjoint fixed cohorts drawn from the published 200-sample temperature-0.8 artifacts. GPT-4 1106 preview has one greedy sample per task and is reported separately in run-1.'},
            'scope': 'These are not fresh API generations. Model versions not disclosed in source artifacts are explicitly marked unspecified.',
        'prompts_file': 'data/results/prompts.json (the benchmark prompts for all selected tasks); the original provider-side system-message wrapper was not published with these artifacts.',
            'edge_categories': CATEGORIES,
            'unavailable_categories_by_problem': generated_unavailable,
            'hand_check': {'status': 'pending', 'detail': 'See handcheck.py results and handcheck.json after audit.'},
            'elapsed_seconds': round(time.time() - start, 2),
            'sandbox': 'fresh Python child process; CPU/address-space/file-size/file-descriptor limits; seccomp denies file opens, network sockets, process creation/exec, mounts and ptrace; per-test alarm.',
        },
        'models': [], 'cohorts': [], 'category_stats': [], 'problem_stats': [],
        'evaluations': evaluations, 'failures': failures,
    }
    for model in MODEL_SOURCES:
        c = aggregate[model['key']]
        denominator = c['sample_pass']
        report['models'].append({
            **model, 'total_solutions': c['total'], 'sample_pass': denominator,
            'sample_fail': c['sample_fail'], 'sample_pass_rate': denominator / c['total'] if c['total'] else None,
            'generated_fail': c['edge_fail'], 'generated_fail_rate_given_sample_pass': c['edge_fail'] / denominator if denominator else None,
        })
    for (model_key, cohort), c in sorted(counters.items()):
        report['cohorts'].append({'model_key': model_key, 'cohort': cohort, **dict(c),
                                  'sample_pass_rate': c['sample_pass'] / c['total'] if c['total'] else None,
                                  'generated_fail_rate_given_sample_pass': c['edge_fail'] / c['sample_pass'] if c['sample_pass'] else None})
    for (model_key, category), c in sorted(category_stats.items()):
        report['category_stats'].append({'model_key': model_key, 'category': category, **dict(c),
                                         'failure_rate': c['failures'] / c['eligible'] if c['eligible'] else None})
    for (task_id, model_key), c in sorted(problem_stats.items()):
        report['problem_stats'].append({'task_id': task_id, 'problem': task_names[task_id], 'model_key': model_key, **dict(c),
                                        'sample_pass_rate': c['sample_pass'] / c['total'] if c['total'] else None,
                                        'generated_fail_rate_given_sample_pass': c['edge_fail'] / c['sample_pass'] if c['sample_pass'] else None})
    (out_dir / 'results.json').write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    print(f'Wrote {out_dir / "results.json"}; {total} candidate evaluations, {len(failures)} edge failure records')


if __name__ == '__main__':
    run()
