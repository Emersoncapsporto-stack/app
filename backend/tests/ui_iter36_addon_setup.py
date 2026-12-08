"""UI setup iter36: poker tournament (users 3,4) driven to level 2 so the 1-minute add-on window opens."""
import json, sys, time
sys.path.insert(0, "/app/backend/tests")
from test_iter36_addon_window_slot_ctrl import B, H, elev, room, uid2i, requests
h = elev()
r = requests.post(f"{B}/tournaments", headers=h, json={
    "name": "TEST_addon_ui", "game": "poker", "variant": "holdem", "max_players": 2, "entry_fee": 0,
    "prize_split": [100], "starting_stack": 1000, "big_blind": 20, "hands_per_level": 2,
    "rebuy_enabled": True, "rebuy_fee": 0, "rebuy_stack": 1000, "rebuy_levels": 1, "max_rebuys": 2,
    "addon_enabled": True, "addon_fee": 0, "addon_stack": 500, "late_reg_levels": 1})
tid = r.json()["tid"]
for i in (3, 4):
    requests.post(f"{B}/tournaments/{tid}/register", headers=H[i])
wait = float(sys.argv[1]) if len(sys.argv) > 1 else 0
json.dump({"tid": tid}, open("/tmp/t36.json", "w"))
time.sleep(wait)  # give the browser time to open the detail page
code = requests.post(f"{B}/tournaments/{tid}/start", headers=h).json()["room_code"]
json.dump({"tid": tid, "code": code}, open("/tmp/t36.json", "w"))
for _ in range(80):
    v = room(code, 3); st = v["state"]; ti = v["tinfo"]
    if ti.get("addon_until"):
        break
    if st.get("phase") == "playing" and st.get("turn") is not None:
        who = uid2i(v["seats"][st["turn"]]["user_id"])
        requests.post(f"{B}/rooms/{code}/action", headers=H[who], json={"action": "fold"})
    time.sleep(0.5)
json.dump({"tid": tid, "code": code, "addon_until": ti.get("addon_until"), "level": ti.get("level")}, open("/tmp/t36.json", "w"))
print("ready", tid, code, ti.get("addon_until"))
