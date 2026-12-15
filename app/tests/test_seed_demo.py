"""Uji penyemai data contoh Perencanaan (F06) di `seed_demo`."""

from __future__ import annotations

from pathlib import Path

import pytest
from flask import Flask
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp import create_app
from smp.models import DailyPlanBucket, FacilityArea, Scope, ScopeWorkItem
from smp.services.auth import create_first_admin
from smp.services.engine import WEIGHT_SCALE
from smp.services.seed_demo import SeedSkipped, seed_demo


@pytest.fixture()
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    application = create_app()
    create_first_admin(
        application.extensions["smp_engine"],
        "Proyek Uji",
        "admin@example.test",
        "rahasia-panjang-1",
    )
    return application


def test_seed_demo_fills_planning(app: Flask) -> None:
    with Session(app.extensions["smp_engine"]) as s:
        counts = seed_demo(s)
        assert counts == {"area": 2, "scope": 4, "item": 12}
        assert s.scalar(select(FacilityArea.id).limit(1)) is not None
        assert len(list(s.scalars(select(Scope)))) == 4
        items = list(s.scalars(select(ScopeWorkItem)))
        assert len(items) == 12
        # Mesin baseline menyeimbangkan bobot ke tepat 100%.
        assert sum(i.weight_percentage for i in items) == WEIGHT_SCALE
        assert s.scalar(select(DailyPlanBucket.id).limit(1)) is not None


def test_seed_demo_skips_when_areas_exist(app: Flask) -> None:
    with Session(app.extensions["smp_engine"]) as s:
        seed_demo(s)
    with Session(app.extensions["smp_engine"]) as s:
        with pytest.raises(SeedSkipped):
            seed_demo(s)
        assert len(list(s.scalars(select(FacilityArea)))) == 2
