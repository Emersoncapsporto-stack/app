# Iter41: player-card friends (POST /api/friends/by-id) + player_stats me/is_friend
import os
import pytest
import requests

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")).rstrip("/")
A, B = "test_token_5", "test_token_6"
A_ID, B_ID = "user_test5", "user_test6"


def h(t):
    return {"Authorization": f"Bearer {t}"}


def friend_ids(t):
    r = requests.get(f"{BASE_URL}/api/friends", headers=h(t), timeout=20)
    assert r.status_code == 200
    return [f["user_id"] for f in r.json()["friends"]]


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    requests.delete(f"{BASE_URL}/api/friends/{B_ID}", headers=h(A), timeout=20)
    yield
    requests.delete(f"{BASE_URL}/api/friends/{B_ID}", headers=h(A), timeout=20)
    assert B_ID not in friend_ids(A) and A_ID not in friend_ids(B)


# stats: me flag on own card
def test_stats_me_true():
    d = requests.get(f"{BASE_URL}/api/players/{A_ID}/stats", headers=h(A), timeout=20).json()
    assert d["me"] is True and d["is_friend"] is False
    for k in ("truco_games", "truco_wins", "poker_tables", "tournaments", "tournament_prizes"):
        assert isinstance(d[k], int)
    assert "balance" not in d and "email" not in d and "cpf" not in d


# stats: other player not friend
def test_stats_other_not_friend():
    d = requests.get(f"{BASE_URL}/api/players/{B_ID}/stats", headers=h(A), timeout=20).json()
    assert d["me"] is False and d["is_friend"] is False


def test_add_self_400():
    r = requests.post(f"{BASE_URL}/api/friends/by-id", json={"user_id": A_ID}, headers=h(A), timeout=20)
    assert r.status_code == 400


def test_add_unknown_404():
    r = requests.post(f"{BASE_URL}/api/friends/by-id", json={"user_id": "user_TEST_nope_xyz"}, headers=h(A), timeout=20)
    assert r.status_code == 404


def test_add_requires_auth():
    r = requests.post(f"{BASE_URL}/api/friends/by-id", json={"user_id": B_ID}, timeout=20)
    assert r.status_code in (401, 403)


def test_add_missing_body_422():
    r = requests.post(f"{BASE_URL}/api/friends/by-id", json={}, headers=h(A), timeout=20)
    assert r.status_code == 422


# add -> mutual, idempotent, stats is_friend
def test_add_mutual_and_idempotent():
    r = requests.post(f"{BASE_URL}/api/friends/by-id", json={"user_id": B_ID}, headers=h(A), timeout=20)
    assert r.status_code == 200
    d = r.json()
    assert d["user_id"] == B_ID and d["code"] == "TEST6" and "email" not in d
    r2 = requests.post(f"{BASE_URL}/api/friends/by-id", json={"user_id": B_ID}, headers=h(A), timeout=20)
    assert r2.status_code == 200
    assert friend_ids(A).count(B_ID) == 1
    assert friend_ids(B).count(A_ID) == 1
    s = requests.get(f"{BASE_URL}/api/players/{B_ID}/stats", headers=h(A), timeout=20).json()
    assert s["is_friend"] is True and s["me"] is False
    s2 = requests.get(f"{BASE_URL}/api/players/{A_ID}/stats", headers=h(B), timeout=20).json()
    assert s2["is_friend"] is True


def test_delete_removes_both():
    r = requests.delete(f"{BASE_URL}/api/friends/{B_ID}", headers=h(A), timeout=20)
    assert r.status_code == 200
    assert B_ID not in friend_ids(A)
    assert A_ID not in friend_ids(B)
    s = requests.get(f"{BASE_URL}/api/players/{B_ID}/stats", headers=h(A), timeout=20).json()
    assert s["is_friend"] is False
