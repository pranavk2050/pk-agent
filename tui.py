"""Step 20 · Full-screen TUI: the input stays docked at the bottom while replies
stream in above it, like Claude Code.

Opt-in with `pk-agent --tui`; needs a real terminal and prompt_toolkit. The agent
runs in a worker thread so the UI stays responsive, and everything it prints is
redirected into the scrolling output pane and coloured by role (your questions,
the agent's replies, tool lines). Approval prompts (ask mode) are answered in the
same input box. Scroll with the mouse wheel or PageUp/PageDown; End jumps to the
bottom.

Part of pk-agent · by Pranav Kulkarni.
"""

import asyncio
import os
import re
import sys
import threading

import config
import guardrails

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Colour of the input box border. Any prompt_toolkit colour: a name like
# ansicyan/ansigreen/ansimagenta, or a hex like #ff8800. Set PK_TUI_BORDER to change.
BORDER_COLOR = os.environ.get("PK_TUI_BORDER", "ansicyan")


def run(on_submit, header="", initial=""):
    from prompt_toolkit import Application
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout import HSplit, Layout, Window
    from prompt_toolkit.layout.controls import FormattedTextControl
    from prompt_toolkit.styles import Style
    from prompt_toolkit.widgets import Frame, TextArea

    state = {"busy": False, "confirm": None, "loop": None}

    # Scrollable, coloured output. A cursor-less FormattedTextControl window (not a
    # TextArea, which snaps back to its cursor) so you can actually scroll up.
    lines = []           # completed lines
    partial = [""]       # the current, still-incomplete line (live streaming)
    follow = [True]      # stick to the bottom until the user scrolls up

    def _style(line):
        if line.startswith("› "):
            return "class:user"
        if line.startswith(("  [", "  BLOCKED", "    |", "  ->", "  <-")):
            return "class:tool"
        return "class:assistant"

    def get_fragments():
        shown = lines + ([partial[0]] if partial[0] else [])
        return [(_style(line), line + "\n") for line in shown]

    output_window = Window(content=FormattedTextControl(get_fragments, focusable=False),
                           wrap_lines=True, always_hide_cursor=True)

    def max_scroll():
        """The real bottom scroll offset, from the last render (0 before first render)."""
        info = output_window.render_info
        if not info:
            return 0
        height = getattr(info, "content_height", None) or info.ui_content.line_count
        return max(0, height - info.window_height)

    def append(text):
        pieces = (partial[0] + _ANSI.sub("", text)).split("\n")
        partial[0] = pieces.pop()
        lines.extend(pieces)
        if follow[0]:
            output_window.vertical_scroll = max_scroll()  # a real value, so scroll-up works

    append(header)

    class Writer:
        def write(self, text):
            if text and state["loop"]:
                state["loop"].call_soon_threadsafe(lambda: (append(text), app.invalidate()))
        def flush(self):
            pass

    writer = Writer()

    def worker(text):
        sys.stdout = writer  # capture the agent's prints into the pane
        try:
            on_submit(text)
        except Exception as error:
            writer.write(f"\n(error: {error})\n")
        finally:
            sys.stdout = sys.__stdout__
            state["busy"] = False
            if state["loop"]:
                state["loop"].call_soon_threadsafe(app.invalidate)

    def submit(text):
        follow[0] = True  # track the reply as it streams in
        append(f"› {text}\n")
        state["busy"] = True
        threading.Thread(target=worker, args=(text,), daemon=True).start()

    def accept(buff):
        text = buff.text
        if state["confirm"] is not None:  # we're waiting for a y/n answer
            answer, event = state["confirm"]
            answer["value"] = text.strip().lower() in ("y", "yes")
            state["confirm"] = None
            event.set()
            return False
        if state["busy"] or not text.strip():
            return False  # ignore input while the agent is working
        if text.strip() in ("exit", "quit"):
            app.exit()
            return False
        submit(text)
        return False  # clear the input line

    input_area = TextArea(height=1, prompt="› ", multiline=False, accept_handler=accept)

    def status_text():
        flag = " · (working...)" if state["busy"] else ""
        return f" {config.MODE} mode · {config.PROVIDER}{flag} · Ctrl-C to quit"

    # The input is a bordered box docked at the bottom: you type between its two
    # lines, and the output pane above stays fixed (no scrolling while you type).
    root = HSplit([
        output_window,
        Frame(input_area),
        Window(height=1, content=FormattedTextControl(status_text), style="reverse"),
    ])

    kb = KeyBindings()

    @kb.add("c-c")
    @kb.add("c-d")
    def _(event):
        event.app.exit()

    @kb.add("pageup")
    def _(event):  # scroll up; stop auto-following the bottom
        follow[0] = False
        output_window.vertical_scroll = max(0, output_window.vertical_scroll - 10)

    @kb.add("pagedown")
    def _(event):
        output_window.vertical_scroll = min(max_scroll(), output_window.vertical_scroll + 10)
        if output_window.vertical_scroll >= max_scroll():
            follow[0] = True  # back at the bottom: resume following new output

    @kb.add("end")
    def _(event):  # jump to the live bottom and resume following
        follow[0] = True
        output_window.vertical_scroll = max_scroll()

    style = Style.from_dict({
        "frame.border": f"fg:{BORDER_COLOR}",
        "user": "bold ansigreen",       # your questions
        "assistant": "ansicyan",        # the agent's replies
        "tool": "ansibrightblack",      # tool-call / status lines, dimmed
    })
    app = Application(layout=Layout(root, focused_element=input_area),
                      key_bindings=kb, full_screen=True, mouse_support=True, style=style)

    # Route approval prompts (ask mode) through the input box.
    def tui_confirm(question):
        print(f"  {question} [y/N] ")  # goes to the pane via the redirected stdout
        event = threading.Event()
        answer = {"value": False}
        state["confirm"] = (answer, event)
        if state["loop"]:
            state["loop"].call_soon_threadsafe(app.invalidate)
        event.wait()
        return answer["value"]

    def pre_run():
        state["loop"] = asyncio.get_event_loop()
        if initial:  # seed the session with an initial prompt from the command line
            state["loop"].call_soon(lambda: submit(initial))

    saved_confirm = guardrails.confirm
    guardrails.confirm = tui_confirm
    try:
        app.run(pre_run=pre_run)
    finally:
        guardrails.confirm = saved_confirm
        sys.stdout = sys.__stdout__
