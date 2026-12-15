from __future__ import annotations

import re
from pathlib import Path

import pytest
from flask.testing import FlaskClient

from smp import create_app

PASSWORD = "rahasia-panjang-1"
EMAIL = "admin@example.test"


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SMP_PHASE", "production")
    return tmp_path


def _csrf(html: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert m, "csrf token tidak ditemukan"
    return m.group(1)


def _client_with_csrf(client: FlaskClient, path: str) -> str:
    return _csrf(client.get(path).get_data(as_text=True))


def _setup_admin(client: FlaskClient) -> None:
    token = _client_with_csrf(client, "/setup")
    resp = client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": "Proyek Uji",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    assert resp.status_code == 302


def test_empty_db_redirects_to_setup(data_dir: Path) -> None:
    client = create_app().test_client()
    for path in ("/login", "/"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/setup")


def test_setup_creates_admin_then_404(data_dir: Path) -> None:
    client = create_app().test_client()
    _setup_admin(client)
    assert client.get("/setup").status_code == 404


def test_login_success_reaches_home(data_dir: Path) -> None:
    client = create_app().test_client()
    _setup_admin(client)
    token = _client_with_csrf(client, "/login")
    resp = client.post(
        "/login", data={"csrf_token": token, "email": EMAIL, "password": PASSWORD}
    )
    assert resp.status_code == 302
    assert client.get("/").status_code == 200


def test_wrong_password_is_generic_401(data_dir: Path) -> None:
    client = create_app().test_client()
    _setup_admin(client)
    token = _client_with_csrf(client, "/login")
    resp = client.post(
        "/login", data={"csrf_token": token, "email": EMAIL, "password": "salah-salah"}
    )
    assert resp.status_code == 401
    body = resp.get_data(as_text=True)
    assert "Email atau kata sandi salah" in body
    assert "salah-salah" not in body


def test_protected_route_without_session_redirects_to_login(data_dir: Path) -> None:
    client = create_app().test_client()
    _setup_admin(client)
    resp = client.get("/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_post_without_csrf_is_rejected(data_dir: Path) -> None:
    client = create_app().test_client()
    _setup_admin(client)
    resp = client.post("/login", data={"email": EMAIL, "password": PASSWORD})
    assert resp.status_code == 400


def test_cookie_is_httponly_and_samesite_lax(data_dir: Path) -> None:
    client = create_app().test_client()
    _setup_admin(client)
    token = _client_with_csrf(client, "/login")
    resp = client.post(
        "/login", data={"csrf_token": token, "email": EMAIL, "password": PASSWORD}
    )
    cookie = resp.headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


def test_short_password_rejected(data_dir: Path) -> None:
    client = create_app().test_client()
    token = _client_with_csrf(client, "/setup")
    resp = client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": "X",
            "email": EMAIL,
            "password": "pendek",
        },
    )
    assert resp.status_code == 400
    assert "minimal 8 karakter" in resp.get_data(as_text=True)


def test_session_lifetime_is_twelve_hours(data_dir: Path) -> None:
    app = create_app()
    assert app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() == 12 * 3600


def test_development_phase_skips_password(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMP_PHASE", "development")
    client = create_app().test_client()
    _setup_admin(client)
    token = _client_with_csrf(client, "/login")
    resp = client.post("/login", data={"csrf_token": token, "email": EMAIL})
    assert resp.status_code == 302
    assert client.get("/").status_code == 200


def test_production_phase_requires_password(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMP_PHASE", "production")
    client = create_app().test_client()
    _setup_admin(client)
    token = _client_with_csrf(client, "/login")
    resp = client.post("/login", data={"csrf_token": token, "email": EMAIL})
    assert resp.status_code == 400
    assert "Isi surel dan kata sandi" in resp.get_data(as_text=True)
