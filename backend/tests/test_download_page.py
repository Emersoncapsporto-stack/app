# Public download page (/api/baixar) used by share links
import os
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", os.environ.get("EXPO_BACKEND_URL", "")).rstrip("/")


def _get(headers=None):
    return requests.get(f"{BASE_URL}/api/baixar", headers=headers or {}, timeout=20)


def test_baixar_public_200_html():
    r = _get()
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")


def test_baixar_ptbr_content():
    t = _get().text
    assert 'lang="pt-BR"' in t
    assert "<h1>Truco/Poker</h1>" in t
    assert "Baixar para Android" in t and "Baixar para iPhone" in t
    assert "Expo Go" in t


AND_URL = 'href="https://play.google.com/store/apps/details?id=host.exp.exponent"'
IOS_URL = 'href="https://apps.apple.com/app/expo-go/id982107779"'


def test_baixar_expo_go_fallback_when_env_empty():
    t = _get().text
    # env ANDROID_DOWNLOAD_URL / IOS_DOWNLOAD_URL not configured in preview -> both link to Expo Go stores
    assert "Em breve" not in t
    assert 'class="btn off"' not in t
    assert t.count('<a class="btn"') == 2
    assert AND_URL in t and IOS_URL in t
    assert t.count("Instalar o Expo Go (grátis)") == 2
    assert "Como entrar no jogo" in t and "1." in t and "2." in t and "3." in t


def test_baixar_head_200():
    r = requests.head(f"{BASE_URL}/api/baixar", timeout=20)
    assert r.status_code == 200


def test_baixar_ignores_bad_auth():
    r = _get({"Authorization": "Bearer invalid_token"})
    assert r.status_code == 200


def test_auth_endpoints_still_protected():
    r = requests.get(f"{BASE_URL}/api/auth/me", timeout=20)
    assert r.status_code == 401


# Root route (published domain root) serves same download page — internal only, preview ingress routes / to Expo
def test_backend_root_serves_download_page():
    try:
        r = requests.get("http://localhost:8001/", timeout=10)
    except requests.RequestException:
        import pytest
        pytest.skip("backend not reachable on localhost")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert r.text == requests.get("http://localhost:8001/api/baixar", timeout=10).text
    assert "Baixar para Android" in r.text and "Em breve" not in r.text
    assert AND_URL in r.text and IOS_URL in r.text
    assert requests.head("http://localhost:8001/", timeout=10).status_code == 200


# Short share link /api/app -> 302 to ANDROID_DOWNLOAD_URL (if set) else /api/baixar
def test_app_shortlink_302_to_baixar():
    r = requests.get(f"{BASE_URL}/api/app", allow_redirects=False, timeout=20)
    assert r.status_code == 302
    assert r.headers["location"] == "/api/baixar"


def test_app_shortlink_follow_redirect_200_html():
    r = requests.get(f"{BASE_URL}/api/app", headers={"Authorization": "Bearer invalid"}, timeout=20)
    assert r.status_code == 200
    assert r.url.rstrip("/").endswith("/api/baixar")
    assert r.headers["content-type"].startswith("text/html")
    assert "Baixar para Android" in r.text


def test_app_shortlink_head_302():
    r = requests.head(f"{BASE_URL}/api/app", allow_redirects=False, timeout=20)
    assert r.status_code == 302
    assert r.headers["location"] == "/api/baixar"


def test_app_shortlink_uses_android_env(monkeypatch):
    import sys
    from dotenv import load_dotenv
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    from fastapi.testclient import TestClient
    import server
    apk = "https://example.com/TEST_truco.apk"
    monkeypatch.setenv("ANDROID_DOWNLOAD_URL", f"  {apk} ")
    c = TestClient(server.app)  # no context manager -> startup hooks not run
    r = c.get("/api/app", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == apk
    assert c.head("/api/app", follow_redirects=False).headers["location"] == apk
    monkeypatch.setenv("ANDROID_DOWNLOAD_URL", "   ")
    assert c.get("/api/app", follow_redirects=False).headers["location"] == "/api/baixar"


def test_share_ts_uses_shortlink():
    src = open("/app/frontend/src/share.ts").read()
    assert "EXPO_PUBLIC_BACKEND_URL}/api/app`" in src
    assert "/api/baixar" not in src
