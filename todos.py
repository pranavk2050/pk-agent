"""Step 17 · Todos: a small task list so the agent can track multi-step work.

Like Claude Code's todo list — the model adds items as it plans and ticks them off
as it finishes, and you can see the state with /todos. Lives for the session.

Part of pk-agent · by Pranav Kulkarni.
"""

TODOS = []  # [{"text": str, "done": bool}]


def _counts():
    done = sum(1 for t in TODOS if t["done"])
    return f"{done}/{len(TODOS)} done"


def add(task):
    TODOS.append({"text": task, "done": False})
    return f"added todo: {task}  ({_counts()})"


def complete(task):
    for t in TODOS:
        if not t["done"] and task.lower() in t["text"].lower():
            t["done"] = True
            return f"completed: {t['text']}  ({_counts()})"
    return f"no open todo matching '{task}'"


def show():
    if not TODOS:
        return "(no todos)"
    return "\n".join(f"  [{'x' if t['done'] else ' '}] {t['text']}" for t in TODOS)


def clear():
    TODOS.clear()
    return "todos cleared"
