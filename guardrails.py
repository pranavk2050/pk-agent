"""Step 3 · Guardrails: should this tool call be allowed to run?

Checked in order, first match wins:
  1. A deny-list of commands that are never OK, whatever the mode or the rules.
  2. Your own deny rules from settings.json (e.g. "run_command:git push *").
  3. read-only mode: only reading tools may run.
  4. Files outside the project folder: always ask you first, even in auto mode.
  5. Allowed without asking: safe tools, auto mode, or an allow rule that matches.
  6. Otherwise ask you. Answer "always" and we write an allow rule to settings.json,
     so you're never asked about that tool/command again.

A rule is "tool" (any use of it) or "tool:pattern" (a glob matched against the
command, for run_command, or the file path, for the file tools). This is the
same idea as Claude Code's allow/deny permission rules.

Part of pk-agent · by Pranav Kulkarni.
"""

import fnmatch
import json
import os
import re

import config
import injection
import tools

SAFE_TOOLS = {"read_file", "list_files", "find_files", "search_text", "read_document",
              "check_job", "add_todo", "complete_todo", "remember", "use_skill"}

COMMAND_TOOLS = {"run_command", "run_background"}  # both run a shell command

NEVER_ALLOWED = [
    r"\brm\s+-\w*r\w*f?\s+(/|~|\*)",  # rm -rf /   rm -rf ~   rm -rf *
    r"\bsudo\b",
    r"\bmkfs\b|\bdd\s+if=",            # wiping disks
    r"\b(shutdown|reboot)\b",
    r"(curl|wget)[^|]*\|\s*(ba)?sh",   # piping the internet into a shell
    r"git\s+push\s+.*--force",
    r"\bformat\s+[a-z]:",              # Windows: format a drive
    r"\b(del|rd|rmdir)\s+/[sq]",       # Windows: recursive delete
]

RULES_FILE = os.path.join(config.HERE, "settings.json")


def load_rules():
    """Read allow/deny rules from settings.json; a missing or broken file is empty."""
    try:
        with open(RULES_FILE, encoding="utf-8") as f:
            permissions = json.load(f).get("permissions", {})
    except (OSError, json.JSONDecodeError):
        permissions = {}
    return {"allow": permissions.get("allow", []), "deny": permissions.get("deny", [])}


RULES = load_rules()


def save_rules():
    """Write RULES back, keeping anything else that's already in settings.json."""
    data = {}
    try:
        with open(RULES_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        pass
    data["permissions"] = RULES
    with open(RULES_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def subject(name, args):
    """What a pattern is matched against: the command, or the file path."""
    if name == "run_command":
        return args.get("command", "")
    return args.get("path", "")


def rule_matches(rule, name, args):
    tool, _, pattern = rule.partition(":")
    if tool != name:
        return False
    return True if not pattern else fnmatch.fnmatch(subject(name, args), pattern)


def any_rule(kind, name, args):
    return any(rule_matches(rule, name, args) for rule in RULES[kind])


def add_rule(kind, rule):
    """Add an allow/deny rule and save it. Used by /allow, /deny and "always"."""
    rule = rule.strip()
    if kind not in ("allow", "deny") or not rule:
        return f"usage: /{kind} tool[:pattern]  e.g. /{kind} run_command:npm *"
    if rule not in RULES[kind]:
        RULES[kind].append(rule)
        save_rules()
    return f"{kind}: {rule}"


def show_rules():
    allow = RULES["allow"] or ["(none)"]
    deny = RULES["deny"] or ["(none)"]
    return ("allow:\n" + "\n".join(f"  - {r}" for r in allow)
            + "\ndeny:\n" + "\n".join(f"  - {r}" for r in deny))


def check(name, args):
    """Return None to allow the call, or a sentence explaining why it's blocked."""
    if name in COMMAND_TOOLS:
        for pattern in NEVER_ALLOWED:
            if re.search(pattern, args.get("command", ""), re.IGNORECASE):
                return "this command is on the deny-list"

    if any_rule("deny", name, args):
        return "a deny rule in settings.json blocks this"

    if config.MODE == "read-only" and name not in SAFE_TOOLS:
        return "the agent is in read-only mode"

    if "path" in args and not tools.is_allowed(args["path"]):
        full = tools.resolve(args["path"])
        print(f"  {full} is outside the project folder ({config.WORKDIR}).")
        if not confirm("Would you still like the agent to access it?"):
            return "that path is outside the project folder and the user said no"
        tools.APPROVED.add(full)  # yes once = yes for the rest of this session

    # Injection tripwire: once untrusted web/MCP content is in the conversation,
    # don't let the model run a shell command unattended in auto mode.
    if (name in COMMAND_TOOLS and config.MODE == "auto"
            and injection.tainted() and not any_rule("allow", name, args)):
        if not confirm("Untrusted web/MCP content is in the conversation. Allow this shell command?"):
            return "a shell command after untrusted content needs your confirmation"

    if name in SAFE_TOOLS or config.MODE == "auto" or any_rule("allow", name, args):
        return None
    return ask_permission(name, args)


def ask_permission(name, args):
    """Ask about one call. 'always' remembers it as an allow rule so we stop asking."""
    what = subject(name, args)
    label = f"{name}: {what}" if what else name
    answer = input(f"  Allow {label}? [y]es / [a]lways / [N]o ").strip().lower()
    if answer in ("a", "always"):
        print(f"  remembered: {add_rule('allow', f'{name}:{what}' if what else name)}")
        return None
    if answer in ("y", "yes"):
        return None
    return "the user said no"


def confirm(question):
    return input(f"  {question} [y/N] ").strip().lower() in ("y", "yes")
