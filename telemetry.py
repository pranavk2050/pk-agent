"""Step 12 · Telemetry: a structured log of what ran and how long it took.

Every model call and tool call is appended as one JSON line to telemetry.jsonl
(next to the code, outside the sandbox). It's the standard-library-sized version
of the tracing a production agent emits with OpenTelemetry — enough to answer
"what ran, how long, did it fail?" with no dependency. `/telemetry` summarises it.

Part of pk-agent · by Pranav Kulkarni.
"""

import json
import os
import time

import config

LOG = os.path.join(config.HERE, "telemetry.jsonl")


def timer():
    """Return a function that gives elapsed milliseconds since this call."""
    start = time.time()
    return lambda: round((time.time() - start) * 1000)


def log(event, **fields):
    """Append one event. Telemetry must never break a run, so errors are swallowed."""
    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields}
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        pass


def summary(recent=12):
    """A short report of the logged events, for the /telemetry command."""
    if not os.path.exists(LOG):
        return "(no telemetry yet)"
    try:
        with open(LOG, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
    except (OSError, json.JSONDecodeError):
        return "(telemetry unreadable)"

    models = [r for r in records if r["event"] == "model"]
    tools = [r for r in records if r["event"] == "tool"]
    blocked = sum(1 for r in tools if r.get("blocked"))
    model_ms = sum(r.get("ms", 0) for r in models)
    lines = [f"{len(models)} model calls ({model_ms} ms total), "
             f"{len(tools)} tool calls ({blocked} blocked)", "recent:"]
    for r in records[-recent:]:
        if r["event"] == "model":
            lines.append(f"  model  {r.get('model', '?')}  {r.get('ms', '?')}ms")
        else:
            tag = " BLOCKED" if r.get("blocked") else ""
            ms = f"  {r['ms']}ms" if r.get("ms") is not None else ""
            lines.append(f"  tool   {r.get('name', '?')}{ms}{tag}")
    return "\n".join(lines)
