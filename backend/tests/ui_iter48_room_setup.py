# Iter48 helper: create + start a 2p truco (or poker) room between two test tokens; prints CODE.
# usage: python ui_iter48_room_setup.py truco|poker TOKEN_A TOKEN_B
import sys, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
game, A, Bt = sys.argv[1], sys.argv[2], sys.argv[3]
for t in (A, Bt):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        print("leave old", r.get("code"), requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), json={}, timeout=10).status_code)
body = {"game": game, "stake": 1, "players": 2, "public": False}
body["variant"] = "paulista" if game == "truco" else "holdem"
r = requests.post(f"{B}/rooms", headers=H(A), json=body, timeout=15)
print("create", r.status_code, r.text[:200])
code = r.json()["code"]
print("join", requests.post(f"{B}/rooms/{code}/join", headers=H(Bt), json={}, timeout=10).text[:150])
print("start", requests.post(f"{B}/rooms/{code}/start", headers=H(A), json={}, timeout=10).text[:150])
print("CODE", code)
