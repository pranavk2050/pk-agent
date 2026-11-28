"""A tiny in-repo MCP server for tests: speaks JSON-RPC over stdio and exposes
one tool, `add`. Spawned as a subprocess by test_mcp.py - not a test itself."""

import json
import sys


def send(message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        message = json.loads(line)
        mid, method = message.get("id"), message.get("method")
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": "2024-11-05", "capabilities": {},
                "serverInfo": {"name": "mock", "version": "1"}}})
        elif method == "notifications/initialized":
            pass  # a notification: no reply
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": [{
                "name": "add", "description": "Add two numbers",
                "inputSchema": {"type": "object",
                                "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
                                "required": ["a", "b"]}}]}})
        elif method == "tools/call":
            params = message["params"]
            if params["name"] == "add":
                total = params["arguments"]["a"] + params["arguments"]["b"]
                send({"jsonrpc": "2.0", "id": mid,
                      "result": {"content": [{"type": "text", "text": str(total)}]}})
            else:
                send({"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": "unknown tool"}], "isError": True}})


if __name__ == "__main__":
    main()
