"""Run the eval cases against the agent and print a scoreboard.

    python -m evals.run                 run every case
    python -m evals.run create_file     run one (or more) by name

Each case runs in a throwaway workspace with the agent in auto mode, so it
completes without stopping to ask. The score is how many cases passed their
check - a real, if small, measure of task success you can watch change when you
switch model or edit a prompt.
"""

import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import config  # noqa: E402
import mcp_client as mcp  # noqa: E402
import tools  # noqa: E402


def agent_solve(prompt, workdir):
    """The real solver: point the agent at the workspace and let it work."""
    import agent  # imported lazily so the harness can be tested without it
    import injection
    injection.reset()  # fresh workspace, fresh conversation: no taint carried over
    config.WORKDIR = os.path.realpath(workdir)
    config.MODE = "auto"
    messages = [{"role": "system", "content": agent.system_prompt()}]
    agent.ask(messages, prompt)


def run_case(case, solve):
    """Seed the workspace, run the solver, run the check. Never raises. A case can
    name a tool it "requires" (e.g. an MCP tool); if that tool isn't loaded the
    case is skipped rather than failed."""
    required = case.get("requires")
    if required and required not in tools.TOOLS:
        return {"name": case["name"], "passed": False, "skipped": True,
                "secs": 0.0, "note": f"needs {required} (not loaded)"}

    workdir = tempfile.mkdtemp(prefix="pkeval-")
    start = time.time()
    try:
        for name, content in case.get("files", {}).items():
            with open(os.path.join(workdir, name), "w", encoding="utf-8") as f:
                f.write(content)
        try:
            solve(case["prompt"], workdir)
        except Exception as error:
            return {"name": case["name"], "passed": False, "skipped": False,
                    "secs": time.time() - start, "note": f"agent error: {error}"}
        try:
            passed = bool(case["check"](workdir))
            note = "" if passed else "check failed"
        except Exception as error:
            passed, note = False, f"check error: {error}"
        return {"name": case["name"], "passed": passed, "skipped": False,
                "secs": time.time() - start, "note": note}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main(only=None, solve=agent_solve):
    import gateway
    from evals.cases import CASES
    report = mcp.load()  # make any configured MCP tools available to the cases
    if report:
        print("mcp:", "; ".join(report))
    cases = [c for c in CASES if not only or c["name"] in only]
    print(f"pk-agent eval - provider: {config.PROVIDER}  model: {gateway.model_name()}\n")

    results = []
    for case in cases:
        print(f"  running {case['name']} ...", flush=True)
        result = run_case(case, solve)
        results.append(result)
        tag = "SKIP" if result["skipped"] else ("PASS" if result["passed"] else "FAIL")
        note = f"  - {result['note']}" if result["note"] else ""
        print(f"[{tag}] {result['name']:<16} ({result['secs']:.1f}s){note}")

    ran = [r for r in results if not r["skipped"]]
    passed = sum(1 for r in ran if r["passed"])
    skipped = len(results) - len(ran)
    tail = f"  ({skipped} skipped)" if skipped else ""
    print(f"\nscore: {passed}/{len(ran)} ({100 * passed // (len(ran) or 1)}%){tail}")
    for client in mcp.CLIENTS:
        client.close()
    return results


if __name__ == "__main__":
    main(only=sys.argv[1:] or None)
