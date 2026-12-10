# Iteration 49 probe: rate limit 429 (local, unique fake IP), XFF spoofing, evil-origin flood not rate-limited
import os
import time
import uuid

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
LOCAL = "http://localhost:8001"
s = requests.Session()

# 1) 429 after 900/min for one IP (fake unique IP via XFF so real users are untouched)
ip = f"10.249.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"
codes = {}
t = time.time()
for i in range(905):
    c = s.get(f"{LOCAL}/api/auth/me", headers={"X-Forwarded-For": ip}).status_code
    codes[c] = codes.get(c, 0) + 1
print("rate-limit local codes", codes, f"{time.time()-t:.1f}s")
print("ip_rate_limit audit:", DB.audit.count_documents({"action": "security.ip_rate_limit", "details.ip": ip}))

# 2) XFF spoofing through the public ingress: which IP does the backend record?
spoof = "203.0.113.77"
requests.get(f"{BASE}/api/auth/me", headers={"Origin": "https://golpe.example.com", "X-Forwarded-For": spoof})
d = DB.audit.find_one({"action": "security.blocked_origin"}, sort=[("at", -1)])
print("public ingress recorded ip:", d["details"]["ip"], "| spoofed honoured:", d["details"]["ip"] == spoof)
# rate-limited IP bypass by rotating XFF
print("same exhausted ip ->", s.get(f"{LOCAL}/api/auth/me", headers={"X-Forwarded-For": ip}).status_code,
      "| rotated ip ->", s.get(f"{LOCAL}/api/auth/me", headers={"X-Forwarded-For": ip + "9"}).status_code)

# 3) Blocked-origin requests skip the rate limiter (every one writes an audit doc)
before = DB.audit.count_documents({"action": "security.blocked_origin", "details.ip": ip})
c2 = {}
for i in range(30):
    c = s.get(f"{LOCAL}/api/auth/me", headers={"X-Forwarded-For": ip, "Origin": "https://golpe.example.com"}).status_code
    c2[c] = c2.get(c, 0) + 1
after = DB.audit.count_documents({"action": "security.blocked_origin", "details.ip": ip})
print("evil-origin from already rate-limited ip codes:", c2, "audit docs added:", after - before)

# 4) Origin edge cases via public URL
host = BASE.split("://", 1)[1]
for o in [f"http://{host}", "null", f"https://{host}.evil.com", "https://truco-poker.emergent.host/"]:
    r = requests.get(f"{BASE}/api/auth/me", headers={"Origin": o, "Authorization": "Bearer test_token_1"})
    print(f"origin {o!r} -> {r.status_code}")

# cleanup: only audit docs created by this probe (by our fake ips)
n = DB.audit.delete_many({"details.ip": {"$in": [ip, ip + "9", spoof]}}).deleted_count
print("cleaned audit docs:", n)
