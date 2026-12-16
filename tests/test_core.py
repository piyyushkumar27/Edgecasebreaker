from edgebreaker.dataset import load_tasks, load_all_samples
from edgebreaker.edgecases import CATEGORIES, build_generated_cases
from edgebreaker.evaluate import equal, make_reference, validate_references
from edgebreaker.sandbox import run_candidate


def test_selected_tasks_have_oracles_and_sample_tests():
    tasks = load_tasks()
    assert len(tasks) == 40
    assert all(t['canonical_solution'] and t['base_input'] and t['plus_input'] and t['test'] for t in tasks.values())


def test_references_match_independent_bruteforce_checkers():
    tasks = load_tasks()
    refs = {task_id: make_reference(task) for task_id, task in tasks.items()}
    checked, mismatches = validate_references(tasks, refs)
    assert checked > 0
    assert mismatches == []


def test_public_samples_present_with_expected_count():
    samples = load_all_samples()
    assert len(samples) == 4
    for source in samples.values():
        assert len(source) == 40
        assert all(len(source[task_id]) >= 1 for task_id in source)
    for key in ('chatgpt-t08', 'codellama7b-t08', 'mistral7b-t08'):
        assert all(len(samples[key][task_id]) == 200 for task_id in samples[key])


def test_sandbox_executes_solution_and_blocks_network_and_file_access():
    code = '''
import socket

def f(path):
    try:
        socket.socket()
        network = "allowed"
    except Exception:
        network = "blocked"
    try:
        open(path).read()
        files = "allowed"
    except Exception:
        files = "blocked"
    return network, files
'''
    response = run_candidate(code, 'f', '', [['/etc/passwd']])
    assert response['status'] == 'ok'
    assert response['results'][0]['status'] == 'ok'
    assert response['results'][0]['value'] == ['blocked', 'blocked']


def test_sandbox_times_out_infinite_loop():
    code = 'def f(x):\n    while True: pass'
    response = run_candidate(code, 'f', '', [[1]], per_test_timeout=0.05, wall_timeout=3)
    assert response['status'] == 'ok'
    assert response['results'][0]['status'] == 'timeout'
