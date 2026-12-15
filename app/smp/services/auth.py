from __future__ import annotations

import hmac
import re
import secrets
import time
from collections.abc import Callable
from functools import wraps
from typing import Any

from flask import Flask, abort, current_app, g, redirect, request, session, url_for
from flask.typing import ResponseReturnValue
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, joinedload
from werkzeug.security import generate_password_hash

from smp.config import is_development
from smp.models import ProjectSettings, Role, User

SESSION_MAX_AGE_SECONDS = 12 * 60 * 60
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
OPEN_ENDPOINTS = frozenset({"static", "health"})
SETUP_ENDPOINTS = frozenset({"web.setup_form", "web.setup_submit"})


class SetupClosedError(Exception):
    pass


def engine() -> Engine:
    return current_app.extensions["smp_engine"]


def password_required() -> bool:
    """`False` hanya saat SMP_PHASE=development (login tanpa kata sandi)."""
    return not is_development()


def has_users(eng: Engine) -> bool:
    with Session(eng) as s:
        return s.scalar(select(User.id).limit(1)) is not None


def validate_setup(name: str, email: str, password: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not name.strip() or len(name.strip()) > 120:
        errors["project_name"] = "Nama proyek wajib diisi, maksimal 120 karakter."
    if not EMAIL_PATTERN.match(email.strip()):
        errors["email"] = "Alamat surel tidak valid."
    if len(password) < 8:
        errors["password"] = "Kata sandi minimal 8 karakter."
    return errors


def create_first_admin(eng: Engine, name: str, email: str, password: str) -> None:
    with Session(eng) as s:
        if s.scalar(select(User.id).limit(1)) is not None:
            raise SetupClosedError
        admin = s.scalar(select(Role).where(Role.name == "ADMIN"))
        if admin is None:
            raise RuntimeError("peran ADMIN belum ada; jalankan migrasi")
        s.merge(
            ProjectSettings(
                id=1,
                name=name.strip(),
                default_start_date=None,
                is_baseline_locked=0,
            )
        )
        s.add(
            User(
                email=email.strip().lower(),
                password_hash=generate_password_hash(password),
                role_id=admin.id,
                is_active=1,
            )
        )
        s.commit()


def csrf_token() -> str:
    token = session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf"] = token
    return token


def verify_csrf() -> None:
    expected = session.get("csrf")
    sent = request.form.get("csrf_token", "")
    if not expected or not hmac.compare_digest(
        sent.encode("utf-8"), expected.encode("utf-8")
    ):
        abort(400)


def current_user() -> User | None:
    user_id = session.get("user_id")
    if user_id is None:
        return None
    if time.time() - float(session.get("auth_at", 0)) > SESSION_MAX_AGE_SECONDS:
        session.clear()
        return None
    with Session(engine(), expire_on_commit=False) as s:
        user = s.scalar(
            select(User).options(joinedload(User.role)).where(User.id == user_id)
        )
    if user is None or user.is_active != 1:
        session.clear()
        return None
    return user


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(view)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = current_user()
        if user is None:
            return redirect(
                url_for("web.login_form", next=request.full_path.rstrip("?"))
            )
        g.user = user
        return view(*args, **kwargs)

    return wrapper


def role_required(role_name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(view: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if g.user.role.name != role_name:
                abort(403)
            return view(*args, **kwargs)

        return login_required(wrapper)

    return decorator


def install_auth(app: Flask) -> None:
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def first_run_gate() -> ResponseReturnValue | None:
        endpoint = request.endpoint
        if endpoint is None or endpoint in OPEN_ENDPOINTS:
            return None
        if has_users(engine()):
            if endpoint in SETUP_ENDPOINTS:
                abort(404)
            return None
        if endpoint not in SETUP_ENDPOINTS:
            return redirect(url_for("web.setup_form"))
        return None
