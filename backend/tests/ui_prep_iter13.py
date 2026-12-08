# UI prep iter13: create 2-player poker (t1 host, t2 joins, start) or truco 2p room; prints code. Usage: poker|truco|flop CODE
import sys, requests
B = [l.split("=", 1)[1].strip().strip('"') for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0].rstrip("/") + "/api"
def h(i): return {"Authorization": f"Bearer test_token_{i}"}
mode = sys.argv[1]
if mode in ("poker", "truco"):
    body = {"game": "poker", "variant": "holdem", "stake": 2, "players": 2, "buy_in": 40} if mode == "poker" else \
        {"game": "truco", "variant": "paulista", "stake": 1, "players": 2}
    r = requests.post(f"{B}/rooms", headers=h(1), json=body).json()
    code = r["code"]
    print("join", requests.post(f"{B}/rooms/{code}/join", headers=h(2), json={"buy_in": 40} if mode == "poker" else {}).status_code)
    print("start", requests.post(f"{B}/rooms/{code}/start", headers=h(1)).status_code)
    print("CODE", code)
elif mode == "flop":
    code = sys.argv[2]
    sm = {requests.get(f"{B}/rooms/{code}", headers=h(i)).json()["my_seat"]: i for i in (1, 2)}
    for _ in range(6):
        st = requests.get(f"{B}/rooms/{code}", headers=h(1)).json()["state"]
        if st.get("street") != "preflop":
            break
        who = sm[st["turn"]]
        me = requests.get(f"{B}/rooms/{code}", headers=h(who)).json()["state"]["me"]
        print(who, requests.post(f"{B}/rooms/{code}/action", headers=h(who), json={"action": "call" if me["to_call"] else "check"}).status_code)
    st = requests.get(f"{B}/rooms/{code}", headers=h(1)).json()["state"]
    print("street", st.get("street"), "turn seat", st.get("turn"), "seatmap", sm)
