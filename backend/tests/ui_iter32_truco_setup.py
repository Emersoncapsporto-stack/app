# Iter32 UI helper: creates a 4p truco room (tokens 1-4) and a 2p truco room (tokens 5,6), prints codes + seat map.
# Usage: python ui_iter32_truco_setup.py   -> prints "R4 <code> <seat0token> <seat2token>" and "R2 <code>"
import requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}


def mk(toks, n):
    for t in toks:  # make sure nobody is stuck in an older room
        for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
            requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
    code = requests.post(f"{B}/rooms", headers=H(toks[0]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": n}, timeout=15).json()["code"]
    for t in toks[1:]:
        requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={}, timeout=15)
    print("start", requests.post(f"{B}/rooms/{code}/start", headers=H(toks[0]), timeout=15).status_code)
    seats = {requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()["my_seat"]: t for t in toks}
    return code, seats


c4, s4 = mk(["test_token_1", "test_token_2", "test_token_3", "test_token_4"], 4)
print("R4", c4, s4[0], s4[2], s4[1], flush=True)
c2, s2 = mk(["test_token_5", "test_token_6"], 2)
print("R2", c2, s2[0], s2[1], flush=True)
