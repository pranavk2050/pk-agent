"""Step 10 · MCP: use tools from Model Context Protocol servers.

An MCP server is a separate program (a database bridge, a GitHub client, your own
script...) that exposes tools over JSON-RPC on its stdin/stdout. pk-agent spawns
the servers listed in settings.json, does the handshake, asks each for its tools,
and registers them as its own - named mcp__<server>__<tool> - so the model can
call them exactly like a built-in tool.

settings.json:
    {
      "mcp": {
        "servers": {
          "files": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "."]}
        }
      }
    }

This is a teaching-sized client: one request at a time, newline-delimited JSON
over stdio (the transport MCP uses for local servers). It doesn't do the HTTP/SSE
transport or server-initiated requests.

The file is mcp_client.py, not mcp.py, on purpose: Python MCP servers import the
official `mcp` SDK, and a local mcp.py on the path would shadow it and break them.

Part of pk-agent · by Pranav Kulkarni.
"""

import json
import os
import shutil
import subprocess

import config
import tools

CLIENTS = []  # keep spawned servers alive for the session


def configured_servers():
    try:
        with open(os.path.join(config.HERE, "settings.json"), encoding="utf-8") as f:
            return json.load(f).get("mcp", {}).get("servers", {})
    except (OSError, json.JSONDecodeError):
        return {}


class Client:
    """One connection to one MCP server, speaking JSON-RPC over its stdio."""

    def __init__(self, name, command, args=None, env=None):
        self.name = name
        # Resolve via PATH so a config can say "npx" and still work on Windows,
        # where the real file is npx.cmd (shutil.which honours PATHEXT).
        resolved = shutil.which(command) or command
        self.proc = subprocess.Popen(
            [resolved, *(args or [])],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, bufsize=1, env={**os.environ, **(env or {})})
        self._id = 0

    def _send(self, method, params=None, notify=False):
        self._id += 1
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notify:
            message["id"] = self._id
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        return None if notify else self._read_reply(self._id)

    def _read_reply(self, want_id):
        """Read lines until the reply with our id shows up (skipping notifications)."""
        while True:
            line = self.proc.stdout.readline()
            if line == "":
                raise RuntimeError("the MCP server closed the connection")
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") == want_id:
                if "error" in message:
                    raise RuntimeError(message["error"].get("message", "MCP error"))
                return message.get("result", {})

    def initialize(self):
        self._send("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                  "clientInfo": {"name": "pk-agent", "version": "1"}})
        self._send("notifications/initialized", notify=True)

    def list_tools(self):
        return self._send("tools/list").get("tools", [])

    def call(self, tool, arguments):
        result = self._send("tools/call", {"name": tool, "arguments": arguments})
        text = "\n".join(part.get("text", "") for part in result.get("content", [])
                         if part.get("type") == "text").strip()
        if result.get("isError"):
            return f"ERROR: {text}"
        return text or "(no output)"

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            pass
        for stream in (self.proc.stdin, self.proc.stdout):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass


def _make_caller(client, tool_name):
    def caller(**arguments):
        return client.call(tool_name, arguments)
    return caller


def load():
    """Connect to every configured server, register its tools, and return a report
    line per server. Called once at startup; safe to call with no servers (no-op)."""
    report = []
    for name, spec in configured_servers().items():
        command = spec.get("command")
        if not command:
            continue
        try:
            client = Client(name, command, spec.get("args"), spec.get("env"))
            client.initialize()
            server_tools = client.list_tools()
        except Exception as error:
            report.append(f"{name}: not connected ({error})")
            continue
        CLIENTS.append(client)
        for tool in server_tools:
            full_name = f"mcp__{name}__{tool['name']}"
            tools.TOOLS[full_name] = (_make_caller(client, tool["name"]),
                                      tool.get("description", ""), {})
            tools.RAW_SCHEMAS[full_name] = tool.get("inputSchema") or {
                "type": "object", "properties": {}}
        report.append(f"{name}: {len(server_tools)} tool(s)")
    return report


def summary():
    if not CLIENTS:
        return "(no MCP servers connected; add them under \"mcp\" in settings.json)"
    lines = []
    for client in CLIENTS:
        names = [n for n in tools.TOOLS if n.startswith(f"mcp__{client.name}__")]
        lines.append(f"- {client.name}: {', '.join(n.split('__', 2)[2] for n in names) or '(none)'}")
    return "\n".join(lines)
