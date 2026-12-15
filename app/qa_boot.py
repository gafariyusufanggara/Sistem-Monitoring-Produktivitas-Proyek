from __future__ import annotations

import os
import secrets
import tempfile

if not os.environ.get("SMP_DATA_DIR"):
    os.environ["SMP_DATA_DIR"] = tempfile.mkdtemp(prefix="smp-qa-")

from smp import create_app
from smp.services.auth import create_first_admin, has_users


def make_app():
    app = create_app()
    eng = app.extensions["smp_engine"]
    if not has_users(eng):
        create_first_admin(
            eng, "Proyek QA", "qa-admin@example.test", secrets.token_urlsafe(24)
        )
    return app
