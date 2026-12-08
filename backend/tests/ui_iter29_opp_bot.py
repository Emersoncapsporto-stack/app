# Iter29 UI helper: keeps test_token_8 alive at a poker table and auto check/calls. Usage: python ui_iter29_opp_bot.py CODE SECONDS
import sys, time, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0] + "/api"
H = {"Authorization": "Bearer test_token_8"}
code, dur = sys.argv[1], float(sys.argv[2])
end = time.time() + dur
while time.time() < end:
    try:
        v = requests.get(f"{B}/rooms/{code}", headers=H, timeout=10).json()
        st = v.get("state") or {}
        if st.get("phase") == "playing" and st.get("turn") == v.get("my_seat"):
            me = st.get("me") or {}
            a = "call" if me.get("to_call", 0) > 0 else "check"
            r = requests.post(f"{B}/rooms/{code}/action", headers=H, json={"action": a, "amount": 0}, timeout=10)
            print(time.strftime("%X"), "OPP", a, r.status_code, flush=True)
        print(time.strftime("%X"), "board", len(st.get("board") or []), st.get("phase"), st.get("runout"), flush=True)
    except Exception as e:
        print("ERR", e, flush=True)
    time.sleep(0.7)
