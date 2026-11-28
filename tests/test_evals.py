"""The eval harness logic, verified without a model by injecting fake solvers."""

import os
import unittest

from evals import cases
from evals.run import run_case


def case_by(name):
    return next(c for c in cases.CASES if c["name"] == name)


class EvalHarnessTest(unittest.TestCase):
    def test_perfect_solver_passes_and_noop_fails(self):
        case = case_by("create_file")

        def good(prompt, workdir):
            with open(os.path.join(workdir, "greeting.txt"), "w", encoding="utf-8") as f:
                f.write("Hello, World!\n")

        self.assertTrue(run_case(case, good)["passed"])
        self.assertFalse(run_case(case, lambda prompt, wd: None)["passed"])

    def test_check_actually_runs_the_code(self):
        case = case_by("fix_bug")  # seeded with a buggy calc.py

        def good(prompt, workdir):  # overwrite with a correct version
            with open(os.path.join(workdir, "calc.py"), "w", encoding="utf-8") as f:
                f.write("def add(a, b):\n    return a + b\n\n\nprint(add(2, 3))\n")

        self.assertTrue(run_case(case, good)["passed"])

    def test_agent_error_is_caught_not_raised(self):
        def boom(prompt, workdir):
            raise RuntimeError("model exploded")

        result = run_case(case_by("create_file"), boom)
        self.assertFalse(result["passed"])
        self.assertIn("agent error", result["note"])

    def test_case_requiring_missing_tool_is_skipped(self):
        case = {"name": "needs_mcp", "requires": "mcp__absent__tool", "prompt": "p",
                "check": lambda wd: True}
        result = run_case(case, lambda prompt, wd: None)
        self.assertTrue(result["skipped"])
        self.assertFalse(result["passed"])

    def test_every_case_is_well_formed(self):
        names = [c["name"] for c in cases.CASES]
        self.assertEqual(len(names), len(set(names)), "duplicate case names")
        for case in cases.CASES:
            self.assertTrue(case.get("name"))
            self.assertTrue(case.get("prompt"))
            self.assertTrue(callable(case.get("check")))


if __name__ == "__main__":
    unittest.main()
