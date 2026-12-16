from edgebreaker.ui_data import filter_records, make_view_records, problem_rollup


def demo_records():
    report = {
        'evaluations': [
            {'evaluation_id': 'a', 'task_id': 'HumanEval/9', 'problem': 'rolling_max',
             'model_key': 'chatgpt', 'model': 'ChatGPT', 'sample_pass': True,
             'generated_failures': 1, 'cohort': 'run-1'},
            {'evaluation_id': 'b', 'task_id': 'HumanEval/9', 'problem': 'rolling_max',
             'model_key': 'mistral', 'model': 'Mistral', 'sample_pass': True,
             'generated_failures': 0, 'cohort': 'run-1'},
            {'evaluation_id': 'c', 'task_id': 'HumanEval/10', 'problem': 'make_palindrome',
             'model_key': 'chatgpt', 'model': 'ChatGPT', 'sample_pass': False,
             'generated_failures': 0, 'cohort': 'run-1'},
        ],
        'failures': [
            {'evaluation_id': 'a', 'category': 'negatives'},
        ],
    }
    prompts = {
        'HumanEval/9': 'rolling maximum of an integer list',
        'HumanEval/10': 'make a palindrome from a string',
    }
    return make_view_records(report, prompts)


def test_search_matches_problem_name_and_prompt_keyword():
    rows = demo_records()
    assert [x['evaluation_id'] for x in filter_records(rows, search='rolling')] == ['a', 'b']
    assert [x['evaluation_id'] for x in filter_records(rows, search='palindrome')] == ['c']


def test_filters_combine_model_type_category_and_pass_fail():
    rows = demo_records()
    result = filter_records(
        rows,
        search='integer list',
        problem_types={'Lists & arrays'},
        model_keys={'chatgpt'},
        categories={'negatives'},
        pass_fail='Failed generated cases',
        difficulties={'Not rated by source'},
    )
    assert [x['evaluation_id'] for x in result] == ['a']


def test_pass_fail_filters_are_distinct():
    rows = demo_records()
    assert [x['evaluation_id'] for x in filter_records(rows, pass_fail='Failed samples')] == ['c']
    assert [x['evaluation_id'] for x in filter_records(rows, pass_fail='No generated failures')] == ['b']


def test_problem_rollup_uses_only_sample_pass_solutions_for_rate():
    result = {x['task_id']: x for x in problem_rollup(demo_records())}
    assert result['HumanEval/9']['tested'] == 2
    assert result['HumanEval/9']['sample_pass'] == 2
    assert result['HumanEval/9']['edge_fail'] == 1
    assert result['HumanEval/9']['failure_rate'] == 0.5
    assert result['HumanEval/10']['sample_pass'] == 0
