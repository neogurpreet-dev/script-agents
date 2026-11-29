"""Lab 2: send requests and watch what the server really receives.

Needs the practice server running in another terminal.
    uv run python labs/lab02_see_the_request.py
Look at BOTH terminals: this one shows the response, the server's shows the raw request.
"""

import httpx

BASE = "http://127.0.0.1:8765"

print("--- GET with query parameters ---")
r = httpx.get(f"{BASE}/echo", params={"topic": "sleep", "q": "hello world"}, timeout=10)
print("status:", r.status_code)
print("final URL:", r.url)  # see how the space was encoded
print("content-type:", r.headers["content-type"])
print("body as dict:", r.json())

print("\n--- POST with a JSON body ---")
r = httpx.post(f"{BASE}/echo", json={"topic": "sleep", "tags": ["health", "habits"]}, timeout=10)
data = r.json()
print("status:", r.status_code)
print("server saw Content-Type:", data["headers"].get("content-type"))
print("server parsed the JSON as:", data["json"])

print("\n--- Same data, but the body is NOT valid JSON ---")
r = httpx.post(f"{BASE}/echo", content=b"{'topic': 'sleep',}", timeout=10)
print("server says the body was:", r.json()["json"])
