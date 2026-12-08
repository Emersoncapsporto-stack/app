# UI prep iter13: drive truco room CODE to near game_over (team of user_test1 at 11 pts) by making t2 fold. Usage: CODE [target]
import sys, time, requests
B = [l.split("=", 1)[1].strip().strip('"') for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0].rstrip("/") + "/api"
def h(i): return {"Authorization": f"Bearer test_token_{i}"}
code = sys.argv[1]; target = int(sys.argv[2]) if len(sys.argv) > 2 else 11
seat = {i: requests.get(f"{B}/rooms/{code}", headers=h(i)).json()["my_seat"] for i in (1, 2)}
end = time.time() + 200
while time.time() < end:
    r = requests.get(f"{B}/rooms/{code}", headers=h(1)).json(); st = r["state"]
    if st["scores"][seat[1] % 2] >= target or st["phase"] == "game_over":
        break
    if st["phase"] != "playing":
        time.sleep(1); continue
    if st["turn"] == seat[2] and not st.get("pending"):
        requests.post(f"{B}/rooms/{code}/action", headers=h(2), json={"action": "fold"})
    elif st["turn"] == seat[1] and not st.get("pending"):
        c = st["my_hand"][0]
        requests.post(f"{B}/rooms/{code}/action", headers=h(1), json={"action": "play", "card": c})
    time.sleep(0.4)
st = requests.get(f"{B}/rooms/{code}", headers=h(1)).json()["state"]
print("phase", st["phase"], "scores", st["scores"], "t1 team", seat[1] % 2, "turn", st["turn"], "seats", seat)
