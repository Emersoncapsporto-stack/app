# Iter28 helper: heads-up cash poker room (token_7 host, token_8 opponent), started. Usage: python ui_iter28_poker_setup.py [create|state CODE|act CODE TOKEN ACTION [AMT]|leave CODE]
import sys, json, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0] + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
A, O = "test_token_7", "test_token_8"
cmd = sys.argv[1]
if cmd == "create":
    r = requests.post(f"{B}/rooms", headers=H(A), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 2, "buy_in": 100}).json()
    code = r["code"]
    requests.post(f"{B}/rooms/{code}/join", headers=H(O), json={"buy_in": 100})
    v = requests.post(f"{B}/rooms/{code}/start", headers=H(A)).json()
    print(code, "turn", v["state"]["turn"], "my_seat(A)", v["my_seat"])
elif cmd == "state":
    v = requests.get(f"{B}/rooms/{sys.argv[2]}", headers=H(A)).json()
    print(json.dumps({"turn": v["state"].get("turn"), "phase": v["state"].get("phase"), "my_seat": v["my_seat"], "seats": [(s["stack"], s["buy_in"]) for s in v["seats"] if s]}))
elif cmd == "act":
    t = {"A": A, "O": O}[sys.argv[3]]
    r = requests.post(f"{B}/rooms/{sys.argv[2]}/action", headers=H(t), json={"action": sys.argv[4], "amount": int(sys.argv[5]) if len(sys.argv) > 5 else 0})
    print(r.status_code, r.text[:150])
elif cmd == "leave":
    for t in (A, O):
        print(requests.post(f"{B}/rooms/{sys.argv[2]}/leave", headers=H(t)).status_code)
