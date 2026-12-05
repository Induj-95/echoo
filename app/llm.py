"""
Echo - one place that talks to the AI. Lets you switch between FREE and paid providers
without changing any other code.

Choose the provider with the environment variable ECHO_PROVIDER:
    gemini     (FREE, Google AI Studio)   key: GEMINI_API_KEY   <- recommended
    groq       (FREE, Groq)               key: GROQ_API_KEY
    anthropic  (paid, Claude)             key: ANTHROPIC_API_KEY   (default if ECHO_PROVIDER is not set)

Optional overrides: ECHO_MODEL (stronger model), ECHO_FAST_MODEL (cheaper model for search selection).
"""
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

PROVIDER = os.getenv("ECHO_PROVIDER", "anthropic").lower()

CONFIG = {
    "anthropic": {"key_env": "ANTHROPIC_API_KEY", "base_url": None,
                  "smart": "claude-sonnet-5-5", "fast": "claude-haiku-5-5"},
    "gemini": {"key_env": "GEMINI_API_KEY",
               "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
               "smart": "gemini-4-hydrogen", "fast": "gemini-4-hydrogen"},
    "groq": {"key_env": "GROQ_API_KEY", "base_url": "https://api.groq.com/openai/v1",
             "smart": "llama-3.3-70b-versatile", "fast": "llama-3.1-8b-instant"},
}


def _cfg():
    if PROVIDER not in CONFIG:
        raise SystemExit(f"Unknown ECHO_PROVIDER '{PROVIDER}'. Use gemini, groq or anthropic.")
    return CONFIG[PROVIDER]


def model_for(role: str) -> str:
    override = os.getenv("ECHO_MODEL" if role == "smart" else "ECHO_FAST_MODEL")
    return override or _cfg()[role]


def check_key():
    try:
        from dotenv import load_dotenv
        from pathlib import Path
        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    env = _cfg()["key_env"]
    if not os.getenv(env):
        raise SystemExit(f"{env} is not set. Set it in the terminal first (see the setup steps).")


_client = None


def _get_client():
    global _client
    if _client is None:
        check_key()
        cfg = _cfg()
        if PROVIDER == "anthropic":
            import anthropic
            _client = anthropic.Anthropic()
        else:
            from openai import OpenAI
            _client = OpenAI(api_key=os.getenv(cfg["key_env"]), base_url=cfg["base_url"])
    return _client


def _json_from_text(text: str):
    """Fallback: pull a JSON object out of plain text (some free models ignore tool calls)."""
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


def _call_once(role, system, tool, user_text, max_tokens, force_tool):
    client = _get_client()
    model = model_for(role)
    if PROVIDER == "anthropic":
        resp = client.messages.create(
            model=model, max_tokens=max_tokens, system=system, tools=[tool],
            tool_choice={"type": "tool", "name": tool["name"]},
            messages=[{"role": "user", "content": user_text}])
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use":
                return block.input
        return None
    # OpenAI-compatible providers (Gemini, Groq)
    oa_tool = {"type": "function", "function": {
        "name": tool["name"], "description": tool["description"], "parameters": tool["input_schema"]}}
    kwargs = dict(model=model, max_tokens=max_tokens, tools=[oa_tool],
                  messages=[{"role": "system", "content": system},
                            {"role": "user", "content": user_text}])
    effort = os.getenv("ECHO_REASONING_EFFORT")  # e.g. low | medium | high (optional)
    if effort:
        kwargs["reasoning_effort"] = effort
    if force_tool:
        kwargs["tool_choice"] = {"type": "function", "function": {"name": tool["name"]}}
    else:
        kwargs["messages"][0]["content"] += (
            "\n\nIMPORTANT: respond with ONE JSON object only, matching this JSON schema, no other text:\n"
            + json.dumps(tool["input_schema"]))
    msg = client.chat.completions.create(**kwargs).choices[0].message
    if getattr(msg, "tool_calls", None):
        try:
            return json.loads(msg.tool_calls[0].function.arguments)
        except json.JSONDecodeError:
            pass
    return _json_from_text(msg.content or "")


CACHE = Path(__file__).resolve().parent.parent / "data" / "processed" / "ai_cache.json"


def call_tool(role, system, tool, user_text, max_tokens=4000, retries=5):
    """Same question as before -> saved reply (no quota used). Set ECHO_CACHE=0 to always ask the AI."""
    if os.getenv("ECHO_CACHE", "1") == "0":
        return _ask(role, system, tool, user_text, max_tokens, retries)
    key = hashlib.sha256(json.dumps([PROVIDER, model_for(role), system, tool, user_text]).encode()).hexdigest()
    try:
        cache = json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if key in cache:
        return cache[key]
    out = _ask(role, system, tool, user_text, max_tokens, retries)
    if out:
        cache[key] = out
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return out


def _ask(role, system, tool, user_text, max_tokens, retries):
    """Ask the AI and get back a Python dict that matches the tool's schema (or None)."""
    force_tool = True
    for attempt in range(retries):
        try:
            out = _call_once(role, system, tool, user_text, max_tokens, force_tool)
            if out is not None:
                return out
            force_tool = False  # model did not return structured output: ask for plain JSON next time
        except Exception as e:
            body = getattr(e, "body", None) or getattr(e, "message", "")
            msg = f"{type(e).__name__}: {e} {body}"
            if "tool_choice" in msg or "tool choice" in msg:
                force_tool = False
            wait = 5 * (2 ** attempt)  # free tiers rate-limit: wait longer each time (5,10,20,40,80 s)
            print(f"   retry {attempt + 1}/{retries} after error: {msg[:400]} (waiting {wait}s)",
                  file=sys.stderr)
            time.sleep(wait)
    return None
