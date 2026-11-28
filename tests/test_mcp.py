"""MCP client: handshake, tool listing, calling, and registration into pk-agent.
Runs against the in-repo mock server (a subprocess) - no external MCP server."""

import os
import sys
import unittest

import mcp_client as mcp
import tools

MOCK_SERVER = os.path.join(os.path.dirname(__file__), "mcp_mock_server.py")


class McpClientTest(unittest.TestCase):
    def test_handshake_list_and_call(self):
        client = mcp.Client("mock", sys.executable, [MOCK_SERVER])
        try:
            client.initialize()
            names = [t["name"] for t in client.list_tools()]
            self.assertIn("add", names)
            self.assertEqual(client.call("add", {"a": 2, "b": 3}).strip(), "5")
        finally:
            client.close()

    def test_call_error_is_reported(self):
        client = mcp.Client("mock", sys.executable, [MOCK_SERVER])
        try:
            client.initialize()
            self.assertIn("ERROR", client.call("nope", {}))
        finally:
            client.close()


class McpLoadTest(unittest.TestCase):
    def setUp(self):
        self.saved_servers = mcp.configured_servers
        self.saved_tools = dict(tools.TOOLS)
        self.saved_schemas = dict(tools.RAW_SCHEMAS)
        self.saved_clients = list(mcp.CLIENTS)
        mcp.configured_servers = lambda: {
            "mock": {"command": sys.executable, "args": [MOCK_SERVER]}}

    def tearDown(self):
        for client in mcp.CLIENTS:
            client.close()
        mcp.CLIENTS[:] = self.saved_clients
        mcp.configured_servers = self.saved_servers
        tools.TOOLS.clear(); tools.TOOLS.update(self.saved_tools)
        tools.RAW_SCHEMAS.clear(); tools.RAW_SCHEMAS.update(self.saved_schemas)

    def test_load_registers_mcp_tool_and_schema(self):
        report = mcp.load()
        self.assertTrue(any("mock" in line for line in report))
        self.assertIn("mcp__mock__add", tools.TOOLS)
        # the real JSON Schema (typed args) is carried through, not flattened to strings
        self.assertEqual(tools.RAW_SCHEMAS["mcp__mock__add"]["properties"]["a"]["type"], "number")
        # the registered tool actually invokes the server
        caller = tools.TOOLS["mcp__mock__add"][0]
        self.assertEqual(caller(a=4, b=5).strip(), "9")
        # and it shows up in the schema the model sees
        self.assertIn("mcp__mock__add", {t["function"]["name"] for t in tools.schemas()})


if __name__ == "__main__":
    unittest.main()
