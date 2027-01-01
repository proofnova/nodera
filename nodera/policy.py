"""Reviewed policy code. Its process only sees affordable labels, scores and a draw."""

import ctypes
import errno
import json
import random
import subprocess
import sys
from pathlib import Path


def learn(a):
    history = a["history"]
    if len(history) < 16:
        return
    recent = history[-8:]
    change = (sum(h["correct"] for h in recent) - sum(h["correct"] for h in history[-16:-8])) / 8
    value = change / max(1, sum(h["cost"] for h in recent))
    scores = a["learning"].setdefault("scores", {})
    for name in dict.fromkeys(h["action"] for h in recent):
        entry = scores.setdefault(name, [0.0, 0])
        entry[0] += value
        entry[1] += 1


def choose(options, scores, epsilon, seed, priorities=None):
    rng = random.Random(seed)
    if rng.random() < epsilon:
        return rng.choice(options), "random"
    means = {name: scores.get(name, [0, 1])[0] / scores.get(name, [0, 1])[1] for name in options}
    if priorities is not None:
        # Role preferences weight exploration of the shared language. The actor's
        # observed gain per point can raise or lower the preference for an action.
        weights = [priorities.get(k, 1) * 2 ** max(-3, min(3, means[k] * 8)) for k in options]
        return rng.choices(options, weights=weights)[0], "policy"
    best = max(means.values())
    return rng.choice([name for name in options if means[name] == best]), "policy"


def restrict():
    # Default-deny system calls after imports, including open*, socket*, exec* and fork*.
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x00050000 | errno.EPERM)
    if not ctx:
        raise RuntimeError("cannot initialize seccomp")
    for name in (
        "read write close brk mremap munmap mmap mprotect madvise futex "
        "rt_sigaction rt_sigreturn rt_sigprocmask clock_gettime exit exit_group"
    ).split():
        number = lib.seccomp_syscall_resolve_name(name.encode())
        if number >= 0 and lib.seccomp_rule_add(ctx, 0x7FFF0000, number, 0):
            raise RuntimeError("cannot configure seccomp")
    if lib.seccomp_load(ctx):
        raise RuntimeError("cannot enforce seccomp")


class Selector:
    def __init__(self):
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-S", str(Path(__file__).resolve())],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env={},
            close_fds=True,
        )
        if self.process.stdout.readline().strip() != "ready":
            self.close()
            raise RuntimeError("policy isolation requires Linux and libseccomp.so.2")

    def select(self, packet):
        self.process.stdin.write(json.dumps(packet) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def close(self):
        self.process.stdin.close()
        self.process.wait()
        self.process.stdout.close()


if __name__ == "__main__":
    # Preload JSON and the random module before the syscall filter is applied.
    json.loads(json.dumps(choose(["wait"], {}, 0, 1)))
    restrict()
    print("ready", flush=True)
    for line in sys.stdin:
        print(json.dumps([choose(*item) for item in json.loads(line)]), flush=True)
