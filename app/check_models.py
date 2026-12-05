"""
Shows which AI models your key can use. Run:  python app/check_models.py
Then pick a model name from the list and set it, e.g.:  set ECHO_MODEL=model-name
"""
import os
import llm

llm.check_key()
cfg = llm._cfg()
if llm.PROVIDER == "anthropic":
    for m in llm._get_client().models.list():
        print(m.id)
else:
    client = llm._get_client()
    print(f"Provider: {llm.PROVIDER}. Models available to your key:\n")
    for m in client.models.list():
        print(m.id.replace("models/", ""))
    print(f"\nCurrently using: {llm.model_for('smart')}")
