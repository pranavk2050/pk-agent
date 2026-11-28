"""Step 1 · The gateway: one function that can talk to any model.

Groq, OpenRouter, NVIDIA and a local Ollama all accept the same OpenAI "chat
completions" request. So switching provider changes only three things: the URL,
the API key and the model name. The rest of pk-agent calls chat() and never
knows who is answering on the other end.

Part of pk-agent · by Pranav Kulkarni.
"""

import json
import os
import time
import urllib.error
import urllib.request

import config
import telemetry

#   name           base URL                                API key variable      default model
PROVIDERS = {
    "groq":       ("https://api.groq.com/openai/v1",      "GROQ_API_KEY",       "openai/gpt-oss-120b"),
    "openrouter": ("https://openrouter.ai/api/v1",        "OPENROUTER_API_KEY", "openai/gpt-oss-20b:free"),
    "nvidia":     ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY",     "nvidia/nemotron-3.5-super-vl-120b-a12b"),
    "ollama":     ("http://localhost:11434/v1",           None,                 "qwen3:4b"),  # local, no key
}


def model_name():
    return config.MODEL or PROVIDERS[config.PROVIDER][2]


def chat(messages, tools, on_token=None):
    """Send the whole conversation and return the model's next message.

    Pass on_token to stream the reply: it's read fragment by fragment and
    on_token(text) is called with each one as it lands, so the user watches it
    typed out live. Without it we wait for the whole reply (the quiet summary call).
    """
    base_url, key_variable, _ = PROVIDERS[config.PROVIDER]
    headers = {"Content-Type": "application/json",
               "User-Agent": "pk-agent"}  # some gateways block Python's default one
    if key_variable:  # cloud providers need a key; a local Ollama doesn't
        api_key = os.environ.get(key_variable)
        if not api_key:
            raise RuntimeError(f"set {key_variable} in your .env to use {config.PROVIDER}")
        headers["Authorization"] = f"Bearer {api_key}"

    body = {"model": model_name(), "messages": messages}
    if tools:  # some providers reject an empty tools list
        body["tools"] = tools
    if on_token is not None:
        body["stream"] = True
    request = urllib.request.Request(base_url + "/chat/completions",
                                     data=json.dumps(body).encode(), headers=headers)

    elapsed = telemetry.timer()
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                reply = (clean(json.load(response)["choices"][0]["message"])
                         if on_token is None else read_stream(response, on_token))
            telemetry.log("model", provider=config.PROVIDER, model=model_name(),
                          ms=elapsed(), streamed=on_token is not None)
            return reply
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(wait_time(error, attempt))
                continue
            details = error.read().decode(errors="replace")[:300]
            if config.PROVIDER == "ollama" and error.code == 404:
                details += f" (download it first: ollama pull {model_name()})"
            raise RuntimeError(f"{config.PROVIDER} returned {error.code}: {details}")
        except urllib.error.URLError as error:  # couldn't connect at all
            hint = " (is Ollama running? try: ollama serve)" if config.PROVIDER == "ollama" else ""
            raise RuntimeError(f"can't reach {base_url}: {error.reason}{hint}")


def wait_time(error, attempt):
    """How long to wait before retrying. A rate-limited provider usually tells us
    in a Retry-After header; otherwise wait 2s, 4s, 8s, 16s."""
    try:
        seconds = float(error.headers.get("Retry-After"))
    except (TypeError, ValueError):
        seconds = 2 ** (attempt + 1)
    seconds = min(seconds, 60)
    print(f"  ({config.PROVIDER} is busy or rate-limited; retrying in {seconds:.0f}s)")
    return seconds


def clean(message):
    """Keep only the standard fields so the reply can go back into the history.

    Providers add their own extras (like "reasoning"), and another provider may
    reject them. Stripping them is what lets you switch provider mid-chat.
    """
    reply = {"role": "assistant", "content": message.get("content") or ""}
    if message.get("tool_calls"):
        reply["tool_calls"] = []
        for call in message["tool_calls"]:
            arguments = call["function"].get("arguments") or "{}"
            if not isinstance(arguments, str):  # a few providers send a dict
                arguments = json.dumps(arguments)
            reply["tool_calls"].append({
                "id": call["id"],
                "type": "function",
                "function": {"name": call["function"]["name"], "arguments": arguments},
            })
    return reply


def read_stream(response, on_token):
    """Read a streaming (server-sent events) reply: print each text fragment as it
    lands, then reassemble the final message exactly like clean() would.

    The reply comes as lines of `data: {json}`, ending with `data: [DONE]`. Text
    arrives in the delta's "content"; a tool call arrives split across several
    deltas (its name once, then its arguments a few characters at a time), tied
    together by an "index", so we collect the pieces per index.
    """
    content = ""
    calls = {}  # index -> {"id", "name", "arguments"}
    for raw in response:
        line = raw.decode("utf-8", errors="replace").strip()
        if not line.startswith("data:"):
            continue
        payload = line[len("data:"):].strip()
        if payload == "[DONE]":
            break
        try:
            delta = json.loads(payload)["choices"][0]["delta"]
        except (json.JSONDecodeError, KeyError, IndexError):
            continue
        if delta.get("content"):
            content += delta["content"]
            on_token(delta["content"])
        for fragment in delta.get("tool_calls") or []:
            slot = calls.setdefault(fragment.get("index", 0),
                                    {"id": "", "name": "", "arguments": ""})
            if fragment.get("id"):
                slot["id"] = fragment["id"]
            function = fragment.get("function") or {}
            if function.get("name"):
                slot["name"] = function["name"]
            arguments = function.get("arguments")
            if arguments:  # usually a string fragment; a few providers send a dict
                slot["arguments"] += arguments if isinstance(arguments, str) else json.dumps(arguments)

    reply = {"role": "assistant", "content": content}
    if calls:
        reply["tool_calls"] = [
            {"id": slot["id"] or f"call_{index}", "type": "function",
             "function": {"name": slot["name"], "arguments": slot["arguments"] or "{}"}}
            for index, slot in sorted(calls.items())
        ]
    return reply
