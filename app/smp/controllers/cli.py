from __future__ import annotations

import click
from flask import Flask

from smp.services.auth import (
    SetupClosedError,
    create_first_admin,
    engine,
    validate_setup,
)


def register_cli(app: Flask) -> None:
    @app.cli.command("seed-admin")
    @click.option("--name", prompt="Nama proyek")
    @click.option("--email", prompt="Surel Admin")
    @click.option(
        "--password", prompt="Kata sandi", hide_input=True, confirmation_prompt=True
    )
    def seed_admin(name: str, email: str, password: str) -> None:
        errors = validate_setup(name, email, password)
        if errors:
            raise click.ClickException("; ".join(errors.values()))
        try:
            create_first_admin(engine(), name, email, password)
        except SetupClosedError as exc:
            raise click.ClickException(
                "akun sudah ada; seed-admin hanya untuk basis data kosong"
            ) from exc
        click.echo("akun Admin dibuat")

    @app.cli.command("seed-demo")
    def seed_demo_command() -> None:
        from sqlalchemy.orm import Session

        from smp.services.seed_demo import SeedSkipped, seed_demo

        with Session(engine()) as s:
            try:
                counts = seed_demo(s)
            except SeedSkipped as exc:
                raise click.ClickException(
                    "sudah ada area; seed-demo hanya untuk perencanaan kosong"
                ) from exc
        click.echo(
            f"data contoh dibuat: {counts['area']} area, "
            f"{counts['scope']} cakupan, {counts['item']} item"
        )
