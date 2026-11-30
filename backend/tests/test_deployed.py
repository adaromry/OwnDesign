"""Smoke and journey tests against a deployed environment (Railway dev or production).

    DEPLOYED_SITE=https://<frontend-domain> DEPLOYED_API=https://<backend-domain> uv run pytest tests/test_deployed.py

Skipped unless both variables are set. Test users are created in the Supabase project from backend/.env,
which the deployed environments share, and are removed by the `make_user` fixture afterwards.
"""

import os

import httpx
import pytest

from tests.conftest import needs_supabase, unique_email

SITE = os.getenv("DEPLOYED_SITE", "").rstrip("/")
API = os.getenv("DEPLOYED_API", "").rstrip("/")

pytestmark = pytest.mark.skipif(not (SITE and API), reason="DEPLOYED_SITE and DEPLOYED_API are not set")


@pytest.fixture(scope="module")
def http():
    with httpx.Client(base_url=API, timeout=30) as client:
        yield client


def test_health(http):
    response = http.get("/health")
    assert response.status_code == 200
    assert response.json() == {"success": True, "data": {"status": "ok"}, "error": None}


def test_unknown_path_uses_the_envelope(http):
    response = http.get("/v1/no-such-route")
    assert response.status_code == 404
    assert response.json()["success"] is False


def test_cors_allows_the_frontend_origin_only(http):
    def preflight(origin: str) -> httpx.Response:
        return http.options(
            "/v1/catalog",
            headers={"Origin": origin, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"},
        )

    allowed = preflight(SITE)
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == SITE

    refused = preflight("https://evil.example.com")
    assert refused.headers.get("access-control-allow-origin") is None


def test_oversized_body_is_refused_through_the_proxy(http):
    response = http.post("/v1/studios", content=b"x" * 2_100_000, headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_frontend_serves_a_config_built_from_its_variables_without_secrets():
    # frontend/Caddyfile answers /js/config.js from API_URL, SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY.
    response = httpx.get(f"{SITE}/js/config.js", timeout=30)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers.get("cache-control") == "no-store"
    text = response.text
    assert f'apiUrl: "{API}"' in text
    assert 'supabaseUrl: "https://' in text
    assert 'supabasePublishableKey: ""' not in text  # an unset variable would become an empty string
    assert "sb_secret_" not in text and "service_role" not in text


def test_frontend_hides_dotfiles_and_sends_security_headers():
    assert httpx.get(f"{SITE}/.env", timeout=30).status_code == 404
    headers = httpx.get(f"{SITE}/", timeout=30).headers
    assert headers.get("x-frame-options") == "DENY"
    assert headers.get("x-content-type-options") == "nosniff"
    assert "server" not in headers or "caddy" not in headers["server"].lower()


def test_pages_load_without_console_or_csp_errors(page):
    errors = []
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    for path in ("/", "/auth.html", "/entry.html", "/studio.html"):
        page.goto(f"{SITE}{path}")
        page.wait_for_load_state("networkidle")
    assert errors == []


@needs_supabase
def test_guest_registers_and_saves_on_the_deployed_site(page, make_user):
    designer = make_user("deployed-designer")
    with httpx.Client(base_url=API, timeout=30, headers=designer.headers) as client:
        studio = client.post("/v1/studios", json={"name": "Deployed Studio"}).json()["data"]
    walls = page.locator("#canvas [data-kind=walls]")

    page.goto(f"{SITE}/entry.html?studio={studio['slug']}")
    page.get_by_role("heading", name="Plan your home with Deployed Studio.").wait_for()
    page.get_by_role("link", name="Start designing").click()
    page.get_by_label("Project name").fill("Deployed Flat")
    page.get_by_role("button", name="Generate 2D canvas").click()
    page.wait_for_url("**/editor.html")
    walls.first.wait_for(state="attached")

    page.locator("#save").click()
    page.get_by_role("link", name="Create account").click()
    page.get_by_label("Email").fill(unique_email("deployed-client"))
    page.get_by_label("Password").fill("e2e-Password-123")
    page.get_by_role("button", name="Create account").click()
    page.get_by_label("Version note (optional)").fill("from the cloud")
    page.keyboard.press("Enter")
    page.wait_for_url("**/editor.html?project=*")
    page.get_by_text("Saved · v1").wait_for()

    page.reload()
    walls.first.wait_for(state="attached")
    assert walls.count() == 8
    assert page.locator(".version").count() == 1
