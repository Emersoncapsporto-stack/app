"""Unit tests (no DB writes): truco settle remainder chip + tick_room double-pay guard (iteration 10)."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import server  # noqa: E402


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def patch(monkeypatch):
    paid = []

    async def fake_credit(uid, amt, kind, **kw):
        paid.append((uid, amt, kind))

    async def fake_pid():
        return "PROMOTER"

    monkeypatch.setattr(server, "credit", fake_credit)
    monkeypatch.setattr(server, "promoter_user_id", fake_pid)
    return paid


def room4(stake):
    seats = [{"user_id": f"u{i}"} for i in range(4)]
    return {"code": "TEST_X", "game": "truco", "status": "playing", "stake": stake, "max_players": 4,
            "seats": seats, "state": {"phase": "game_over", "winner_team": 0}}


# 4p stake 25 -> pot 100, rake 1, winners 50 + 49
def test_truco_4p_remainder_to_first_winner(monkeypatch):
    paid = patch(monkeypatch)
    room = room4(25)
    run(server.settle_truco(room))
    assert ("PROMOTER", 1, "rake") in paid
    wins = [p for p in paid if p[2] == "truco_win"]
    assert wins == [("u0", 50, "truco_win"), ("u2", 49, "truco_win")]
    assert sum(p[1] for p in paid) == 100
    assert room["status"] == "finished" and room["state"]["rake"] == 1


# settle is idempotent; tick_room returns True on game_over then never pays again
def test_tick_room_persist_and_no_double_pay(monkeypatch):
    paid = patch(monkeypatch)
    monkeypatch.setattr(server.truco, "tick", lambda st: False)
    room = room4(50)
    assert run(server.tick_room(room)) is True
    n = len(paid)
    assert room["status"] == "finished"
    assert run(server.tick_room(room)) is False
    run(server.settle_truco(room))
    assert len(paid) == n
