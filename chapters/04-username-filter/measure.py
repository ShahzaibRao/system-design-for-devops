"""Username-check ki timing naapo: filter ON aur OFF, dono haalaton mein.

Istemaal:
    .venv/bin/python measure.py free 1000     # khaali (available) naam
    .venv/bin/python measure.py taken 1000    # liye hue (seed) naam
"""
import http.client
import json
import sys
import time

kind = sys.argv[1] if len(sys.argv) > 1 else "free"
count = int(sys.argv[2]) if len(sys.argv) > 2 else 1000

if kind == "taken":
    names = [f"seeduser{i:05d}" for i in range(1, count + 1)]
else:
    names = [f"newuser{i:05d}" for i in range(1, count + 1)]

conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=10)
available = 0
start = time.perf_counter()
for name in names:
    conn.request("GET", f"/api/v1/auth/check-username?username={name}")
    resp = conn.getresponse()
    body = json.loads(resp.read())
    available += 1 if body["available"] else 0
elapsed = time.perf_counter() - start
conn.close()

print(f"kind={kind} checks={count} available={available} taken={count - available}")
print(f"total_seconds={elapsed:.3f} avg_ms_per_check={elapsed / count * 1000:.3f}")
