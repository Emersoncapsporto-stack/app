# Iter47 lobby regression helper: public truco 2p table by test_token_11 (stays seated + polling) + lobby invite.
# Viewer test_token_12 (not seated) should see it in 'Mesas livres' and in the invite banner.
# usage: python ui_iter47_lobby_setup.py SECONDS   (writes /tmp/iter47_lobby_code, leaves at the end)
import sys, time, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
T = "test_token_11"
for r in requests.get(f"{B}/rooms/mine", headers=H(T), timeout=10).json() or []:
    requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(T), timeout=10)
code = requests.post(f"{B}/rooms", headers=H(T), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2, "public": True}, timeout=15).json()["code"]
print("CODE", code, "invite", requests.post(f"{B}/invites", headers=H(T), json={"room_code": code}, timeout=10).text, flush=True)
open("/tmp/iter47_lobby_code", "w").write(code)
end = time.time() + float(sys.argv[1])
try:
    while time.time() < end:
        requests.get(f"{B}/rooms/{code}", headers=H(T), timeout=10); time.sleep(3)
finally:
    print("leave", requests.post(f"{B}/rooms/{code}/leave", headers=H(T), timeout=10).status_code, flush=True)
