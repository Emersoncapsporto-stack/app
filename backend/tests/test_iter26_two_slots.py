# Iteration 26: two slots (Tigre da Sorte respin + Dragão Dourado multiplier), per-game config, spin ledger
import os
import pytest
import requests


def _base():
    u = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")
    if not u:
        for line in open("/app/frontend/.env"):
            if line.startswith("EXPO_PUBLIC_BACKEND_URL=") or line.startswith("EXPO_BACKEND_URL="):
                u = line.split("=", 1)[1].strip().strip('"')
                break
    return u.rstrip("/") + "/api"


B = _base()
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
PB = {"Authorization": "Bearer test_token_promoter"}


def me(i):
    return requests.get(B + "/auth/me", headers=H[i]).json()["balance"]  # already includes cents


# ---------- config per game
class TestConfig:
    @pytest.mark.parametrize("gid,name,feature,wild", [("tiger", "Tigre da Sorte", "respin", "tiger"),
                                                        ("dragon", "Dragão Dourado", "multiplier", "dragon")])
    def test_config_game(self, gid, name, feature, wild):
        r = requests.get(B + f"/slot/config?game_id={gid}", headers=H[8])
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["game"] == gid and d["name"] == name and d["feature"] == feature and d["wild"] == wild
        assert len(d["symbols"]) == 7 and d["symbols"][0]["id"] == wild and d["symbols"][0]["pay"] == 50
        assert all({"id", "name", "pay"} <= set(s) for s in d["symbols"])
        assert len(d["lines"]) == 5 and d["full_mult"] == 10

    def test_config_default_is_tiger(self):
        d = requests.get(B + "/slot/config", headers=H[8]).json()
        assert d["game"] == "tiger"

    def test_config_unknown_404(self):
        r = requests.get(B + "/slot/config?game_id=nope", headers=H[8])
        assert r.status_code == 404

    def test_config_requires_auth(self):
        assert requests.get(B + "/slot/config?game_id=dragon").status_code == 401


@pytest.fixture(scope="module")
def nocpf():
    """TEST_ user with session but no CPF; removed by id afterwards."""
    import asyncio, uuid
    from datetime import datetime, timedelta, timezone
    from dotenv import load_dotenv
    from motor.motor_asyncio import AsyncIOMotorClient
    load_dotenv("/app/backend/.env")
    uid, tok = f"TEST_nocpf_{uuid.uuid4().hex[:8]}", f"TEST_tok_{uuid.uuid4().hex}"
    now = datetime.now(timezone.utc)

    async def run(coro_fn):
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        await coro_fn(db)
    async def ins(db):
        await db.users.insert_one({"user_id": uid, "email": f"{uid}@example.com", "name": uid, "balance": 50, "role": "player", "created_at": now})
        await db.user_sessions.insert_one({"session_token": tok, "user_id": uid, "expires_at": now + timedelta(days=1), "created_at": now})
    async def rm(db):
        await db.users.delete_one({"user_id": uid})
        await db.user_sessions.delete_one({"session_token": tok})
    asyncio.run(run(ins))
    yield {"Authorization": f"Bearer {tok}"}
    asyncio.run(run(rm))


# ---------- spins
class TestSpin:
    def test_spin_unknown_game_404(self):
        b0 = me(9)
        r = requests.post(B + "/slot/spin", headers=H[9], json={"bet": 1, "game": "nope"})
        assert r.status_code == 404
        assert me(9) == b0, "balance must not change on unknown game"

    def test_spin_no_cpf_403(self, nocpf):
        r = requests.post(B + "/slot/spin", headers=nocpf, json={"bet": 1, "game": "dragon"})
        assert r.status_code == 403, r.text
        assert "CPF" in r.json()["detail"]

    def test_bet_bounds(self):
        c = requests.get(B + "/slot/config?game_id=dragon", headers=H[9]).json()
        for bet in (0, c["max_bet"] + 1):
            r = requests.post(B + "/slot/spin", headers=H[9], json={"bet": bet, "game": "dragon"})
            assert r.status_code in (400, 422), (bet, r.text)

    @pytest.mark.parametrize("gid,uid", [("tiger", 9), ("dragon", 10)])
    def test_balance_conservation_and_history(self, gid, uid):
        before = me(uid)
        if before < 20:
            pytest.skip("low balance")
        seen_feature = None
        for _ in range(15):
            r = requests.post(B + "/slot/spin", headers=H[uid], json={"bet": 1, "game": gid})
            if r.status_code == 400 and "Limite" in r.text:
                pytest.skip("daily cap reached")
            assert r.status_code == 200, r.text
            d = r.json()
            assert len(d["grid"]) == 9
            assert abs(d["balance"] - (before - 1 + d["win"])) < 1e-6, (before, d)
            before = d["balance"]
            if d["win"] > 0:
                assert d["wins"]
            if d["feature"]:
                seen_feature = d["feature"]
                if gid == "dragon":
                    assert d["feature"]["type"] == "multiplier" and d["feature"]["mult"] in (2, 3, 5, 10)
                    base = sum(w["mult"] for w in d["wins"]) * (10 if d["full"] else 1)
                    assert d["mult"] == base * d["feature"]["mult"]
                else:
                    assert d["feature"]["type"] == "respin" and d["feature"]["frames"]
                    assert d["feature"]["frames"][-1] == d["grid"]
        assert abs(me(uid) - before) < 1e-6
        h = requests.get(B + "/slot/history", headers=H[uid]).json()
        assert h[0]["game"] == gid and "_id" not in h[0] and "grid" not in h[0]
        print("feature seen:", seen_feature)


# ---------- engine unit: multiplier + respin
class TestEngineUnit:
    def test_dragon_multiplier_in_mult(self):
        import sys, random
        sys.path.insert(0, "/app/backend")
        import slot
        g = slot.GAMES["dragon"]
        rng = random.Random(1)
        hits = 0
        for _ in range(20000):
            grid, boost, f = slot.feature_roll(g, rng, 3)
            if f:
                hits += 1
                assert f["type"] == "multiplier" and boost == f["mult"]
                wins, mult, full = slot.evaluate(g, grid, boost)
                assert mult == sum(w[2] for w in wins) * (10 if full else 1) * boost
        assert hits > 0

    def test_tiger_respin_frames(self):
        import sys, random
        sys.path.insert(0, "/app/backend")
        import slot
        g = slot.GAMES["tiger"]
        rng = random.Random(2)
        sym, frames, grid = slot.respin_feature(g, rng)
        assert frames[-1] == grid and slot.line_wins(g, grid)

    def test_base_rtp_cached_per_game(self):
        import sys
        sys.path.insert(0, "/app/backend")
        import slot
        t = slot.base_rtp(3.0, "tiger", 20000)
        d = slot.base_rtp(3.0, "dragon", 20000)
        print("base rtp tiger", t, "dragon", d)
        assert t > 0.95 and d > 0.95, "raw reels must be >= target RTP so the gate can reach 95%"
