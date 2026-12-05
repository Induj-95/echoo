"""Echo - check that the AI connection works.  Run: python app/diagnose.py"""
import os
os.environ["ECHO_CACHE"] = "0"  # always test the real connection
import time
import llm

llm.check_key()
print(f"Provider: {llm.PROVIDER} | model: {llm.model_for('fast')}")
tool = {"name": "say", "description": "Say a word.",
        "input_schema": {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]}}
t = time.time()
out = llm.call_tool("fast", "Call the tool with word='hello'.", tool, "hi", max_tokens=300, retries=1)
secs = time.time() - t
if out is None:
    print(f"FAILED after {secs:.0f}s. Read the 'retry ... error' line above: 429 = quota used up, "
          "404 = wrong model name, 503 = Google is busy.")
else:
    print(f"WORKS in {secs:.0f}s. The AI answered: {out}")
