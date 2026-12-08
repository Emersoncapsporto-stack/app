# UI prep helper for iteration 12: show balances, my rooms; optionally leave all rooms
import sys, requests
B = "https://truco-poker--7x4izvxn.preview.emergentagent.com/api"
def h(t): return {"Authorization": f"Bearer {t}"}
for i in range(1, 5):
    t = f"test_token_{i}"
    me = requests.get(f"{B}/auth/me", headers=h(t)).json()
    rooms = requests.get(f"{B}/rooms/mine", headers=h(t))
    rj = rooms.json() if rooms.ok else rooms.text[:100]
    print(t, me.get("user_id"), me.get("name"), me.get("picture", "")[:30] if me.get("picture") else None, me.get("balance"), "rooms:", [r.get("code") + ":" + str(r.get("status")) for r in rj] if isinstance(rj, list) else rj)
    if len(sys.argv) > 1 and sys.argv[1] == "leave" and isinstance(rj, list):
        for r in rj:
            x = requests.post(f"{B}/rooms/{r['code']}/leave", headers=h(t), json={})
            print("  leave", r["code"], x.status_code, x.text[:80])
print("open:", requests.get(f"{B}/rooms/open", headers=h("test_token_1")).text[:300])
