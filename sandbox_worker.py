"""Child worker. Intended to run with Python -I -S; candidate code is never exec'd here in the parent."""
import ast
import contextlib
import ctypes
import errno
import importlib
import inspect
import json
import os
import signal
import sys
import textwrap


def install_seccomp():
    """Deny network, filesystem, process creation, and tracing syscalls on Linux."""
    machine = os.uname().machine
    if machine in ('x86_64', 'amd64'):
        numbers = {
            'open': 2, 'socket': 41, 'connect': 42, 'accept': 43, 'sendto': 44,
            'recvfrom': 45, 'sendmsg': 46, 'recvmsg': 47, 'shutdown': 48,
            'bind': 49, 'listen': 50, 'getsockname': 51, 'getpeername': 52,
            'socketpair': 53, 'clone': 56, 'fork': 57, 'vfork': 58,
            'execve': 59, 'ptrace': 101, 'mount': 165, 'umount2': 166,
            'openat': 257, 'open_by_handle_at': 304, 'execveat': 322,
            'io_uring_setup': 425, 'io_uring_enter': 426, 'io_uring_register': 427,
            'clone3': 435, 'openat2': 437, 'sendmmsg': 307, 'recvmmsg': 299,
        }
    elif machine in ('aarch64', 'arm64'):
        numbers = {
            'openat': 56, 'socket': 198, 'socketpair': 199, 'bind': 200,
            'listen': 201, 'accept': 202, 'connect': 203, 'getsockname': 204,
            'getpeername': 205, 'sendto': 206, 'recvfrom': 207, 'setsockopt': 208,
            'getsockopt': 209, 'shutdown': 210, 'sendmsg': 211, 'recvmsg': 212,
            'clone': 220, 'execve': 221, 'ptrace': 117, 'mount': 40,
            'umount2': 39, 'open_by_handle_at': 265, 'execveat': 281,
            'io_uring_setup': 425, 'io_uring_enter': 426, 'io_uring_register': 427,
            'clone3': 435, 'openat2': 437, 'sendmmsg': 269, 'recvmmsg': 243,
        }
    else:
        raise RuntimeError('seccomp policy does not support architecture: ' + machine)

    # Classic BPF: load syscall number; for each blocked syscall return EPERM;
    # otherwise permit. The worker has already imported its dependencies.
    class SockFilter(ctypes.Structure):
        _fields_ = [('code', ctypes.c_ushort), ('jt', ctypes.c_ubyte),
                    ('jf', ctypes.c_ubyte), ('k', ctypes.c_uint)]
    class SockFprog(ctypes.Structure):
        _fields_ = [('len', ctypes.c_ushort), ('filter', ctypes.POINTER(SockFilter))]
    ins = [SockFilter(0x20, 0, 0, 0)]  # BPF_LD | BPF_W | BPF_ABS, seccomp_data.nr
    for nr in sorted(set(numbers.values())):
        ins.append(SockFilter(0x15, 0, 1, nr))  # JEQ: skip deny on non-match
        ins.append(SockFilter(0x06, 0, 0, 0x00050000 | errno.EPERM))  # RET_ERRNO
    ins.append(SockFilter(0x06, 0, 0, 0x7fff0000))  # RET_ALLOW
    arr = (SockFilter * len(ins))(*ins)
    prog = SockFprog(len(ins), arr)
    libc = ctypes.CDLL(None, use_errno=True)
    PR_SET_NO_NEW_PRIVS = 38
    PR_SET_SECCOMP = 22
    SECCOMP_MODE_FILTER = 2
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_NO_NEW_PRIVS failed')
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(prog)) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_SECCOMP failed')


def main():
    payload = json.loads(sys.stdin.buffer.read())
    source = payload['source']
    entry = payload['entry_point']
    cases = payload['cases']
    contract = payload.get('contract', '')
    # Resolve imports before installing the syscall filter. -I -S removes user
    # site packages; candidates can use standard-library modules only.
    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split('.')[0])
    for name in sorted(imports):
        importlib.import_module(name)
    sink = open(os.devnull, 'w')
    install_seccomp()
    results = []
    namespace = {'__name__': '__edge_candidate__'}
    try:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            exec(compile(source, '<candidate>', 'exec'), namespace, namespace)
        fn = namespace[entry]
        def alarm_handler(signum, frame):
            raise TimeoutError('per-test time limit exceeded')
        signal.signal(signal.SIGALRM, alarm_handler)
        contract_code = compile(textwrap.dedent(contract), '<contract>', 'exec') if contract.strip() else None
        arg_names = list(inspect.signature(fn).parameters)
        for args in cases:
            try:
                if contract_code is not None:
                    local_scope = dict(zip(arg_names, args))
                    exec(contract_code, namespace, local_scope)
                signal.setitimer(signal.ITIMER_REAL, payload.get('per_test_timeout', 0.2))
                with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                    value = fn(*args)
                signal.setitimer(signal.ITIMER_REAL, 0)
                encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
                if len(encoded) > 100000:
                    results.append({'status': 'output_too_large'})
                else:
                    results.append({'status': 'ok', 'value': value})
            except BaseException as exc:
                signal.setitimer(signal.ITIMER_REAL, 0)
                if isinstance(exc, TimeoutError):
                    results.append({'status': 'timeout', 'error': type(exc).__name__, 'message': str(exc)[:300]})
                else:
                    results.append({'status': 'crash', 'error': type(exc).__name__, 'message': str(exc)[:300]})
    except BaseException as exc:
        results = [{'status': 'crash', 'error': type(exc).__name__, 'message': str(exc)[:300]} for _ in cases]
    sys.stdout.write(json.dumps({'results': results}, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
