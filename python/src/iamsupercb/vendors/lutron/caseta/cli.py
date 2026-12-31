"""The `vendors lutron caseta` commands. They use the settings of the profile given by `-p`."""

from typing import Annotated

import typer

from iamsupercb.clikit import cli_errors, echo_json, fail

#: What `devices` says Home Automation makes of each kind of device.
_AS = {
    "dimmer": "light that dims",
    "switch": "light",
    "outlet": "light, left alone when its room is switched on",
    "fan": "fan",
    "shade": "shade",
}


def show_settings() -> None:
    """Show the settings, with the private key hidden."""
    from iamsupercb import config
    from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

    with cli_errors():
        echo_json(config.redact_sensitive_values(CasetaSettings.load().model_dump()))


def status() -> None:
    """Ask the paired hub whether it answers."""
    from iamsupercb.vendors.lutron.caseta.bridge import check_hub
    from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

    with cli_errors():
        found = check_hub(CasetaSettings.load())
    if not found.reachable:
        fail(f"[FAIL] {found.detail}")
    typer.echo(f"[PASS] {found.detail}")


def pair(
    host: Annotated[
        str | None, typer.Option("--host", help="The hub's address, such as 192.168.1.30.")
    ] = None,
) -> None:
    """Pair with a Smart Hub: run this, then press the small black button on the back of the hub.

    The key made for this app, the certificate the hub signs for it and the hub's own authority
    are kept in the profile's vendor_lutron_caseta settings.
    """
    from iamsupercb.vendors.lutron.caseta import pairing
    from iamsupercb.vendors.lutron.caseta.bridge import check_hub

    def press() -> None:
        typer.echo("press the small black button on the back of the hub now (up to 3 minutes)")

    with cli_errors():
        paired = pairing.pair(pairing.asked_of(host), ready=press)
        typer.echo(f"paired with the Caséta hub at {paired.host}")
        found = check_hub(paired)
    if not found.reachable:
        fail(f"[FAIL] {found.detail}")
    typer.echo(f"[PASS] {found.detail}")


def devices(
    raw: Annotated[
        bool,
        typer.Option("--raw", help="Print the hub's answers as they came, to report a problem."),
    ] = False,
) -> None:
    """List every device the hub has by room, what Home Automation makes of each, and its scenes."""
    from iamsupercb.vendors.lutron.caseta import bridge
    from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

    with cli_errors():
        answers = bridge.survey(CasetaSettings.load())
    if raw:
        echo_json(answers)
        return
    found = bridge.inventory(answers)
    for room_id, room in [*found.rooms.items(), (None, "in no room")]:
        there = [device for device in found.devices if device.room_id == room_id]
        if there:
            typer.echo(room)
        for device in there:
            if not device.kind:
                shown = "not shown"
            elif not device.zone:
                shown = "not shown: it switches nothing"
            else:
                shown = f"{_AS[device.kind]}; {bridge.told(answers, device)}"
            typer.echo(f"  {device.name} ({device.type}): {shown}")
    scenes = ", ".join(scene.name for scene in found.scenes)
    typer.echo(f"scenes of the whole home: {scenes or 'none'}")


def caseta_commands() -> typer.Typer:
    """The `vendors lutron caseta` group."""
    group = typer.Typer(no_args_is_help=True, help="Caséta: a Smart Hub on your network.")
    group.command("settings")(show_settings)
    group.command()(status)
    group.command()(pair)
    group.command()(devices)
    return group
