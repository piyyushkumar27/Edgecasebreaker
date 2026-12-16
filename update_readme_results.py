from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'data' / 'results' / 'results.json'
HAND = ROOT / 'data' / 'results' / 'handcheck.json'
AUDIT = ROOT / 'data' / 'results' / 'reference_audit.json'
README = ROOT / 'README.md'


def pct(n, d): return f'{100*n/d:.1f}%' if d else 'n/a'


def main():
    report = json.loads(RESULTS.read_text(encoding='utf-8'))
    hand = json.loads(HAND.read_text(encoding='utf-8'))
    audit = json.loads(AUDIT.read_text(encoding='utf-8'))
    report['metadata']['hand_check'] = {
        'status': 'complete', 'checked': hand['checked'],
        'checker_errors': hand['checker_errors'],
        'confirmed_candidate_failures': hand['confirmed_candidate_failures'],
        'verdict_counts': hand['verdict_counts'],
    }
    report['metadata']['reference_audit'] = {
        'checked_cases': audit['checked_cases'], 'mismatches': len(audit['mismatches']),
        'result': audit['result'],
    }
    RESULTS.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')

    rows = []
    for m in report['models']:
        passed = m['sample_pass']
        failed = m['generated_fail']
        rate = pct(failed, passed)
        edge_pass = passed - failed
        rows.append(f"| {m['display']} | {m['total_solutions']} | {passed} ({pct(passed, m['total_solutions'])}) | {edge_pass}/{passed} ({pct(edge_pass, passed)}) | {failed}/{passed} ({rate}) |")
    table = '\n'.join([
        '| Artifact label | Candidate solutions tested | Passed base inputs | Passed all generated probes / base-pass solutions | Edge-failing base-pass solutions / base-pass solutions |',
        '|---|---:|---:|---:|---:|', *rows,
    ])
    text = README.read_text(encoding='utf-8')
    start = text.index('| Artifact label |')
    end = text.index('\n\n', start)
    text = text[:start] + table + text[end:]

    # Human-readable top categories, with actual trial denominators.
    cats = {}
    for r in report['category_stats']:
        c = cats.setdefault(r['category'], {'eligible': 0, 'failures': 0})
        c['eligible'] += r.get('eligible', 0); c['failures'] += r.get('failures', 0)
    topcats = sorted(cats.items(), key=lambda kv: (-kv[1]['failures'], kv[0]))
    category_table = '\n'.join([
        '| Edge category | Failures / eligible probes | Rate |', '|---|---:|---:|',
        *[f"| {name} | {c['failures']}/{c['eligible']} | {pct(c['failures'], c['eligible'])} |" for name, c in topcats],
    ])
    problem_counts = {}
    for r in report['problem_stats']:
        p = problem_counts.setdefault((r['task_id'], r['problem']), {'eligible': 0, 'sample_pass': 0, 'edge_fail': 0})
        p['eligible'] += r['total']; p['sample_pass'] += r.get('sample_pass', 0); p['edge_fail'] += r.get('edge_fail', 0)
    top_problems = sorted(problem_counts.items(), key=lambda kv: (-kv[1]['edge_fail'], kv[0][0]))[:10]
    problem_table = '\n'.join([
        '| Problem | Tested | Base pass | Generated-edge failures / base-pass solutions |', '|---|---:|---:|---:|',
        *[f"| {task_id} · `{name}` | {c['eligible']} | {c['sample_pass']} | {c['edge_fail']}/{c['sample_pass']} |" for (task_id, name), c in top_problems],
    ])
    cohort_rows = []
    for row in report['cohorts']:
        model_name = next(m['display'] for m in report['models'] if m['key'] == row['model_key'])
        edge_fail = row.get('edge_fail', 0)
        cohort_rows.append(f"| {model_name} · {row['cohort']} | {row['total']} | {row['sample_pass']} | {edge_fail}/{row['sample_pass']} ({pct(edge_fail, row['sample_pass'])}) |")
    cohort_table = '\n'.join(['| Cohort | Tested | Base pass | Edge failures / base pass |', '|---|---:|---:|---:|', *cohort_rows])
    all_pass = sum(m['sample_pass'] for m in report['models'])
    all_failed = sum(m['generated_fail'] for m in report['models'])
    overall = f"Across the included artifacts, **{all_failed}/{all_pass} ({pct(all_failed, all_pass)})** base-passing solutions failed at least one generated probe."
    summary = (
        overall + f" Reference audit: **{audit['checked_cases']}** safe bounded cases compared, **{len(audit['mismatches'])}** disagreements; status `{audit['result']}`. "
        f"Hand-check replay: **{hand['checked']}** distinct solution/input failures, **{hand['confirmed_candidate_failures']}** confirmed candidate failures, "
        f"**{hand['checker_errors']}** checker errors, verdicts `{json.dumps(hand['verdict_counts'], sort_keys=True)}`.\n\n"
        "### Generated failures by category\n\n" + category_table +
        "\n\nBy raw failure count, negatives and deterministic random fuzz caught the most; category denominators differ, so compare rates as well as counts.\n\n"
        "### Cohort variation\n\n" + cohort_table +
        "\n\n### Problem-level snapshot\n\n" + problem_table +
        "\n\nThe problem-level table above shows the ten selected tasks with the most base-pass solutions that failed at least one edge probe; **all selected tasks and per-model counts** are in `data/results/results.json`. These values are produced by this run only."
    )
    try:
        old_start = text.index('No category or model ranking should be inferred')
    except ValueError:
        try:
            old_start = text.index('Across the included artifacts, **')
        except ValueError:
            old_start = text.index('Reference audit:')
    old_end = text.index('\n\n## Run it', old_start)
    text = text[:old_start] + summary + text[old_end:]
    README.write_text(text, encoding='utf-8')
    print('README results updated from results.json, reference_audit.json, and handcheck.json')


if __name__ == '__main__': main()
