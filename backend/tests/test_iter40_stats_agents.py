# Iter40: player card stats endpoint + promoter (agent) code reuse after removal
import os
import sys
import uuid
import pytest
import requests

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
from pymongo import MongoClient  # noqa: E402

load_dotenv("/app/backend/.env")
BASE = (os.environ.get("EXPO_BACKEND_URL") or open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0]).strip('"').rstrip("/")
API = BASE + "/api"
PIN = "135790"
OWNER = {"Authorization": "Bearer test_token_promoter"}
A, B = "user_test9", "user_test10"
AGENT_FIELDS = ["staff_role", "staff_active", "agent_code", "commission_pct", "credit_limit", "can_adjust", "former_agent_code"]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


# ---- player stats
class TestPlayerStats:
    KEYS = {"truco_games", "truco_wins", "poker_tables", "tournaments", "tournament_prizes"}

    def test_stats_shape_and_no_private_data(self):
        r = requests.get(f"{API}/players/user_test7/stats", headers={"Authorization": "Bearer test_token_1"}, timeout=20)
        assert r.status_code == 200, r.text
        d = r.json()
        assert set(d) == self.KEYS, d
        assert all(isinstance(v, int) and v >= 0 for v in d.values())
        assert d["truco_wins"] <= d["truco_games"] and d["tournament_prizes"] <= d["tournaments"] * 10
        for bad in ("balance", "email", "cpf", "cents"):
            assert bad not in r.text

    def test_stats_requires_auth(self):
        r = requests.get(f"{API}/players/user_test7/stats", timeout=20)
        assert r.status_code in (401, 403)

    def test_stats_unknown_user(self):
        r = requests.get(f"{API}/players/user_doesnotexist_x/stats", headers={"Authorization": "Bearer test_token_1"}, timeout=20)
        print("unknown user ->", r.status_code, r.text[:120])
        assert r.status_code in (200, 404)


# ---- promoter code reuse
@pytest.fixture(scope="module")
def owner():
    snap = {u: db.users.find_one({"user_id": u}, {"_id": 0, **{f: 1 for f in AGENT_FIELDS}}) for u in (A, B)}
    r = requests.post(f"{API}/admin/elevate", headers=OWNER, json={"pin": PIN}, timeout=20)
    if r.status_code != 200:
        pytest.skip(f"elevate failed {r.status_code} {r.text}")
    h = {**OWNER, "X-Admin-Elevation": r.json()["token"], "X-Admin-Pin": PIN}
    yield h
    # restore the two test users' agent fields exactly as before
    for u, s in snap.items():
        s = s or {}
        db.users.update_one({"user_id": u}, {"$unset": {f: "" for f in AGENT_FIELDS if f not in s}})
        if s:
            db.users.update_one({"user_id": u}, {"$set": s})


class TestAgentCodeReuse:
    def test_reuse_code_after_removal(self, owner):
        code = ("T" + uuid.uuid4().hex[:7]).upper()
        body = {"code": code, "commission_pct": 10, "credit_limit": 0, "can_adjust": False}
        r = requests.post(f"{API}/admin/agents", headers=owner, json={**body, "user_id": A}, timeout=20)
        assert r.status_code == 200, r.text
        # while A is active, B can't take the code
        r = requests.post(f"{API}/admin/agents", headers=owner, json={**body, "user_id": B}, timeout=20)
        assert r.status_code == 400 and "Código" in r.text, r.text
        # remove A -> code freed, kept as history
        r = requests.delete(f"{API}/admin/agents/{A}", headers=owner, timeout=20)
        assert r.status_code == 200, r.text
        ua = db.users.find_one({"user_id": A}, {"_id": 0})
        assert ua.get("agent_code") is None and ua.get("former_agent_code") == code and ua.get("staff_role") is None
        # B gets the same code
        r = requests.post(f"{API}/admin/agents", headers=owner, json={**body, "user_id": B}, timeout=20)
        assert r.status_code == 200, r.text
        lst = requests.get(f"{API}/admin/agents", headers=owner, timeout=60).json()
        mine = [a for a in lst if a.get("code") == code]
        assert len(mine) == 1 and mine[0]["user_id"] == B, mine
        # cleanup: remove B
        r = requests.delete(f"{API}/admin/agents/{B}", headers=owner, timeout=20)
        assert r.status_code == 200
        assert not [a for a in requests.get(f"{API}/admin/agents", headers=owner, timeout=60).json() if a["user_id"] in (A, B)]

    def test_suspended_agent_still_blocks_code(self, owner):
        code = ("S" + uuid.uuid4().hex[:7]).upper()
        body = {"code": code, "commission_pct": 5, "credit_limit": 0, "can_adjust": False}
        assert requests.post(f"{API}/admin/agents", headers=owner, json={**body, "user_id": A}, timeout=20).status_code == 200
        assert requests.post(f"{API}/admin/agents/{A}/active", headers=owner, json={"active": False}, timeout=20).status_code == 200
        r = requests.post(f"{API}/admin/agents", headers=owner, json={**body, "user_id": B}, timeout=20)
        assert r.status_code == 400, r.text
        assert requests.delete(f"{API}/admin/agents/{A}", headers=owner, timeout=20).status_code == 200

    def test_remove_requires_pin(self, owner):
        h = {k: v for k, v in owner.items() if k != "X-Admin-Pin"}
        r = requests.delete(f"{API}/admin/agents/{A}", headers=h, timeout=20)
        assert r.status_code in (401, 403), r.text
