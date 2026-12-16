from __future__ import annotations
import gzip
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
TASK_IDS = [f'HumanEval/{i}' for i in list(range(32)) + list(range(33, 39)) + [40, 43]]

MODEL_SOURCES = [
    {
        'key': 'chatgpt-t08', 'display': 'ChatGPT (publisher version unspecified)',
        'model_name': 'ChatGPT', 'model_version': 'Not specified in the published artifact',
        'temperature': 0.8, 'top_p': None, 'source_file': 'chatgpt_temp_0.8.zip',
        'source_url': 'https://github.com/evalplus/evalplus/releases/download/v0.1.0/chatgpt_temp_0.8.zip',
        'artifact': 'EvalPlus v0.1.0 release; chatgpt_temp_0.8.zip',
        'published_sampling': '200 samples/task; temperature 0.8 (EvalPlus release notes)',
    },
    {
        'key': 'codellama7b-t08', 'display': 'Code Llama 7B (revision unspecified)',
        'model_name': 'Code Llama', 'model_version': '7B; checkpoint revision not stated',
        'temperature': 0.8, 'top_p': 0.95, 'source_file': 'code-llama-7b_temp_0.8.zip',
        'source_url': 'https://github.com/evalplus/evalplus/releases/download/v0.1.0/code-llama-7b_temp_0.8.zip',
        'artifact': 'EvalPlus v0.1.0 release; code-llama-7b_temp_0.8.zip',
        'published_sampling': '200 samples/task; temperature 0.8 (EvalPlus release notes)',
    },
    {
        'key': 'mistral7b-t08', 'display': 'Mistral 7B (revision unspecified)',
        'model_name': 'Mistral', 'model_version': '7B; checkpoint revision not stated',
        'temperature': 0.8, 'top_p': 0.95, 'source_file': 'mistral-7b_temp_0.8.zip',
        'source_url': 'https://github.com/evalplus/evalplus/releases/download/v0.1.0/mistral-7b_temp_0.8.zip',
        'artifact': 'EvalPlus v0.1.0 release; mistral-7b_temp_0.8.zip',
        'published_sampling': '200 samples/task; temperature 0.8 (EvalPlus release notes)',
    },
    {
        'key': 'gpt4-1106-greedy', 'display': 'GPT-4 1106 preview (greedy)',
        'model_name': 'GPT-4', 'model_version': 'gpt-4-1106-preview',
        'temperature': 0.0, 'top_p': None, 'source_file': 'gpt-4-1106-preview_temp_0.0.zip',
        'source_url': 'https://github.com/evalplus/evalplus/releases/download/v0.1.0/gpt-4-1106-preview_temp_0.0.zip',
        'artifact': 'EvalPlus v0.1.0 release; gpt-4-1106-preview_temp_0.0.zip',
        'published_sampling': 'one greedy sample/task (artifact/release description)',
    },
]


def load_tasks():
    path = DATA / 'benchmarks' / 'HumanEvalPlus.jsonl.gz'
    tasks = {}
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            d = json.loads(line)
            if d['task_id'] in TASK_IDS:
                tasks[d['task_id']] = d
    if len(tasks) != len(TASK_IDS):
        raise RuntimeError(f'Expected {len(TASK_IDS)} selected tasks, got {len(tasks)}')
    for task_id, task in tasks.items():
        if not task.get('canonical_solution') or not task.get('test') or not task.get('base_input'):
            raise RuntimeError(f'Missing reference/tests for selected task {task_id}')
    return tasks


def sample_members(source):
    archive = DATA / 'raw' / source['source_file']
    if not archive.exists():
        raise FileNotFoundError(f'Missing published artifact {archive}')
    samples = {}
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if not name.endswith('.py'):
                continue
            m = re.search(r'HumanEval_(\d+)/(\d+)\.py$', name)
            if not m:
                continue
            task_id, sample_id = f'HumanEval/{int(m.group(1))}', int(m.group(2))
            if task_id not in TASK_IDS:
                continue
            samples.setdefault(task_id, {})[sample_id] = z.read(name).decode('utf-8', errors='replace')
    return samples


def load_model_samples(model_key):
    source = next(x for x in MODEL_SOURCES if x['key'] == model_key)
    return sample_members(source)


def load_all_samples():
    return {source['key']: sample_members(source) for source in MODEL_SOURCES}
