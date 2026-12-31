"""The `vendors philips hue` commands. They use the settings of the profile given by `-p`."""

from typing import Annotated

import typer

from iamsupercb.clikit import cli_errors, echo_json, fail


def show_settings() -> None:
    """Show the settings, with the application key hidden."""
    from iamsupercb import config
    from iamsupercb.vendors.philips.hue.settings import HueSettings

    with cli_errors():
        echo_json(config.redact_sensitive_values(HueSettings.load().model_dump()))


def status() -> None:
    """Ask the paired bridge whether it answers."""
    from iamsupercb.vendors.philips.hue.bridge import check_bridge
    from iamsupercb.vendors.philips.hue.settings import HueSettings

    with cli_errors():
        found = check_bridge(HueSettings.load())
    if not found.reachable:
        fail(f"[FAIL] {found.detail}")
    typer.echo(f"[PASS] {found.detail}")


def pair(
    host: Annotated[
        str | None, typer.Option("--host", help="The bridge's address, such as 192.168.1.20.")
    ] = None,
    port: Annotated[int | None, typer.Option("--port", help="443 unless you know better.")] = None,
    wait: Annotated[
        int, typer.Option("--wait", min=0, max=300, help="Seconds to wait for the button.")
    ] = 30,
) -> None:
    """Pair with a bridge: run this, then press the round button on the bridge.

    The key the bridge gives is kept in the profile's vendor_philips_hue settings, with the
    certificate it showed.
    """
    from iamsupercb.vendors.philips.hue import pairing

    with cli_errors():
        settings = pairing.asked_of(host, port)
        typer.echo(f"press the round button on the bridge now (waiting up to {wait} seconds)")
        paired = pairing.pair(settings, wait=wait)
    typer.echo(f"paired with the Hue bridge {paired.bridge_id}".rstrip())
    typer.echo(f"certificate sha256: {paired.certificate_sha256}")


def hue_commands() -> typer.Typer:
    """The `vendors philips hue` group."""
    group = typer.Typer(no_args_is_help=True, help="Hue: a bridge on your network.")
    group.command("settings")(show_settings)
    group.command()(status)
    group.command()(pair)
    return group
