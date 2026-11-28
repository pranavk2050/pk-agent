"""ui_input falls back to plain input() when there's no real terminal (piped input,
tests, evals). The prompt_toolkit box itself needs a live TTY and isn't unit-tested."""

import builtins
import io
import sys
import unittest

import ui_input


class UiInputTest(unittest.TestCase):
    def test_falls_back_to_input_without_a_tty(self):
        saved_stdin, saved_input = sys.stdin, builtins.input
        sys.stdin = io.StringIO()  # a StringIO is not a TTY
        builtins.input = lambda prompt="": "typed line"
        try:
            self.assertEqual(ui_input.read("> "), "typed line")
        finally:
            sys.stdin, builtins.input = saved_stdin, saved_input


if __name__ == "__main__":
    unittest.main()
