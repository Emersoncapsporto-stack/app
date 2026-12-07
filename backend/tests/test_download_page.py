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


def test_baixar_em_breve_when_env_empty():
    t = _get().text
    # env ANDROID_DOWNLOAD_URL / IOS_DOWNLOAD_URL not configured in preview -> both disabled
    assert t.count("Em breve") == 2
    assert 'class="btn off"' in t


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
    assert "Baixar para Android" in r.text and r.text.count("Em breve") == 2
