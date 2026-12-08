# Iter33 UI helper: post chat text/emoji to a room from tokens. Usage: python ui_iter33_chat.py CODE token_num:kind:text ...
import sys, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
code = sys.argv[1]
for spec in sys.argv[2:]:
    n, kind, text = spec.split(":", 2)
    r = requests.post(f"{B}/rooms/{code}/chat", headers={"Authorization": f"Bearer test_token_{n}"}, json={"kind": kind, "text": text}, timeout=10)
    print(n, r.status_code, r.text[:80])
