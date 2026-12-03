"""Lab 3: meet the status codes and learn to react to each family.

Needs the practice server running.
    uv run python labs/lab03_status_tour.py
"""

import httpx
from script_agents.http_client import status_family

BASE = "http://127.0.0.1:8765"

for code in (200, 201, 400, 401, 403, 404, 429, 500, 503):
    r = httpx.get(f"{BASE}/status/{code}", timeout=10)
    print(f"{r.status_code}  {status_family(r.status_code)}")

print("\n--- raise_for_status() turns 4xx/5xx into an exception ---")
try:
    httpx.get(f"{BASE}/status/404", timeout=10).raise_for_status()
except httpx.HTTPStatusError as exc:
    print("caught:", exc.response.status_code, "for", exc.request.url)

print("\n--- the body of an error often explains it. Always print it. ---")
print(httpx.get(f"{BASE}/status/400", timeout=10).json())

print("\n--- a response that is not JSON ---")
r = httpx.get(f"{BASE}/html", timeout=10)
print("status", r.status_code, "content-type", r.headers["content-type"])
try:
    r.json()
except ValueError as exc:  # json.JSONDecodeError is a ValueError
    print("r.json() failed:", type(exc).__name__)
    print("first 60 chars of r.text:", r.text[:60])
