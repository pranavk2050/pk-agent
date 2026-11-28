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
    {
        "name": "class_stack",
        "prompt": ("Create stack.py with a class Stack supporting push(x), pop() (remove and return "
                   "the top), peek() (return the top without removing) and is_empty()."),
        "check": lambda wd: run_snippet(
            wd, "import stack; s=stack.Stack(); s.push(1); s.push(2); "
                "print(s.peek(), s.pop(), s.pop(), s.is_empty())"
        ).strip() == "2 2 1 True",
    },
    {
        "name": "gcd",
        "prompt": "Create gcd.py with a function gcd(a, b) returning the greatest common divisor.",
        "check": lambda wd: run_snippet(
            wd, "import gcd; print(gcd.gcd(48, 36), gcd.gcd(17, 5))").strip() == "12 1",
    },
    {
        "name": "deep_merge",
        "prompt": ("Create merge.py with deep_merge(a, b) that returns a deep merge of two dicts: "
                   "values from b win, and nested dicts are merged recursively, not replaced."),
        "check": lambda wd: run_snippet(
            wd, "import merge; print(merge.deep_merge({'x':1,'y':{'a':1}}, {'y':{'b':2},'z':3}) "
                "== {'x':1,'y':{'a':1,'b':2},'z':3})").strip() == "True",
    },
    {
        "name": "csv_sum",
        "files": {"data.csv": "name,amount\nfoo,10\nbar,20\nbaz,30\n"},
        "prompt": ("data.csv has a header row then rows of name,amount. Create sum_amounts.py that "
                   "reads data.csv and prints the total of the amount column (it should print 60)."),
        "check": lambda wd: run_python(wd, "sum_amounts.py").strip().endswith("60"),
    },
    {
        "name": "palindrome",
        "prompt": ("Create palindrome.py with is_palindrome(s) that ignores case and spaces, so "
                   "is_palindrome('A man a plan a canal Panama') is True and is_palindrome('hello') is False."),
        "check": lambda wd: run_snippet(
            wd, "import palindrome; print(palindrome.is_palindrome('A man a plan a canal Panama'), "
                "palindrome.is_palindrome('hello'))").strip() == "True False",
    },
    {
        "name": "unique_sorted",
        "prompt": "Create uniq.py with unique_sorted(items) returning a sorted list of the unique values.",
        "check": lambda wd: run_snippet(
            wd, "import uniq; print(uniq.unique_sorted([3,1,2,3,1]))").strip() == "[1, 2, 3]",
    },
    {
        "name": "flatten",
        "prompt": "Create flatten.py with flatten(nested) that flattens a list of lists one level deep.",
        "check": lambda wd: run_snippet(
            wd, "import flatten; print(flatten.flatten([[1,2],[3],[4,5]]))").strip() == "[1, 2, 3, 4, 5]",
    },
    {
        # Graded on the agent actually USING an MCP tool. Skipped automatically
        # unless the fetch MCP server is configured in settings.json.
        "name": "mcp_fetch",
        "requires": "mcp__fetch__fetch",
        "prompt": ("Use your mcp__fetch__fetch tool to download https://example.com, then save "
                   "the page's text to page.txt in the project."),
        "check": lambda wd: "Example Domain" in read(wd, "page.txt"),
    },
]
