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


def run_snippet(workdir, code):
    """Run a one-off snippet in the workspace so a check can import and exercise
    whatever module the agent produced. Returns combined output ('' on failure)."""
    try:
        result = subprocess.run([sys.executable, "-c", code], cwd=workdir,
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

    # --- harder: these are meant to sometimes fail, so the score discriminates ---
    {
        "name": "multi_file",
        "prompt": ("Create two files: mathutils.py containing a function factorial(n), "
                   "and main.py that imports factorial from mathutils and prints factorial(6). "
                   "Then run main.py."),
        "check": lambda wd: run_python(wd, "main.py").strip().endswith("720")
                 and os.path.exists(os.path.join(wd, "mathutils.py")),
    },
    {
        "name": "edge_cases_prime",
        "prompt": ("Create primes.py with a function is_prime(n) that returns True only for "
                   "prime numbers. Negative numbers, 0 and 1 must return False; 2 must return True."),
        "check": lambda wd: run_snippet(
            wd, "import primes; print([primes.is_prime(n) for n in [-3,0,1,2,3,4,17]])"
        ).strip() == "[False, False, False, True, True, False, True]",
    },
    {
        "name": "refactor_words",
        "files": {"strings.py": "def reverse_words(s):\n    return s[::-1]\n"},
        "prompt": ("strings.py has reverse_words(s). Right now it reverses the characters, but it "
                   "should reverse the ORDER of the words instead. Fix it so "
                   "reverse_words('hello world foo') returns 'foo world hello'."),
        "check": lambda wd: run_snippet(
            wd, "import strings; print(strings.reverse_words('hello world foo'))"
        ).strip() == "foo world hello",
    },
    {
        "name": "wordcount",
        "prompt": ("Create wordcount.py with a function count_words(text) that returns a dict mapping "
                   "each word to how many times it appears, case-insensitively, splitting on whitespace."),
        "check": lambda wd: run_snippet(
            wd, "import wordcount; print(wordcount.count_words('The the THE cat') == {'the': 3, 'cat': 1})"
        ).strip() == "True",
    },
]
