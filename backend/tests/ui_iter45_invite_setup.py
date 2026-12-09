# Iter45 helper: open lobby invites from a 1/2 truco room (host test_token_11) and a 1/2 poker room (host test_token_10).
# usage: python ui_iter45_invite_setup.py         -> writes /tmp/iter45_inv.json {truco, poker}
#        python ui_iter45_invite_setup.py fill    -> test_token_9 joins the truco room (table full)
#        python ui_iter45_invite_setup.py cleanup -> everybody leaves both rooms
import sys, json, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
TH, PH, J, V = "test_token_11", "test_token_10", "test_token_9", "test_token_12"
if len(sys.argv) > 1:
    d = json.load(open("/tmp/iter45_inv.json"))
    if sys.argv[1] == "fill":
        print("join", requests.post(f"{B}/rooms/{d['truco']}/join", headers=H(J), json={}, timeout=15).status_code)
    else:
        for t in (J, TH, PH):
            for c in (d["truco"], d["poker"]):
                requests.post(f"{B}/rooms/{c}/leave", headers=H(t), timeout=10)
        print("left")
    sys.exit(0)
for t in (TH, PH, J, V):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
print("gender viewer", requests.patch(f"{B}/me", headers=H(V), json={"gender": "m"}, timeout=10).status_code)
tc = requests.post(f"{B}/rooms", headers=H(TH), json={"game": "truco", "variant": "paulista", "stake": 5, "players": 2}, timeout=15).json()["code"]
pr = requests.post(f"{B}/rooms", headers=H(PH), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 2, "buy_in": 100}, timeout=15)
print("poker", pr.status_code, pr.text[:80])
pc = pr.json()["code"]
print("inv truco", requests.post(f"{B}/invites", headers=H(TH), json={"room_code": tc}, timeout=10).text[:80])
print("inv poker", requests.post(f"{B}/invites", headers=H(PH), json={"room_code": pc}, timeout=10).text[:80])
json.dump({"truco": tc, "poker": pc}, open("/tmp/iter45_inv.json", "w"))
print("feed", [(i["game"], i.get("variant"), i.get("players"), i.get("free"), i.get("stake")) for i in requests.get(f"{B}/invites/feed", headers=H(V), timeout=10).json()["invites"]])
