# Web build (exported Expo web) served by backend catch-all route — tested against local backend
# because the preview external root goes to Metro, not the backend.
import re
import pytest
import requests

LOCAL = "http://localhost:8001"


@pytest.fixture(scope="module")
def index_html():
    r = requests.get(f"{LOCAL}/", timeout=15)
    assert r.status_code == 200
    return r.text


# Root SPA
def test_root_serves_index(index_html):
    assert "<html" in index_html.lower()
    assert "_expo/static/js/web/" in index_html


def test_head_root():
    r = requests.head(f"{LOCAL}/", timeout=15)
    assert r.status_code == 200


# JS bundles
def test_js_bundles_200(index_html):
    srcs = re.findall(r'src="(/_expo/static/js/web/[^"]+)"', index_html)
    assert srcs
    for s in srcs:
        r = requests.get(f"{LOCAL}{s}", timeout=30)
        assert r.status_code == 200, s
        assert "javascript" in r.headers.get("content-type", "")
        assert len(r.content) > 1000


# Font assets referenced inside bundle
def test_font_assets_200(index_html):
    from pathlib import Path
    dist = Path(__file__).resolve().parents[1] / "web_dist"
    fonts = {"/" + str(p.relative_to(dist)) for p in dist.glob("assets/**/*.ttf")}
    assert fonts, "no font asset paths found in bundle"
    for f in list(fonts)[:6]:
        r = requests.get(f"{LOCAL}{f}", timeout=30)
        assert r.status_code == 200, f
        assert len(r.content) > 1000


# SPA fallback on deep paths
def test_deep_path_fallback(index_html):
    r = requests.get(f"{LOCAL}/room/ABC", timeout=15)
    assert r.status_code == 200
    assert "_expo/static/js/web/" in r.text
    assert "no-cache" in r.headers.get("cache-control", "")


def test_favicon():
    r = requests.get(f"{LOCAL}/favicon.ico", timeout=15)
    assert r.status_code == 200


# /api routes unaffected
def test_api_unknown_404_json():
    r = requests.get(f"{LOCAL}/api/nope", timeout=15)
    assert r.status_code == 404
    assert r.headers.get("content-type", "").startswith("application/json")
    assert r.json().get("detail")


def test_api_bare_404():
    r = requests.get(f"{LOCAL}/api", timeout=15)
    assert r.status_code == 404


def test_auth_me_401():
    r = requests.get(f"{LOCAL}/api/auth/me", timeout=15)
    assert r.status_code == 401


def test_auth_me_with_token():
    r = requests.get(f"{LOCAL}/api/auth/me", headers={"Authorization": "Bearer test_token_1"}, timeout=15)
    assert r.status_code == 200
    assert r.json().get("user_id") == "user_test1" or "user_test1" in r.text


def test_api_app_redirect():
    r = requests.get(f"{LOCAL}/api/app", allow_redirects=False, timeout=15)
    assert r.status_code == 302
    assert r.headers["location"] in ("/",) or r.headers["location"].startswith("http")


def test_api_baixar_200():
    r = requests.get(f"{LOCAL}/api/baixar", timeout=15)
    assert r.status_code == 200
    assert "text/html" in r.headers.get("content-type", "")


# Path traversal safety
@pytest.mark.parametrize("p", ["/..%2F..%2Fserver.py", "/%2e%2e/%2e%2e/backend/.env", "/_expo/..%2F..%2F.env",
                               "/..%2f.env"])
def test_path_traversal_safe(p):
    r = requests.get(f"{LOCAL}{p}", timeout=15)
    assert "MONGO_URL" not in r.text
    assert "FastAPI" not in r.text or "_expo" in r.text


# POST to SPA path not allowed
def test_post_root_405():
    r = requests.post(f"{LOCAL}/", timeout=15)
    assert r.status_code == 405
