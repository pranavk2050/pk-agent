"""Step 19 · A pinned input box at the bottom of the terminal.

Plain input() is fine, but Claude Code keeps the prompt pinned at the bottom in a
framed box. prompt_toolkit does the hard parts (line editing, history, keeping the
prompt at the bottom while output scrolls above it via patch_stdout). We use it
when it's installed and we're on a real terminal; otherwise we fall back to input()
so pk-agent still runs with zero dependencies and under piped input (tests, evals).

Part of pk-agent · by Pranav Kulkarni.
"""

import shutil
import sys

_SESSION = None


def _session():
    global _SESSION
    if _SESSION is None:
        from prompt_toolkit import PromptSession
        from prompt_toolkit.history import InMemoryHistory
        _SESSION = PromptSession(history=InMemoryHistory())
    return _SESSION


def read(fallback_prompt="\n> "):
    """Read one line. A pinned two-line framed box on a real terminal with
    prompt_toolkit; plain input() otherwise (no TTY, or library missing)."""
    if not sys.stdin.isatty():
        return input(fallback_prompt)
    try:
        from prompt_toolkit.patch_stdout import patch_stdout
        from prompt_toolkit.formatted_text import ANSI
    except ImportError:
        return input(fallback_prompt)

    width = max(24, shutil.get_terminal_size((80, 24)).columns)
    top = "╭─ pk-agent " + "─" * max(1, width - 13) + "╮"
    # two lines: the cyan top border, then "│ ›" on the editable line
    message = ANSI(f"\n\x1b[36m{top}\x1b[0m\n\x1b[36m│\x1b[0m \x1b[1;36m›\x1b[0m ")
    with patch_stdout():
        return _session().prompt(message)
