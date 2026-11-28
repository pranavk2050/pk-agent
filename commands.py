"""Step 18 · Custom slash commands: your own prompt templates in commands/*.md.

Drop a Markdown file in commands/ and it becomes a slash command: commands/foo.md
can be run as `/foo some args`. The file is a prompt template; `$ARGUMENTS` (if
present) is replaced with whatever you typed after the command, otherwise your text
is appended. This is the same idea as Claude Code's .claude/commands.

Simpler than a skill (no front matter, no use_skill round-trip) — good for the
one-line prompts you run all the time.

Part of pk-agent · by Pranav Kulkarni.
"""

import os

import config

COMMANDS_DIR = os.path.join(config.HERE, "commands")


def find():
    """name -> path for every commands/<name>.md. Scanned each time, so a new
    command works without a restart."""
    found = {}
    if os.path.isdir(COMMANDS_DIR):
        for name in sorted(os.listdir(COMMANDS_DIR)):
            if name.endswith(".md"):
                found[name[:-3]] = os.path.join(COMMANDS_DIR, name)
    return found


def run(name, args):
    """Fill a command's template with the given args and return the prompt to send."""
    with open(find()[name], encoding="utf-8") as f:
        template = f.read().strip()
    if "$ARGUMENTS" in template:
        return template.replace("$ARGUMENTS", args)
    return f"{template}\n\n{args}" if args else template


def summary():
    names = find()
    return "\n".join(f"- /{name}" for name in names) or "(none; add commands/NAME.md)"
