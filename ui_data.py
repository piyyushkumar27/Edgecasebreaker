"""Presentation-only helpers for the Streamlit app. No candidate code is executed here."""
from __future__ import annotations
from collections import defaultdict

# Display groupings for navigation; these are not upstream benchmark labels.
PROBLEM_TYPES = {
    'has_close_elements': 'Lists & arrays',
    'separate_paren_groups': 'Strings & parsing',
    'truncate_number': 'Math & number theory',
    'below_zero': 'Lists & arrays',
    'mean_absolute_deviation': 'Math & number theory',
    'intersperse': 'Lists & arrays',
    'parse_nested_parens': 'Strings & parsing',
    'filter_by_substring': 'Strings & parsing',
    'sum_product': 'Lists & arrays',
    'rolling_max': 'Lists & arrays',
    'make_palindrome': 'Strings & parsing',
    'string_xor': 'Strings & parsing',
    'longest': 'Strings & parsing',
    'greatest_common_divisor': 'Math & number theory',
    'all_prefixes': 'Strings & parsing',
    'string_sequence': 'Strings & parsing',
    'count_distinct_characters': 'Strings & parsing',
    'parse_music': 'Strings & parsing',
    'how_many_times': 'Strings & parsing',
    'sort_numbers': 'Sorting & ordering',
    'find_closest_elements': 'Lists & arrays',
    'rescale_to_unit': 'Math & number theory',
    'filter_integers': 'Lists & arrays',
    'strlen': 'Strings & parsing',
    'largest_divisor': 'Math & number theory',
    'factorize': 'Math & number theory',
    'remove_duplicates': 'Lists & arrays',
    'flip_case': 'Strings & parsing',
    'concatenate': 'Strings & parsing',
    'filter_by_prefix': 'Strings & parsing',
    'get_positive': 'Lists & arrays',
    'is_prime': 'Math & number theory',
    'sort_third': 'Sorting & ordering',
    'unique': 'Sorting & ordering',
    'max_element': 'Lists & arrays',
    'fizz_buzz': 'Math & number theory',
    'sort_even': 'Sorting & ordering',
    'decode_cyclic': 'Strings & parsing',
    'triples_sum_to_zero': 'Search & combinations',
    'pairs_sum_to_zero': 'Search & combinations',
}

DIFFICULTY_LABEL = 'Not rated by source'


def make_view_records(report: dict, prompts: dict) -> list[dict]:
    failures_by_id = defaultdict(list)
    for failure in report.get('failures', []):
        failures_by_id[failure['evaluation_id']].append(failure)

    rows = []
    for row in report.get('evaluations', []):
        task_id = row['task_id']
        name = row.get('problem', task_id)
        frows = failures_by_id.get(row['evaluation_id'], [])
        categories = sorted({f['category'] for f in frows})
        prompt_text = prompts.get(task_id, '')
        rows.append({
            **row,
            'problem_type': PROBLEM_TYPES.get(name, 'Other'),
            'difficulty': DIFFICULTY_LABEL,
            'failure_categories': categories,
            'edge_fail': bool(row.get('generated_failures', 0)),
            'search_text': f"{name} {task_id} {PROBLEM_TYPES.get(name, 'Other')} {prompt_text}".casefold(),
        })
    return rows


def filter_records(
    records: list[dict],
    *,
    search: str = '',
    problem_types: set[str] | None = None,
    model_keys: set[str] | None = None,
    categories: set[str] | None = None,
    pass_fail: str = 'All',
    difficulties: set[str] | None = None,
) -> list[dict]:
    """Apply all UI filters conjunctively; safe to test without importing Streamlit."""
    query = search.casefold().strip()
    filtered = []
    for row in records:
        if query and query not in row.get('search_text', '').casefold():
            continue
        if problem_types and row.get('problem_type') not in problem_types:
            continue
        if model_keys and row.get('model_key') not in model_keys:
            continue
        if categories and not (categories & set(row.get('failure_categories', []))):
            continue
        if difficulties and row.get('difficulty') not in difficulties:
            continue

        sample_pass = bool(row.get('sample_pass'))
        edge_fail = bool(row.get('edge_fail'))
        if pass_fail == 'Passed samples' and not sample_pass:
            continue
        if pass_fail == 'Failed samples' and sample_pass:
            continue
        if pass_fail == 'Failed generated cases' and not (sample_pass and edge_fail):
            continue
        if pass_fail == 'No generated failures' and not (sample_pass and not edge_fail):
            continue
        filtered.append(row)
    return filtered


def problem_rollup(records: list[dict]) -> list[dict]:
    """Return problem-level rates using only base-passing candidate solutions."""
    grouped = defaultdict(lambda: {'tested': 0, 'sample_pass': 0, 'edge_fail': 0, 'name': '', 'problem_type': ''})
    for row in records:
        key = row['task_id']
        item = grouped[key]
        item['tested'] += 1
        item['name'] = row.get('problem', key)
        item['problem_type'] = row.get('problem_type', 'Other')
        if row.get('sample_pass'):
            item['sample_pass'] += 1
            if row.get('edge_fail'):
                item['edge_fail'] += 1
    output = []
    for task_id, item in grouped.items():
        item['task_id'] = task_id
        item['failure_rate'] = item['edge_fail'] / item['sample_pass'] if item['sample_pass'] else 0.0
        output.append(item)
    return output


def cohort_problem_rates(records: list[dict]) -> list[dict]:
    grouped = defaultdict(lambda: {'eligible': 0, 'failures': 0})
    labels = {}
    for row in records:
        if not row.get('sample_pass'):
            continue
        key = (row['task_id'], row['model_key'], row['cohort'])
        grouped[key]['eligible'] += 1
        grouped[key]['failures'] += int(bool(row.get('edge_fail')))
        labels[key] = row.get('problem', row['task_id'])
    result = []
    for (task_id, model_key, cohort), counts in grouped.items():
        result.append({
            'dimension': task_id, 'task_id': task_id,
            'problem': labels[(task_id, model_key, cohort)],
            'model_key': model_key, 'cohort': cohort,
            'eligible': counts['eligible'], 'failures': counts['failures'],
            'rate': counts['failures'] / counts['eligible'] if counts['eligible'] else 0.0,
        })
    return result
