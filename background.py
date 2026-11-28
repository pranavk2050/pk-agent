"""Step 16 · Background commands: start a long-running command and check on it later.

run_command blocks and times out at 60s, which is wrong for a dev server, a long
build, or a watch process. These start the command detached, stream its output to a
log file, and let the agent poll it — the same idea as Claude Code running a command
in the background.

Background commands run locally (not in the Docker sandbox) and have no timeout, so
they still go through the deny-list and permission checks in guardrails.py.

Part of pk-agent · by Pranav Kulkarni.
"""

import os
import subprocess
import tempfile

import config
import tools

JOBS = {}  # id -> {proc, log, command}
_counter = 0


def start(command):
    global _counter
    _counter += 1
    job_id = f"bg{_counter}"
    log = os.path.join(tempfile.gettempdir(), f"pkagent_{job_id}.log")
    handle = open(log, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(command, shell=True, cwd=config.WORKDIR,
                            stdout=handle, stderr=subprocess.STDOUT, text=True,
                            env=tools.environment_without_secrets())
    JOBS[job_id] = {"proc": proc, "log": log, "command": command, "handle": handle}
    return f'started {job_id}: {command}\ncheck it with check_job("{job_id}")'


def check(job_id):
    job = JOBS.get(job_id)
    if not job:
        return f"ERROR: no background job {job_id}"
    code = job["proc"].poll()
    state = "still running" if code is None else f"exited with code {code}"
    try:
        with open(job["log"], encoding="utf-8", errors="replace") as f:
            output = f.read()[-tools.MAX_OUTPUT:]
    except OSError:
        output = ""
    return f"{job_id} ({job['command']}): {state}\n{output}".rstrip()


def stop(job_id):
    job = JOBS.get(job_id)
    if not job:
        return f"ERROR: no background job {job_id}"
    job["proc"].terminate()
    return f"stopped {job_id}"


def summary():
    if not JOBS:
        return "(no background jobs)"
    lines = []
    for job_id, job in JOBS.items():
        code = job["proc"].poll()
        state = "running" if code is None else f"exited {code}"
        lines.append(f"  {job_id}  {state}  {job['command']}")
    return "\n".join(lines)


def shutdown():
    """Terminate any still-running jobs; called when pk-agent exits."""
    for job in JOBS.values():
        try:
            job["proc"].terminate()
            job["handle"].close()
        except Exception:
            pass
