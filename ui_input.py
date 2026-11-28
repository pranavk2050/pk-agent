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
    """Read one line. On a real terminal with prompt_toolkit: a rule, a `>` prompt,
    and a pinned status line at the very bottom (like Claude Code's input area).
    Falls back to plain input() with no TTY or without the library."""
    if not sys.stdin.isatty():
        return input(fallback_prompt)
    try:
        from prompt_toolkit.patch_stdout import patch_stdout
        from prompt_toolkit.formatted_text import ANSI
        from prompt_toolkit.styles import Style
    except ImportError:
        return input(fallback_prompt)

    import config  # read live so /mode and /provider updates show in the status line

    width = max(24, shutil.get_terminal_size((80, 24)).columns)
    rule = "─" * width
    message = ANSI(f"\n\x1b[2m{rule}\x1b[0m\n\x1b[1;36m›\x1b[0m ")

    def toolbar():
        return ANSI(f" \x1b[33m{config.MODE} mode\x1b[0m · {config.PROVIDER} · "
                    "/help for commands · 'exit' to quit")

    style = Style.from_dict({"bottom-toolbar": "noreverse bg:default fg:default"})
    with patch_stdout():
        return _session().prompt(message, bottom_toolbar=toolbar, style=style)
