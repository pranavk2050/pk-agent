"""Step 9 · Sessions: save the conversation so you can pick it up later.

pk-agent's short-term memory is the `messages` list in agent.py, and normally it
dies when you exit. Here we write it to a JSON file after every task, so you can
carry on where you left off:

    pk-agent --continue        resume the most recent conversation
    pk-agent --resume <id>     resume a specific one
    /sessions                  list saved conversations (inside the chat)
    /resume <id>               switch to one without restarting

Files live in sessions/ next to the code, not in the sandbox, so the agent can't
rewrite its own history. (Claude Code does the same: resumable sessions + --continue.)

Part of pk-agent · by Pranav Kulkarni.
"""

import json
import os
import time

import config

SESSIONS_DIR = os.path.join(config.HERE, "sessions")


def new_id():
    """A fresh id for this run, readable and sortable: 20261128-173005."""
    return time.strftime("%Y%m%d-%H%M%S")


def path(session_id):
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    return os.path.join(SESSIONS_DIR, f"{session_id}.json")


def save(session_id, messages):
    """Write the conversation to disk. A session that is nothing but the system
    prompt isn't worth a file, so we skip it."""
    if len(messages) <= 1:
        return
    data = {"id": session_id, "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "provider": config.PROVIDER, "model": config.MODEL or "(default)",
            "messages": messages}
    with open(path(session_id), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load(session_id):
    """Return a session's messages, or None if there's no such file."""
    if not session_id:
        return None
    file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
    if not os.path.exists(file):
        return None
    try:
        with open(file, encoding="utf-8") as f:
            return json.load(f)["messages"]
    except (OSError, json.JSONDecodeError, KeyError):
        return None


def all_sessions():
    """Every saved session as a small header dict, newest first."""
    found = []
    if not os.path.isdir(SESSIONS_DIR):
        return found
    for name in os.listdir(SESSIONS_DIR):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(SESSIONS_DIR, name), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        turns = sum(1 for m in data.get("messages", []) if m.get("role") == "user")
        found.append({"id": data.get("id", name[:-5]), "updated": data.get("updated", "?"),
                      "model": data.get("model", "?"), "turns": turns})
    return sorted(found, key=lambda s: s["updated"], reverse=True)


def latest_id():
    sessions = all_sessions()
    return sessions[0]["id"] if sessions else None


def summary():
    """The text behind the /sessions command."""
    sessions = all_sessions()
    if not sessions:
        return "(no saved sessions yet)"
    return "\n".join(f"- {s['id']}   {s['updated']}   {s['turns']} turns   {s['model']}"
                     for s in sessions)
