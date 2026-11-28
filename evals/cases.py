"""Eval cases: does the agent actually complete real tasks?

Each case is a dict:
  name    a short label
  files   optional {filename: contents} seeded into the workspace first
  prompt  what the user would type
  check   check(workdir) -> bool, run after the agent finishes

Checks look at the *result* in the workspace (files created, code that runs),
not at what the agent said. That's what makes this a measure of task success
rather than of how confident the reply sounded. Add your own cases here.
"""

import os
import subprocess
import sys


def read(workdir, name):
    """File contents, or '' if the agent never created it."""
    try:
        with open(os.path.join(workdir, name), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def run_python(workdir, name):
    """Run a produced script and return its combined output ('' if it can't run)."""
    if not os.path.exists(os.path.join(workdir, name)):
        return ""
    try:
        result = subprocess.run([sys.executable, name], cwd=workdir,
                                capture_output=True, text=True, timeout=30)
        return result.stdout + result.stderr
    except (OSError, subprocess.SubprocessError):
        return ""


CASES = [
    {
        "name": "create_file",
        "prompt": "Create a file greeting.txt whose only content is exactly this line: Hello, World!",
        "check": lambda wd: read(wd, "greeting.txt").strip() == "Hello, World!",
    },
    {
        "name": "python_fib",
        "prompt": ("Create fib.py that prints the first five Fibonacci numbers "
                   "starting from 0 (so 0, 1, 1, 2, 3), one per line, then run it."),
        "check": lambda wd: [line.strip() for line in run_python(wd, "fib.py").split()][:5]
                 == ["0", "1", "1", "2", "3"],
    },
    {
        "name": "fix_bug",
        "files": {"calc.py": "def add(a, b):\n    return a - b\n\n\n"
                             "if __name__ == '__main__':\n    print(add(2, 3))\n"},
        "prompt": "calc.py has a bug: add() subtracts instead of adding. Fix it so running calc.py prints 5.",
        "check": lambda wd: run_python(wd, "calc.py").strip().endswith("5"),
    },
    {
        "name": "search_files",
        "files": {"a.txt": "nothing here", "b.txt": "this line has a TODO marker", "c.txt": "also nothing"},
        "prompt": ("Exactly one of the .txt files contains the word TODO. Find which file it is "
                   "and write just that filename into answer.txt."),
        "check": lambda wd: "b.txt" in read(wd, "answer.txt"),
    },
]
