"""Lab 6: watch retry with backoff work (and refuse to work).

Needs the practice server running.
    uv run python labs/lab06_retry_demo.py
"""

import time

import httpx
from script_agents.http_client import request_with_retry

BASE = "http://127.0.0.1:8765"


def loud_sleep(seconds: float) -> None:
    print(f"   ...waiting {seconds}s before the next try")
    time.sleep(seconds)


client = httpx.Client()
httpx.get(f"{BASE}/reset")

print("1) /flaky fails twice with 503, then works. Expect waits of 0.5s then 1.0s.")
r = request_with_retry(client, "GET", f"{BASE}/flaky", base_delay=0.5, sleep=loud_sleep)
print("   result:", r.status_code, r.json())

httpx.get(f"{BASE}/reset")
print("\n2) /limited allows 3 calls, then 429 with Retry-After: 2. Calls 4 and 5:")
for _ in range(3):
    client.get(f"{BASE}/limited")
r = request_with_retry(client, "GET", f"{BASE}/limited", tries=2, sleep=loud_sleep)
print("   result:", r.status_code, "(it waited the 2 seconds the server asked for)")

print("\n3) A 400 must NOT be retried. Expect an immediate error:")
try:
    request_with_retry(client, "GET", f"{BASE}/status/400", sleep=loud_sleep)
except httpx.HTTPStatusError as exc:
    print("   raised at once:", exc.response.status_code)

print("\n4) A timeout is retried, then given up. /slow?s=3 with a 0.5s timeout:")
try:
    request_with_retry(
        client, "GET", f"{BASE}/slow", params={"s": 3}, timeout=0.5,
        tries=2, base_delay=0.2, sleep=loud_sleep,
    )
except httpx.TimeoutException as exc:
    print("   gave up with:", type(exc).__name__)
