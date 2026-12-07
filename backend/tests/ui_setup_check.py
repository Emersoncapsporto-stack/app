"""Creates live TEST_ truco + poker tournament rooms for UI checks; prints room codes."""
import requests
from dotenv import dotenv_values

API = dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}
H["p"] = {"Authorization": "Bearer test_token_promoter"}


def r(m, path, i, **kw):
    res = getattr(requests, m)(API + path, headers=H[i], timeout=20, **kw)
    return res.status_code, res.json()


out = {}
for game, n, extra in (("truco", 2, {"variant": "paulista", "team_size": 1}),
                       ("poker", 3, {"variant": "holdem", "starting_stack": 400, "big_blind": 20, "hands_per_level": 5})):
    c, t = r("post", "/tournaments", "p", json={"name": f"TEST_ui_{game}", "game": game, "max_players": n,
                                                 "entry_fee": 0, "prize_split": [100], **extra})
    assert c == 200, t
    for i in range(1, n + 1):
        r("post", f"/tournaments/{t['tid']}/register", i)
    c, t = r("post", f"/tournaments/{t['tid']}/start", "p")
    code = t.get("room_code") or next((m["room"] for m in t["bracket"][0] if m.get("room")), None)
    out[game] = (t["tid"], code)
print(out)
