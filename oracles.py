"""Independent, intentionally simple checkers for the 40 selected HumanEval tasks.

These implementations favor clarity and exhaustive/simple algorithms over speed.
They are only exercised on bounded small inputs, not used to grade submissions.
"""
from collections import Counter
import math


def oracle(task_id, args):
    n = int(task_id.rsplit('/', 1)[1])
    if n == 0:
        xs, threshold = args
        return any(abs(xs[i] - xs[j]) < threshold for i in range(len(xs)) for j in range(i + 1, len(xs)))
    if n == 1:
        s, = args
        out, depth, start = [], 0, None
        for i, ch in enumerate(s):
            if ch == '(':
                if depth == 0: start = i
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth == 0 and start is not None: out.append(s[start:i + 1])
        return [''.join(ch for ch in group if not ch.isspace()) for group in out]
    if n == 2:
        x, = args
        return x - math.floor(x)
    if n == 3:
        ops, = args
        balance = 0
        for x in ops:
            balance += x
            if balance < 0: return True
        return False
    if n == 4:
        xs, = args
        avg = sum(xs) / len(xs)
        return sum(abs(x - avg) for x in xs) / len(xs)
    if n == 5:
        xs, sep = args
        out = []
        for i, x in enumerate(xs):
            if i: out.append(sep)
            out.append(x)
        return out
    if n == 6:
        s, = args
        depths, depth = [], 0
        for ch in s:
            if ch == '(':
                depth += 1
                if depth > len(depths): depths.append(depth)
            elif ch == ')': depth -= 1
            elif ch.isspace():
                if depths: depths[-1] = max(depths)
                depth = 0
        if depths: depths[-1] = max(depths)
        # The task asks for each group's maximum nesting depth.
        groups = s.split()
        return [max_depth(g) for g in groups]
    if n == 7:
        xs, sub = args
        return [x for x in xs if sub in x]
    if n == 8:
        xs, = args
        product = 1
        for x in xs: product *= x
        return (sum(xs), product)
    if n == 9:
        xs, = args
        out, high = [], None
        for x in xs:
            high = x if high is None else max(high, x)
            out.append(high)
        return out
    if n == 10:
        s, = args
        # Find the shortest suffix that makes the result a palindrome.
        for k in range(len(s) + 1):
            candidate = s + s[:k][::-1]
            if candidate == candidate[::-1]: return candidate
    if n == 11:
        a, b = args
        return ''.join(str(int(x) ^ int(y)) for x, y in zip(a, b))
    if n == 12:
        xs, = args
        if not xs: return None
        return max(xs, key=len)
    if n == 13:
        a, b = args
        return brute_gcd(a, b)
    if n == 14:
        s, = args
        return [s[:i] for i in range(1, len(s) + 1)]
    if n == 15:
        x, = args
        return ' '.join(str(i) for i in range(x + 1))
    if n == 16:
        s, = args
        return len(set(s.lower()))
    if n == 17:
        s, = args
        vals = {'o': 4, 'o|': 2, '.|': 1}
        return [vals[t] for t in s.split()]
    if n == 18:
        s, sub = args
        if sub == '': return len(s) + 1
        return sum(s.startswith(sub, i) for i in range(len(s) - len(sub) + 1))
    if n == 19:
        s, = args
        words = s.split()
        names = ['zero','one','two','three','four','five','six','seven','eight','nine']
        return ' '.join(sorted(words, key=names.index))
    if n == 20:
        xs, = args
        best = None
        for i in range(len(xs)):
            for j in range(i + 1, len(xs)):
                d = abs(xs[i] - xs[j])
                if best is None or d < best[0]: best = (d, xs[i], xs[j])
        return (best[1], best[2])
    if n == 21:
        xs, = args
        lo, hi = min(xs), max(xs)
        return [(x - lo) / (hi - lo) for x in xs]
    if n == 22:
        xs, = args
        return [x for x in xs if type(x) is int]
    if n == 23:
        s, = args
        return len(s)
    if n == 24:
        x, = args
        return max(d for d in range(1, x) if x % d == 0)
    if n == 25:
        x, = args
        out, d = [], 2
        while d * d <= x:
            while x % d == 0:
                out.append(d); x //= d
            d += 1
        if x > 1: out.append(x)
        return out
    if n == 26:
        xs, = args
        counts = Counter(xs)
        return [x for x in xs if counts[x] == 1]
    if n == 27:
        s, = args
        return ''.join(ch.lower() if ch.isupper() else ch.upper() for ch in s)
    if n == 28:
        xs, = args
        return ''.join(xs)
    if n == 29:
        xs, prefix = args
        return [x for x in xs if x.startswith(prefix)]
    if n == 30:
        xs, = args
        return [x for x in xs if x > 0]
    if n == 31:
        x, = args
        return x > 1 and not any(x % d == 0 for d in range(2, x))
    if n == 32:
        xs, x = args
        return sum(c * (x ** i) for i, c in enumerate(xs))
    if n == 33:
        xs, = args
        slots = list(range(0, len(xs), 3))
        ordered = sorted(xs[i] for i in slots)
        out = list(xs)
        for i, value in zip(slots, ordered): out[i] = value
        return out
    if n == 34:
        xs, = args
        return sorted(set(xs))
    if n == 35:
        xs, = args
        return max(xs)
    if n == 36:
        x, = args
        return sum(str(i).count('7') for i in range(x) if i % 11 == 0 or i % 13 == 0)
    if n == 37:
        xs, = args
        slots = list(range(0, len(xs), 2))
        ordered = sorted(xs[i] for i in slots)
        out = list(xs)
        for i, value in zip(slots, ordered): out[i] = value
        return out
    if n == 38:
        s, = args
        out = []
        for i in range(0, len(s), 3):
            group = s[i:i + 3]
            out.append(group[2] + group[:2] if len(group) == 3 else group)
        return ''.join(out)
    if n == 40:
        xs, = args
        return any(xs[i] + xs[j] + xs[k] == 0
                   for i in range(len(xs)) for j in range(i + 1, len(xs))
                   for k in range(j + 1, len(xs)))
    if n == 43:
        xs, = args
        return any(xs[i] + xs[j] == 0
                   for i in range(len(xs)) for j in range(i + 1, len(xs)))
    raise KeyError(task_id)


def max_depth(s):
    depth = high = 0
    for ch in s:
        if ch == '(': depth += 1; high = max(high, depth)
        elif ch == ')': depth -= 1
    return high


def brute_gcd(a, b):
    return max(d for d in range(1, min(abs(a), abs(b)) + 1) if a % d == 0 and b % d == 0)


def is_prime_brute(n):
    return n > 1 and all(n % d for d in range(2, n))
