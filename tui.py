"""Step 20 · Full-screen TUI: the input stays docked at the bottom while replies
stream in above it, like Claude Code.

Opt-in with `pk-agent --tui`; needs a real terminal and prompt_toolkit. The agent
runs in a worker thread so the UI stays responsive, and everything it prints is
redirected into the scrolling output pane and coloured by role (your questions,
the agent's replies, tool lines). Approval prompts (ask mode) are answered in the
same input box.

Like Claude Code: type `/` for a command menu, Shift+Tab cycles the permission
mode, a spinner shows while the agent works, Alt+Enter adds a newline (Enter
submits), Esc stops a running reply. Scroll with the wheel or PageUp/PageDown; End
jumps to the bottom.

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
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
# Colour of the input box border. Any prompt_toolkit colour: a name like
# ansicyan/ansigreen/ansimagenta, or a hex like #ff8800. Set PK_TUI_BORDER to change.
BORDER_COLOR = os.environ.get("PK_TUI_BORDER", "ansicyan")


def run(on_submit, header="", initial="", commands=None, modes=("ask", "auto", "read-only"),
        interrupt=None):
    from prompt_toolkit import Application
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout import HSplit, Layout, Window
    from prompt_toolkit.layout.controls import FormattedTextControl
    from prompt_toolkit.layout.dimension import Dimension
    from prompt_toolkit.styles import Style
    from prompt_toolkit.widgets import Frame, TextArea

    import gateway

    state = {"busy": False, "confirm": None, "loop": None, "spin": 0}

    # --- scrollable, colour-coded output (cursor-less, so it scrolls freely) ---
    lines = []
    partial = [""]
    follow = [True]

    def _style(line):
        if line.startswith("› "):
            return "class:user"
        if line.startswith(("  [", "  BLOCKED", "    |", "  ->", "  <-", "  (")):
            return "class:tool"
        return "class:assistant"

    def get_fragments():
        shown = lines + ([partial[0]] if partial[0] else [])
        return [(_style(line), line + "\n") for line in shown]

    output_window = Window(content=FormattedTextControl(get_fragments, focusable=False),
                           wrap_lines=True, always_hide_cursor=True)

    def max_scroll():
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
            output_window.vertical_scroll = max_scroll()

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
        follow[0] = True
        append(f"› {text}\n")
        state["busy"] = True
        threading.Thread(target=worker, args=(text,), daemon=True).start()

    # --- input box: multiline, with slash-command autocomplete ---
    class SlashCompleter(Completer):
        def get_completions(self, document, complete_event):
            text = document.text_before_cursor
            if not text.startswith("/") or "\n" in text:
                return
            for name in (commands() if commands else []):
                if name.startswith(text):
                    yield Completion(name, start_position=-len(text))

    input_area = TextArea(prompt="› ", multiline=True, completer=SlashCompleter(),
                          complete_while_typing=True, height=Dimension(min=1, max=8))

    def status_text():
        if state["busy"]:
            tail = f"{SPINNER[state['spin']]} working · Esc to stop"
        else:
            tail = "Enter sends · Ctrl+J newline · / commands · PgUp/PgDn scroll"
        return (f" {config.MODE} mode (shift+tab) · {config.PROVIDER}:{gateway.model_name()}"
                f" · {tail} · Ctrl-C quit")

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

    @kb.add("enter", eager=True)  # eager so it wins over multiline's newline-on-enter
    def _(event):
        buff = input_area.buffer
        if buff.complete_state and buff.complete_state.current_completion:
            buff.apply_completion(buff.complete_state.current_completion)  # accept the menu item
            return
        buff.complete_state = None  # dismiss any open menu, then submit
        text = buff.text
        if state["confirm"] is not None:  # answering a y/n approval
            answer, done = state["confirm"]
            answer["value"] = text.strip().lower() in ("y", "yes")
            state["confirm"] = None
            done.set()
            buff.reset()
            return
        if state["busy"] or not text.strip():
            return
        if text.strip() in ("exit", "quit"):
            event.app.exit()
            return
        submit(text)
        buff.reset()

    @kb.add("c-j")  # Ctrl+J inserts a newline (multiline input)
    def _(event):
        event.current_buffer.insert_text("\n")

    @kb.add("escape")
    def _(event):  # stop a running reply, or clear the input line
        if state["busy"] and interrupt:
            interrupt()
            append("  (interrupting...)\n")
        else:
            input_area.buffer.reset()

    @kb.add("s-tab")
    def _(event):  # cycle the permission mode
        index = modes.index(config.MODE) if config.MODE in modes else -1
        config.MODE = modes[(index + 1) % len(modes)]
        event.app.invalidate()

    @kb.add("pageup")
    def _(event):
        follow[0] = False
        output_window.vertical_scroll = max(0, output_window.vertical_scroll - 10)

    @kb.add("pagedown")
    def _(event):
        output_window.vertical_scroll = min(max_scroll(), output_window.vertical_scroll + 10)
        if output_window.vertical_scroll >= max_scroll():
            follow[0] = True

    @kb.add("end")
    def _(event):
        follow[0] = True
        output_window.vertical_scroll = max_scroll()

    style = Style.from_dict({
        "frame.border": f"fg:{BORDER_COLOR}",
        "user": "bold ansigreen",
        "assistant": "ansicyan",
        "tool": "ansibrightblack",
        "completion-menu.completion": "bg:#222222 ansicyan",
        "completion-menu.completion.current": "bg:ansicyan #000000",
    })
    app = Application(layout=Layout(root, focused_element=input_area),
                      key_bindings=kb, full_screen=True, mouse_support=True, style=style)

    def tui_confirm(question):  # route ask-mode approvals through the input box
        print(f"  {question} [y/N] ")
        done = threading.Event()
        answer = {"value": False}
        state["confirm"] = (answer, done)
        if state["loop"]:
            state["loop"].call_soon_threadsafe(app.invalidate)
        done.wait()
        return answer["value"]

    def tick():  # animate the spinner while the agent works
        if not app.is_running:
            return
        if state["busy"]:
            state["spin"] = (state["spin"] + 1) % len(SPINNER)
            app.invalidate()
        state["loop"].call_later(0.1, tick)

    def pre_run():
        state["loop"] = asyncio.get_event_loop()
        state["loop"].call_later(0.1, tick)
        if initial:
            state["loop"].call_soon(lambda: submit(initial))

    saved_confirm = guardrails.confirm
    guardrails.confirm = tui_confirm
    try:
        app.run(pre_run=pre_run)
    finally:
        guardrails.confirm = saved_confirm
        sys.stdout = sys.__stdout__
