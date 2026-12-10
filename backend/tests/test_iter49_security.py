# Iteration 49: security hardening (CPF encryption, hashed sessions, origin guard, headers, rate limit, role checks)
import hashlib
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
sys.path.insert(0, "/app/backend")
import secure  # noqa: E402


def test_cpf(i):  # same as seed_test_users.test_cpf (not imported: that module seeds on import)
    base = f"{900000000 + i:09d}"
    for n in (9, 10):
        tot = sum(int(base[k]) * (n + 1 - k) for k in range(n))
        base += str((tot * 10 % 11) % 10)
    return base


test_cpf.__test__ = False

BASE_URL = (os.environ.get("EXPO_BACKEND_URL") or os.environ.get("EXPO_PUBLIC_BACKEND_URL")).rstrip("/")
HOST = BASE_URL.split("://", 1)[1]
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EVIL = "https://golpe.example.com"
GOOD = "https://truco-poker.emergent.host"


def H(tok, **extra):
    return {"Authorization": f"Bearer {tok}", **extra}


def sha(t):
    return "h:" + hashlib.sha256(t.encode()).hexdigest()


def make_cpf(seed):
    base = f"{seed:09d}"
    for n in (9, 10):
        tot = sum(int(base[k]) * (n + 1 - k) for k in range(n))
        base += str((tot * 10 % 11) % 10)
    return base


@pytest.fixture
def temp_user():
    """TEST_ user without CPF, with a hashed session; removed by id afterwards."""
    uid = f"user_TEST_{uuid.uuid4().hex[:8]}"
    tok = f"TEST_tok_{uuid.uuid4().hex}"
    now = datetime.now(timezone.utc)
    DB.users.insert_one({"user_id": uid, "email": f"{uid}@example.com", "name": "TEST_nocpf", "balance": 100,
                         "role": "player", "created_at": now})
    DB.user_sessions.insert_one({"session_token": secure.token_hash(tok), "user_id": uid,
                                 "expires_at": now + timedelta(days=1), "created_at": now})
    yield uid, tok
    DB.users.delete_one({"user_id": uid})
    DB.user_sessions.delete_many({"user_id": uid})


# ---------------- CPF encryption
class TestCpf:
    def test_no_plaintext_cpf_in_db(self):
        assert DB.users.count_documents({"cpf": {"$exists": True}}) == 0
        u = DB.users.find_one({"user_id": "user_test1"})
        assert len(u["cpf_hash"]) == 64 and u["cpf_enc"].startswith("gAAAA")
        assert secure.decrypt(u["cpf_enc"]) == test_cpf(1)
        assert u["cpf_mask"].endswith(test_cpf(1)[9:])
        assert test_cpf(1) not in str(u)

    def test_cpf_hash_unique_index(self):
        idx = {i["name"]: i for i in DB.users.list_indexes()}
        assert idx["cpf_hash"].get("unique") is True

    def test_me_masks_cpf(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=H("test_token_1"))
        assert r.status_code == 200
        d = r.json()
        assert d["cpf_set"] is True and d["cpf_mask"].startswith("***.***.")
        for k in ("cpf", "cpf_enc", "cpf_hash"):
            assert k not in d
        assert test_cpf(1) not in r.text

    def test_need_cpf_and_duplicate_and_register(self, temp_user):
        uid, tok = temp_user
        r = requests.post(f"{BASE_URL}/api/rooms", headers=H(tok), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2})
        assert r.status_code == 403 and "CPF" in r.json()["detail"]
        r = requests.post(f"{BASE_URL}/api/me/cpf", headers=H(tok), json={"cpf": test_cpf(1)})
        assert r.status_code == 409, r.text
        r = requests.post(f"{BASE_URL}/api/me/cpf", headers=H(tok), json={"cpf": "12345678900"})
        assert r.status_code == 400
        new = make_cpf(int(uuid.uuid4().int % 800000000) + 100000000)
        r = requests.post(f"{BASE_URL}/api/me/cpf", headers=H(tok), json={"cpf": new})
        assert r.status_code == 200 and r.json()["cpf_set"] is True, r.text
        doc = DB.users.find_one({"user_id": uid})
        assert "cpf" not in doc and secure.decrypt(doc["cpf_enc"]) == new
        r = requests.post(f"{BASE_URL}/api/me/cpf", headers=H(tok), json={"cpf": make_cpf(123456780)})
        assert r.status_code == 400


# ---------------- Sessions
class TestSessions:
    def test_all_sessions_hashed(self):
        assert DB.user_sessions.count_documents({"session_token": {"$not": {"$regex": "^h:"}}}) == 0
        assert DB.user_sessions.find_one({"session_token": sha("test_token_1")}) is not None
        assert DB.user_sessions.find_one({"session_token": "test_token_1"}) is None

    def test_legacy_session_converted_then_logout(self, temp_user):
        uid, _ = temp_user
        raw = f"TEST_legacy_{uuid.uuid4().hex}"
        DB.user_sessions.insert_one({"session_token": raw, "user_id": uid,
                                     "expires_at": datetime.now(timezone.utc) + timedelta(days=1)})
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=H(raw))
        assert r.status_code == 200 and r.json()["user_id"] == uid
        assert DB.user_sessions.find_one({"session_token": raw}) is None
        assert DB.user_sessions.find_one({"session_token": sha(raw)}) is not None
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=H(raw)).status_code == 200
        r = requests.post(f"{BASE_URL}/api/auth/logout", headers=H(raw))
        assert r.status_code == 200
        assert DB.user_sessions.find_one({"session_token": sha(raw)}) is None
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=H(raw)).status_code == 401

    def test_hash_as_token_rejected(self):
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=H(sha("test_token_1"))).status_code == 401

    def test_no_token_401(self):
        assert requests.get(f"{BASE_URL}/api/auth/me").status_code == 401
        assert requests.get(f"{BASE_URL}/api/wallet/transactions").status_code == 401


# ---------------- Origin guard / CORS / headers
class TestOrigin:
    def test_evil_origin_blocked_and_audited(self):
        marker = f"/api/auth/me?x={uuid.uuid4().hex[:6]}"
        r = requests.get(f"{BASE_URL}{marker}", headers=H("test_token_1", Origin=EVIL))
        assert r.status_code == 403 and "Origem" in r.json()["detail"]
        doc = DB.audit.find_one({"action": "security.blocked_origin", "details.origin": EVIL}, sort=[("at", -1)])
        assert doc is not None and doc["details"]["path"] == "/api/auth/me"

    def test_allowed_origin(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=H("test_token_1", Origin=GOOD))
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == GOOD

    def test_same_host_origin(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=H("test_token_1", Origin=BASE_URL))
        assert r.status_code == 200

    def test_no_origin_native(self):
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=H("test_token_1")).status_code == 200

    def test_preflight_evil_no_acao(self):
        r = requests.options(f"{BASE_URL}/api/auth/me", headers={"Origin": EVIL, "Access-Control-Request-Method": "GET",
                                                                 "Access-Control-Request-Headers": "authorization"})
        assert "access-control-allow-origin" not in {k.lower() for k in r.headers}

    def test_preflight_good(self):
        r = requests.options(f"{BASE_URL}/api/auth/me", headers={"Origin": GOOD, "Access-Control-Request-Method": "GET",
                                                                 "Access-Control-Request-Headers": "authorization"})
        assert r.status_code == 200 and r.headers.get("access-control-allow-origin") == GOOD

    def test_security_headers(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=H("test_token_1"))
        assert r.headers.get("x-frame-options") == "DENY"
        assert r.headers.get("x-content-type-options") == "nosniff"
        assert "max-age" in (r.headers.get("strict-transport-security") or "")


# ---------------- Role checks (player token)
class TestRoles:
    @pytest.mark.parametrize("method,path,body", [
        ("get", "/api/agent/me", None), ("post", "/api/agent/adjust", {"user_id": "user_test2", "amount": 10}),
        ("get", "/api/admin/users", None), ("post", "/api/promoter/adjust", {"user_id": "user_test2", "amount": 10}),
        ("get", "/api/staff/requests", None), ("get", "/api/promoter/users", None)])
    def test_player_forbidden(self, method, path, body):
        r = getattr(requests, method)(f"{BASE_URL}{path}", headers=H("test_token_1"), json=body)
        assert r.status_code in (401, 403), f"{path} -> {r.status_code} {r.text[:120]}"


# ---------------- Regression smoke
class TestSmoke:
    def test_truco_create_join_leave(self):
        r = requests.post(f"{BASE_URL}/api/rooms", headers=H("test_token_1", Origin=BASE_URL),
                          json={"game": "truco", "variant": "paulista", "stake": 1, "players": 4})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        try:
            j = requests.post(f"{BASE_URL}/api/rooms/{code}/join", headers=H("test_token_2"), json={})
            assert j.status_code == 200, j.text
        finally:
            requests.post(f"{BASE_URL}/api/rooms/{code}/leave", headers=H("test_token_2"), json={})
            requests.post(f"{BASE_URL}/api/rooms/{code}/leave", headers=H("test_token_1"), json={})

    def test_owner_elevate_and_admin_users_no_cpf_leak(self):
        r = requests.post(f"{BASE_URL}/api/admin/elevate", headers=H("test_token_promoter"), json={"pin": "135790"})
        assert r.status_code == 200, r.text
        el = r.json()["token"]
        u = requests.get(f"{BASE_URL}/api/admin/users", headers=H("test_token_promoter", **{"X-Admin-Elevation": el}))
        assert u.status_code == 200 and len(u.json()) > 0
        assert "cpf_enc" not in u.text and "cpf_hash" not in u.text and test_cpf(1) not in u.text

    def test_tournaments_and_wallet(self):
        assert requests.get(f"{BASE_URL}/api/tournaments", headers=H("test_token_1")).status_code == 200
        assert requests.get(f"{BASE_URL}/api/wallet/transactions", headers=H("test_token_1")).status_code == 200
