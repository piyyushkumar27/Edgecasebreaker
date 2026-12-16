from __future__ import annotations
import copy
import inspect
import random
import re
import textwrap

CATEGORIES = [
    'empty_input', 'single_element', 'duplicates', 'negatives', 'zero',
    'very_large_values', 'sorted', 'reverse_sorted', 'large_sizes', 'unicode', 'whitespace', 'random_fuzz',
]


def _walk_transform(value, category, rng):
    if category == 'random_fuzz':
        if isinstance(value, bool) or value is None: return value
        if isinstance(value, int): return rng.randint(-10, 10)
        if isinstance(value, float): return rng.randint(-10, 10) / 3
        if isinstance(value, str):
            alphabet = 'abZ09 _\\t\\n-é🙂'
            return ''.join(rng.choice(alphabet) for _ in range(min(max(len(value), 1), 16)))
        if isinstance(value, list):
            if not value: return []
            if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in value):
                return [rng.randint(-10, 10) for _ in value]
            return [_walk_transform(x, category, rng) for x in value]
    if isinstance(value, list):
        if category == 'empty_input': return []
        if category == 'single_element': return value[:1]
        if category == 'duplicates' and value:
            return [copy.deepcopy(value[0]), copy.deepcopy(value[0])]
        if category in ('sorted', 'reverse_sorted') and value and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in value):
            return sorted(value, reverse=(category == 'reverse_sorted'))
        if category == 'large_sizes' and value:
            return (value * (64 // len(value) + 1))[:64]
        return [_walk_transform(x, category, rng) for x in value]
    if isinstance(value, str):
        if category == 'empty_input': return ''
        if category == 'single_element': return value[:1]
        if category == 'duplicates': return value[:1] * 2 if value else value
        if category == 'large_sizes' and value: return (value * (128 // len(value) + 1))[:128]
        if category == 'unicode': return 'Aé🙂\u00a0' + value[:4]
        if category == 'whitespace': return ' \t' + value[:4] + '  \n'
        return value
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        if category == 'negatives': return -abs(value) if value != 0 else -1
        if category == 'zero': return 0
        if category == 'very_large_values': return (-10**12 if value < 0 else 10**12) if isinstance(value, int) else (-1e12 if value < 0 else 1e12)
    return value


def _transform_args(args, category, rng):
    # Scalar-only numerical tasks still get boundary values; structured categories
    # transform every compatible leaf without changing the argument count.
    out = []
    for value in args:
        new = _walk_transform(value, category, rng)
        if new == value and category in ('empty_input', 'single_element', 'duplicates', 'sorted', 'reverse_sorted', 'large_sizes'):
            # Small scalar boundaries for tasks whose interface has no list/string.
            if isinstance(value, int) and not isinstance(value, bool):
                if category == 'empty_input': new = 0
                elif category == 'single_element': new = 1
                elif category == 'duplicates': new = value
                elif category == 'large_sizes': new = 128
        out.append(new)
    return out


def contract_ok(fn, contract, args, namespace):
    try:
        if contract.strip():
            names = list(inspect.signature(fn).parameters)
            local_scope = dict(zip(names, args))
            exec(compile(textwrap.dedent(contract), '<benchmark-contract>', 'exec'), namespace, local_scope)
        return True
    except Exception:
        return False


def _safe_reference_input(task_id, args):
    # Protect the trusted oracle from unbounded work / output when a generic
    # mutation would violate the task's practical test scale.
    number = int(task_id.rsplit('/', 1)[1])
    caps = {15: 10000, 24: 100000, 25: 100000000, 31: 1000000, 36: 10000, 39: 10}
    cap = caps.get(number, 10**12)
    def walk(x):
        if isinstance(x, (int, float)) and not isinstance(x, bool): return abs(x) <= cap
        if isinstance(x, str): return len(x) <= 2048
        if isinstance(x, (list, tuple)): return len(x) <= 256 and all(walk(y) for y in x)
        return True
    return all(walk(x) for x in args)


def build_generated_cases(task, ref_fn, ref_ns, seed=20261215):
    rng = random.Random(seed + int(task['task_id'].rsplit('/', 1)[1]))
    generated, unavailable = [], []
    seeds = task['base_input'][:min(8, len(task['base_input']))]
    for category in CATEGORIES:
        found = None
        for base in seeds:
            variants = [_transform_args(base, category, rng)]
            if category in ('sorted', 'reverse_sorted'):
                # Also perturb any numeric list nested inside a string-list-like argument
                # through the same type-aware transform; the primary variant is enough.
                pass
            for args in variants:
                try:
                    if args == base or not _safe_reference_input(task['task_id'], args):
                        continue
                    if not contract_ok(ref_fn, task['contract'], args, ref_ns):
                        continue
                    expected = ref_fn(*args)
                    found = {'category': category, 'args': args, 'expected': expected}
                    break
                except Exception:
                    continue
            if found is not None:
                break
        if found is None:
            unavailable.append(category)
        else:
            generated.append(found)
    return generated, unavailable
