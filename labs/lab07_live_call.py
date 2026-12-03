"""Lab 7: the real thing. One call to a real LLM through your own code.

Needs GROQ_API_KEY in code/.env (see .env.example) and internet.
    uv run python labs/lab07_live_call.py
Check the model name in Groq's current model list if you get a 400 or 404.
"""

import httpx
from script_agents.llm import Message, chat

from script_agents.config import get_secret, load_env, mask

BASE_URL = "https://api.groq.com/openai/v1"
MODEL = "llama-3.3-70b-versatile"  # model names change; confirm in Groq's docs

load_env()
key = get_secret("GROQ_API_KEY")
print("using key:", mask(key))  # never print the whole key

messages = [
    Message(role="system", content="You write punchy 15-second video hooks."),
    Message(role="user", content="Topic: why most people quit learning to code."),
]

with httpx.Client() as client:
    result = chat(client, BASE_URL, key, MODEL, messages, temperature=0.7, max_tokens=150)

print("\nreply:", result.text)
print("finish_reason:", result.finish_reason)
print("total_tokens:", result.total_tokens)
