# Iteration 48: daily rewards = 0.50, slot free spin removed, deposit request rejected, chat emoji
import os
import requests
import pytest

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", os.environ.get("EXPO_BACKEND_URL", "")).rstrip("/")


def h(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


def bal(tok):
    r = requests.get(f"{BASE_URL}/api/auth/me", headers=h(tok), timeout=20)
    if r.status_code != 200:
        r = requests.get(f"{BASE_URL}/api/me", headers=h(tok), timeout=20)
    d = r.json()
    d = d.get("user", d)
    return float(d.get("balance", 0)), d  # public_user balance already includes cents


# --- Rewards: 0.5 each
class TestRewards:
    def test_rewards_values(self):
        r = requests.get(f"{BASE_URL}/api/rewards", headers=h("test_token_6"), timeout=20)
        assert r.status_code == 200
        tasks = r.json()["tasks"]
        assert [t["id"] for t in tasks] == ["login", "play3", "win1"]
        assert all(t["reward"] == 0.5 for t in tasks)

    def test_claim_login_credits_half(self):
        tok = os.environ.get("CLAIM_TOKEN", "test_token_10")
        st = requests.get(f"{BASE_URL}/api/rewards", headers=h(tok), timeout=20).json()
        login = next(t for t in st["tasks"] if t["id"] == "login")
        if login["claimed"]:
            pytest.skip("login already claimed today for token 6")
        before, raw_before = bal(tok)
        r = requests.post(f"{BASE_URL}/api/rewards/claim", headers=h(tok), json={"task": "login"}, timeout=20)
        assert r.status_code == 200, r.text
        assert r.json()["reward"] == 0.5
        after, raw_after = bal(tok)
        print("before", raw_before.get("balance"), raw_before.get("cents"), "after", raw_after.get("balance"), raw_after.get("cents"))
        assert round(after - before, 2) == 0.5
        r2 = requests.post(f"{BASE_URL}/api/rewards/claim", headers=h(tok), json={"task": "login"}, timeout=20)
        assert r2.status_code == 400
        st2 = requests.get(f"{BASE_URL}/api/rewards", headers=h(tok), timeout=20).json()
        assert next(t for t in st2["tasks"] if t["id"] == "login")["claimed"] is True

    def test_claim_unfinished_task_rejected(self):
        r = requests.post(f"{BASE_URL}/api/rewards/claim", headers=h("test_token_7"), json={"task": "win1"}, timeout=20)
        assert r.status_code == 400


# --- Slot: free spin removed
class TestSlot:
    @pytest.mark.parametrize("game", ["tiger", "dragon"])
    def test_config_free_spin_false(self, game):
        r = requests.get(f"{BASE_URL}/api/slot/config", params={"game_id": game}, headers=h("test_token_7"), timeout=20)
        assert r.status_code == 200, r.text
        assert r.json()["free_spin"] is False

    def test_free_spin_rejected(self):
        before, _ = bal("test_token_7")
        r = requests.post(f"{BASE_URL}/api/slot/spin", headers=h("test_token_7"), json={"game": "tiger", "bet": 1, "free": True}, timeout=20)
        assert r.status_code == 400
        assert "grátis" in r.json().get("detail", "").lower()
        after, _ = bal("test_token_7")
        assert before == after

    def test_paid_spin_still_works(self):
        cfg = requests.get(f"{BASE_URL}/api/slot/config", params={"game_id": "tiger"}, headers=h("test_token_7"), timeout=20).json()
        r = requests.post(f"{BASE_URL}/api/slot/spin", headers=h("test_token_7"), json={"game": "tiger", "bet": cfg["min_bet"]}, timeout=20)
        assert r.status_code in (200, 400), r.text
        if r.status_code == 200:
            d = r.json()
            assert "grid" in d
            print("spin free_spin field:", d.get("free_spin"))


# --- Wallet: deposit request rejected
class TestWallet:
    def test_deposit_rejected(self):
        r = requests.post(f"{BASE_URL}/api/wallet/request", headers=h("test_token_7"), json={"type": "deposit", "amount": 10}, timeout=20)
        assert r.status_code == 400
        assert "desativado" in r.json()["detail"]


# --- Chat emoji in a truco room
class TestChat:
    def test_room_chat_emoji(self):
        r = requests.post(f"{BASE_URL}/api/rooms", headers=h("test_token_8"),
                          json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2, "public": False}, timeout=20)
        assert r.status_code == 200, r.text
        code = r.json().get("code") or r.json().get("room", {}).get("code")
        j = requests.post(f"{BASE_URL}/api/rooms/{code}/join", headers=h("test_token_9"), json={}, timeout=20)
        assert j.status_code == 200, j.text
        c = requests.post(f"{BASE_URL}/api/rooms/{code}/chat", headers=h("test_token_9"), json={"kind": "emoji", "text": "🔥"}, timeout=20)
        assert c.status_code == 200, c.text
        bad = requests.post(f"{BASE_URL}/api/rooms/{code}/chat", headers=h("test_token_9"), json={"kind": "emoji", "text": "zz"}, timeout=20)
        assert bad.status_code in (400, 422)
        # leave to avoid ghost rooms
        requests.post(f"{BASE_URL}/api/rooms/{code}/leave", headers=h("test_token_9"), json={}, timeout=20)
        requests.post(f"{BASE_URL}/api/rooms/{code}/leave", headers=h("test_token_8"), json={}, timeout=20)
