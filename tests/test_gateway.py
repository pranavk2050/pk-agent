"""Gateway: parsing a streamed reply and cleaning a message. No network here -
read_stream() is fed a synthetic stream and clean() a plain dict."""

import json
import unittest

import config
import gateway


def sse(chunks):
    """Turn a list of chunk dicts into raw `data: {json}` lines plus [DONE]."""
    lines = [("data: " + json.dumps(c)).encode() + b"\n" for c in chunks]
    lines.append(b"data: [DONE]\n")
    return iter(lines)


class GatewayTest(unittest.TestCase):
    def test_read_stream_assembles_content_and_split_tool_call(self):
        chunks = [
            {"choices": [{"delta": {"role": "assistant"}}]},
            {"choices": [{"delta": {"content": "Hel"}}]},
            {"choices": [{"delta": {"content": "lo"}}]},
            {"choices": [{"delta": {"tool_calls": [
                {"index": 0, "id": "call_1",
                 "function": {"name": "write_file", "arguments": '{"path":'}}]}}]},
            {"choices": [{"delta": {"tool_calls": [
                {"index": 0, "function": {"arguments": '"a.txt"}'}}]}}]},
        ]
        tokens = []
        reply = gateway.read_stream(sse(chunks), tokens.append)
        self.assertEqual(tokens, ["Hel", "lo"])
        self.assertEqual(reply["content"], "Hello")
        call = reply["tool_calls"][0]
        self.assertEqual(call["function"]["name"], "write_file")
        self.assertEqual(json.loads(call["function"]["arguments"]), {"path": "a.txt"})

    def test_clean_strips_extras_and_stringifies_dict_args(self):
        message = {"role": "assistant", "content": "hi", "reasoning": "should be dropped",
                   "tool_calls": [{"id": "1", "function": {"name": "f", "arguments": {"a": 1}}}]}
        cleaned = gateway.clean(message)
        self.assertNotIn("reasoning", cleaned)
        self.assertEqual(cleaned["tool_calls"][0]["function"]["arguments"], '{"a": 1}')

    def test_model_name_default_vs_override(self):
        saved = config.MODEL
        try:
            config.MODEL = None
            self.assertEqual(gateway.model_name(), gateway.PROVIDERS[config.PROVIDER][2])
            config.MODEL = "custom-model"
            self.assertEqual(gateway.model_name(), "custom-model")
        finally:
            config.MODEL = saved


if __name__ == "__main__":
    unittest.main()
