"""Step 2 · Tools: the agent's hands, kept inside a sandbox.

A tool is just a Python function. The model never runs anything itself: it asks
for a tool by name, with arguments, and we run it. The sandbox has two rules:
  1. Every path is resolved inside WORKDIR, so "../" can never escape it.
  2. Shell commands run inside WORKDIR, with a timeout and without our API keys.

Part of pk-agent · by Pranav Kulkarni.
"""

import fnmatch
import os
import re
import shutil
import subprocess

import config

MAX_OUTPUT = 10_000  # characters; a huge output would flood the model's context
DOCKER_IMAGE = os.environ.get("SANDBOX_IMAGE", "python:3.12-slim")  # used when SANDBOX=docker

# Paths outside WORKDIR that the user has said yes to (see guardrails.py).
APPROVED = set()

#sandbox
def resolve(path):
    """Turn a path (relative to WORKDIR, or absolute) into a clean absolute one."""
    return os.path.realpath(os.path.join(config.WORKDIR, path))


def is_under(full, folder):
    try:
        return os.path.commonpath([full, folder]) == folder
    except ValueError:  # e.g. a different drive on Windows
        return False


def is_allowed(path):
    """Inside the sandbox, or inside something the user approved."""
    full = resolve(path)
    return any(is_under(full, folder) for folder in [config.WORKDIR, *APPROVED])


def inside_sandbox(path):
    """The last line of defence: refuse any path that isn't allowed."""
    if not is_allowed(path):
        raise PermissionError(f"'{path}' is outside the sandbox")
    return resolve(path)

DOC_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".pptx", ".doc", ".xls", ".ppt"}


#file tools
def read_file(path):
    if os.path.splitext(path)[1].lower() in DOC_EXTENSIONS:
        return f"This is a document ({path}); use the read_document tool to read its text."
    with open(inside_sandbox(path), encoding="utf-8", errors="replace") as f:
        return f.read()[:MAX_OUTPUT]

def write_file(path, content):
    full = inside_sandbox(path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    return f"wrote {len(content)} characters to {path}"


def edit_file(path, old, new):
    """Replace one exact snippet. It must match once, so the edit is never a guess."""
    full = inside_sandbox(path)
    with open(full, encoding="utf-8") as f:
        text = f.read()
    count = text.count(old)
    if count != 1:
        return f"ERROR: that snippet appears {count} times; it must appear exactly once"
    with open(full, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))
    return f"edited {path}"


def files_under(root):
    """Every file under root (a lone file yields just itself), skipping dot-folders."""
    if os.path.isfile(root):
        return [root]
    found = []
    for folder, subfolders, files in os.walk(root):
        subfolders[:] = [d for d in subfolders if not d.startswith(".")]  # skip .git, .venv
        found.extend(os.path.join(folder, name) for name in files)
    return found


def list_files(path="."):
    root = inside_sandbox(path)
    found = [os.path.relpath(f, config.WORKDIR) for f in files_under(root)]
    return "\n".join(sorted(found)[:200]) or "(empty folder)"


def find_files(pattern, path="."):
    """Find files whose name matches a glob pattern, like *.py or test_*.txt."""
    root = inside_sandbox(path)
    found = [os.path.relpath(f, config.WORKDIR) for f in files_under(root)
             if fnmatch.fnmatch(os.path.basename(f), pattern)]
    return "\n".join(sorted(found)[:200]) or f"(no files match {pattern})"


def search_text(pattern, path="."):
    """Search file contents for a regular expression, like grep. Returns file:line: text."""
    root = inside_sandbox(path)
    try:
        regex = re.compile(pattern)
    except re.error as error:
        return f"ERROR: that search pattern is invalid: {error}"
    hits = []
    for file in files_under(root):
        try:
            with open(file, "rb") as binary:
                if b"\x00" in binary.read(4096):  # a NUL byte means binary, the rule grep uses
                    continue
            with open(file, encoding="utf-8") as f:  # strict: other binary files raise and are skipped
                for number, line in enumerate(f, 1):
                    if regex.search(line):
                        rel = os.path.relpath(file, config.WORKDIR)
                        hits.append(f"{rel}:{number}: {line.strip()[:200]}")
                        if len(hits) >= 200:
                            return "\n".join(hits) + "\n...(showing first 200 matches)"
        except (OSError, UnicodeDecodeError):  # unreadable or not a text file
            continue
    return "\n".join(hits) or f"(no matches for {pattern})"

# running commands
_DOCKER_AVAILABLE = None


def docker_available():
    """Is a working Docker daemon reachable? Checked once, then cached."""
    global _DOCKER_AVAILABLE
    if _DOCKER_AVAILABLE is None:
        if shutil.which("docker") is None:
            _DOCKER_AVAILABLE = False
        else:
            try:
                _DOCKER_AVAILABLE = subprocess.run(
                    ["docker", "info"], capture_output=True, timeout=10).returncode == 0
            except (OSError, subprocess.SubprocessError):
                _DOCKER_AVAILABLE = False
    return _DOCKER_AVAILABLE


def run_command(command):
    """Run a shell command. 'auto' (default) uses Docker when it's available and
    falls back to local; 'docker' forces a throwaway container; 'local' runs it
    directly (fast, but only as isolated as the path jail)."""
    mode = config.SANDBOX
    if mode == "auto":
        mode = "docker" if docker_available() else "local"
    return run_in_docker(command) if mode == "docker" else run_local(command)


def run_local(command):
    result = subprocess.run(
        command, shell=True, cwd=config.WORKDIR, timeout=60,
        capture_output=True, text=True, errors="replace",
        env=environment_without_secrets(),
    )
    output = (result.stdout + result.stderr).strip()
    return f"exit code {result.returncode}\n{output[-MAX_OUTPUT:]}"


def run_in_docker(command):
    """Run the command in a one-shot container: no network, capped memory/CPU, and
    only the workspace mounted. The container has none of our env, so no secrets
    leak in, and nothing it does can touch the host outside the workspace."""
    try:
        result = subprocess.run(
            ["docker", "run", "--rm", "--network", "none",
             "--memory", "512m", "--cpus", "1", "--pids-limit", "256",
             "-v", f"{config.WORKDIR}:/workspace", "-w", "/workspace",
             DOCKER_IMAGE, "sh", "-c", command],
            capture_output=True, text=True, timeout=120, errors="replace",
        )
    except FileNotFoundError:
        return ("ERROR: SANDBOX=docker but docker isn't installed or on PATH. "
                "Install Docker Desktop and start it, or set SANDBOX=local.")
    except subprocess.TimeoutExpired:
        return "ERROR: the sandboxed command timed out (120s)."
    output = (result.stdout + result.stderr).strip()
    return f"exit code {result.returncode}\n{output[-MAX_OUTPUT:]}"


def environment_without_secrets():
    """A copy of our environment minus anything that looks like a credential,
    so `echo $GROQ_API_KEY` inside a command prints nothing."""
    secret_words = ("KEY", "TOKEN", "SECRET", "PASSWORD")
    return {name: value for name, value in os.environ.items()
            if not any(word in name.upper() for word in secret_words)}


# name -> (function, what it does, {argument: what it means})
TOOLS = {
    "read_file":   (read_file, "Read a text file.",
                    {"path": "File path, relative to the project"}),
    "write_file":  (write_file, "Create a file, or overwrite it completely.",
                    {"path": "File path, relative to the project",
                     "content": "The full content of the file"}),
    "edit_file":   (edit_file, "Replace one exact snippet of text in a file.",
                    {"path": "File path, relative to the project",
                     "old": "The exact text to find (must appear once)",
                     "new": "The text to put in its place"}),
    "list_files":  (list_files, "List every file under a folder.",
                    {"path": "Folder path; use . for the project root"}),
    "find_files":  (find_files, "Find files by name with a glob pattern like *.py.",
                    {"pattern": "Glob pattern to match the file name, e.g. *.py",
                     "path": "Folder to search under; use . for the project root"}),
    "search_text": (search_text, "Search file contents for a regex (like grep).",
                    {"pattern": "The regular expression to search for",
                     "path": "File or folder to search; use . for the project root"}),
    "run_command": (run_command, "Run a shell command in the project folder (60s limit).",
                    {"command": "The command to run"}),
}


# A tool can register a full JSON Schema here instead of the plain string args
# above. MCP tools use this, since their arguments can be numbers, lists, etc.
RAW_SCHEMAS = {}


def schemas():
    """Describe every tool in the JSON shape the OpenAI format expects."""
    out = []
    for name, (_, description, arguments) in TOOLS.items():
        parameters = RAW_SCHEMAS.get(name) or {
            "type": "object",
            "properties": {arg: {"type": "string", "description": meaning}
                           for arg, meaning in arguments.items()},
            "required": list(arguments),
        }
        out.append({"type": "function",
                    "function": {"name": name, "description": description, "parameters": parameters}})
    return out
