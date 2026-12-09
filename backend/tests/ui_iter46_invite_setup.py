# Iter46 helper: lobby invites for banner copy checks (viewer test_token_12, not seated).
#   truco 1x1 stake 1 (host test_token_11) -> 'mesa de 1 ficha'
#   poker micro 0.02/0.05 (host test_token_10) -> expect 'blinds 0,02/0,05'
#   poker stake 5 (host test_token_9)          -> server blinds 2/5
# usage: python ui_iter46_invite_setup.py | cleanup      (writes /tmp/iter46_inv.json)
import sys, json, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
HOSTS = ["test_token_11", "test_token_10", "test_token_9"]
V = "test_token_12"
if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open("/tmp/iter46_inv.json"))
    for t, c in zip(HOSTS, d["codes"]):
        if c: print("leave", c, requests.post(f"{B}/rooms/{c}/leave", headers=H(t), timeout=10).status_code)
    sys.exit(0)
for t in HOSTS + [V]:
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
bodies = [{"game": "truco", "variant": "paulista", "stake": 1, "players": 2},
          {"game": "poker", "variant": "holdem", "stake": 1, "players": 2, "micro": "0.02/0.05", "buy_in": 2.5},
          {"game": "poker", "variant": "holdem", "stake": 5, "players": 2, "buy_in": 250}]
codes = []
for t, b in zip(HOSTS, bodies):
    r = requests.post(f"{B}/rooms", headers=H(t), json=b, timeout=15)
    c = r.json().get("code") if r.status_code == 200 else None
    print("room", b["game"], r.status_code, r.text[:100] if not c else c)
    codes.append(c)
    if c:
        print(" invite", requests.post(f"{B}/invites", headers=H(t), json={"room_code": c}, timeout=10).text[:80])
        st = requests.get(f"{B}/rooms/{c}", headers=H(t), timeout=10).json().get("state") or {}
        print(" server blinds", st.get("sb"), st.get("bb"))
json.dump({"codes": codes}, open("/tmp/iter46_inv.json", "w"))
print("feed", [(i["game"], i.get("stake"), i.get("cents"), i.get("free")) for i in requests.get(f"{B}/invites/feed", headers=H(V), timeout=10).json()["invites"]])
