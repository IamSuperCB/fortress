"""The `home` commands: what the hubs of the profile given by `-p` have, and switching and moving
it."""

from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb import paths
from iamsupercb.clikit import cli_errors, fail
from iamsupercb.errors import CoreError
from iamsupercb.home.model import Speed

if TYPE_CHECKING:  # loading the hubs loads Pydantic, which building the commands must not
    from iamsupercb.home.hubs import Hub
    from iamsupercb.home.model import Fan, Light, Overview, Room, Scene, Shade, Zone

#: A room, zone, light, fan, shade or scene, and the hub that has it.
type Found[Target] = list[tuple["Hub", Target]]

_Vendor = Annotated[
    str | None,
    typer.Option(
        "--vendor", help="Only this vendor's hub, such as lutron: where two share a name."
    ),
]
_InRoom = Annotated[
    str | None, typer.Option("--room", help="Which room's, where several share the name.")
]
_InZone = Annotated[
    str | None, typer.Option("--zone", help="Which zone's, where several share the name.")
]


def _vendors(vendor: str | None) -> list[str]:
    """The profile's hub vendors, or the one asked for, or a line that says how to switch one on."""
    from iamsupercb.home.hubs import hub_vendors

    names = hub_vendors()
    if not names:
        fail(
            "no home vendor is switched on for this profile: "
            f'`{paths.app_name()} config set vendors --json \'{{"enabled": ["philips"]}}\'`, '
            "with any other vendor it has in the list"
        )
    if vendor is not None and vendor not in names:
        fail(f"no home vendor named {vendor!r} is switched on here: they are {', '.join(names)}")
    return [name for name in names if vendor in (None, name)]


def _asked(vendor: str | None = None) -> tuple[list[tuple["Hub", "Overview"]], bool]:
    """What each hub has, and whether any was left out: one that is off, not paired or set up
    wrongly is said so and does not hide the others. None that answers ends the command."""
    from iamsupercb.home.hubs import HUBS

    answered, away = [], []
    for name in _vendors(vendor):
        try:
            hub = HUBS[name](None)
            answered.append((hub, hub.overview()))
        except CoreError as error:
            away.append(" ".join(str(error).split()))
    if not answered:
        fail("; ".join(away))
    for problem in away:
        typer.echo(f"left out: {problem}", err=True)
    return answered, bool(away)


def _only[Target: "Room | Zone | Light | Fan | Shade | Scene"](
    found: Found[Target], kind: str, name: str, narrow: str = ""
) -> tuple["Hub", Target]:
    """The one that has a name. `narrow` is an option that could still tell two apart."""
    named = [(hub, each) for hub, each in found if each.name.casefold() == name.casefold()]
    if not named:
        fail(f"there is no {kind} named {name!r}: see `home show`")
    if len(named) > 1:
        ways = [narrow] if narrow else []
        if len({hub.vendor for hub, _ in named}) > 1:
            ways.append("--vendor")
        apart = f"say which with {' or '.join(ways)}, or " if ways else ""
        fail(
            f"several {kind}s are named {name!r}: {apart}give them names of their own in the "
            "hub's app"
        )
    return named[0]


def _of_name[Group: "Room | Zone"](found: Found[Group], kind: str, name: str) -> Found[Group]:
    """The rooms or zones that have a name: each hub may have one."""
    named = [(hub, each) for hub, each in found if each.name.casefold() == name.casefold()]
    if not named:
        fail(f"there is no {kind} named {name!r}: see `home show`")
    return named


def _moved(
    kind: str, name: str, room: str | None, vendor: str | None
) -> tuple["Hub", "Fan | Shade"]:
    """The fan or shade that has a name, in the room given if one is."""
    rooms, loose = [], []
    for hub, found in _asked(vendor)[0]:
        rooms += [(hub, each) for each in found.rooms]
        loose += [(hub, each) for each in getattr(found, f"other_{kind}s")]
    if room is not None:
        rooms, loose = _of_name(rooms, "room", room), []
    held = [(hub, each) for hub, inside in rooms for each in getattr(inside, f"{kind}s")]
    return _only(loose + held, kind, name, "" if room else "--room")


def _opening(position: int | None) -> str:
    """How far open a shade is, in words."""
    if position is None:
        return "position not told"
    return {0: "closed", 100: "open"}.get(position, f"{position}% open")


def _how_far(said: str) -> int | None:
    """How far open a shade is to be, or None to stop it."""
    words = {"open": 100, "close": 0, "stop": None}
    if said.lower() in words:
        return words[said.lower()]
    if len(said) <= 3 and said.isascii() and said.isdigit() and int(said) <= 100:
        return int(said)
    fail("say open, close, stop, or how far open from 0 to 100")


def _others(fans: list["Fan"], shades: list["Shade"]) -> None:
    for fan in fans:
        typer.echo(f"    {fan.name}  fan {fan.speed or 'speed not told'}")
    for shade in shades:
        typer.echo(f"    {shade.name}  shade {_opening(shade.position)}")


def _state(on: bool, brightness: int | None) -> str:
    if not on:
        return "off"
    return "on" if brightness is None else f"on {brightness}%"


def show() -> None:
    """Show the rooms, what is in them, what is in no room, and the zones."""
    with cli_errors():
        answered, left_out = _asked()
        for hub, found in answered:
            typer.echo(hub.name)
            for room in found.rooms:
                # A room is on or off by its lights, so one with none is neither.
                state = f"  {_state(room.on, room.brightness)}" if room.lights else ""
                typer.echo(f"  {room.name}{state}")
                for light in room.lights:
                    typer.echo(f"    {light.name}  {_state(light.on, light.brightness)}")
                _others(room.fans, room.shades)
                if room.scenes:
                    typer.echo(f"    scenes: {', '.join(scene.name for scene in room.scenes)}")
            if found.other_lights or found.other_fans or found.other_shades:
                typer.echo("  in no room")
                for light in found.other_lights:
                    typer.echo(f"    {light.name}  {_state(light.on, light.brightness)}")
                _others(found.other_fans, found.other_shades)
            for zone in found.zones:
                state = f"  {_state(zone.on, zone.brightness)}" if zone.lights else ""
                typer.echo(f"  zone {zone.name}{state}")
                # How each is, is said with its room.
                if zone.lights:
                    typer.echo(f"    lights: {', '.join(light.name for light in zone.lights)}")
                if zone.scenes:
                    typer.echo(f"    scenes: {', '.join(scene.name for scene in zone.scenes)}")
            if found.scenes:
                named = ", ".join(scene.name for scene in found.scenes)
                typer.echo(f"  scenes of the whole home: {named}")
    # Not all of the home was shown.
    if left_out:
        raise typer.Exit(1)


def set_state(
    room: Annotated[
        str | None,
        typer.Option("--room", help="Every light of this room, or which room's --light."),
    ] = None,
    zone: Annotated[
        str | None,
        typer.Option("--zone", help="Every light of this zone, or which zone's --light."),
    ] = None,
    light: Annotated[str | None, typer.Option("--light", help="This light.")] = None,
    on: Annotated[bool | None, typer.Option("--on/--off")] = None,
    brightness: Annotated[
        int | None, typer.Option("--brightness", help="1 to 100 percent; switches on.")
    ] = None,
    vendor: _Vendor = None,
) -> None:
    """Switch or dim a room, a zone or a light, named as `show` names it."""
    from iamsupercb.home.hubs import wanted

    if room is None and zone is None and light is None:
        fail("give --room, --zone or --light")
    if room is not None and zone is not None:
        fail("give --room or --zone, not both")
    with cli_errors():
        change = wanted(on, brightness)
        rooms, zones, lights = [], [], []
        for hub, found in _asked(vendor)[0]:
            rooms += [(hub, each) for each in found.rooms]
            zones += [(hub, each) for each in found.zones]
            lights += [(hub, each) for each in found.other_lights]
            lights += [(hub, each) for inside in found.rooms for each in inside.lights]
        kind, name, groups = ("zone", zone, zones) if zone is not None else ("room", room, rooms)
        if light is not None:
            if name is not None:
                # Once each: two zones of one name can share a light.
                lights = list(
                    {
                        (hub.vendor, each.id): (hub, each)
                        for hub, inside in _of_name(groups, kind, name)
                        for each in inside.lights
                    }.values()
                )
            hub, target = _only(lights, "light", light, "" if name is not None else "--room")
            hub.switch_light(target.id, *change)
        else:
            # Of two with the name, the one with lights is meant.
            named = _of_name(groups, kind, name or "")
            lit = [(hub, each) for hub, each in named if each.lights]
            hub, target = _only(lit or named, kind, name or "")
            switch = hub.switch_zone if kind == "zone" else hub.switch_room
            switch(target.id, *change)
    typer.echo(f"{target.name}: {_state(change[0] is not False, change[1])}")


def scene(
    name: Annotated[str, typer.Argument(help="The scene, as `show` names it.")],
    room: _InRoom = None,
    vendor: _Vendor = None,
    zone: _InZone = None,
) -> None:
    """Set lights as a scene saved them: a room's scene, a zone's, or one of the whole home."""
    if room is not None and zone is not None:
        fail("give --room or --zone, not both")
    with cli_errors():
        rooms, zones, scenes = [], [], []
        for hub, found in _asked(vendor)[0]:
            rooms += [(hub, each) for each in found.rooms]
            zones += [(hub, each) for each in found.zones]
            scenes += [(hub, each) for each in found.scenes]
        # One of the whole home is in no room and no zone.
        if room is not None:
            rooms, zones, scenes = _of_name(rooms, "room", room), [], []
        elif zone is not None:
            rooms, zones, scenes = [], _of_name(zones, "zone", zone), []
        of_rooms = [(hub, each) for hub, inside in rooms for each in inside.scenes]
        of_zones = [(hub, each) for hub, inside in zones for each in inside.scenes]
        # The options that could still tell two of the name apart.
        narrow = ""
        if room is None and zone is None:
            narrow = " or ".join(
                option
                for option, held in (("--room", of_rooms), ("--zone", of_zones))
                if any(each.name.casefold() == name.casefold() for _, each in held)
            )
        hub, target = _only(scenes + of_rooms + of_zones, "scene", name, narrow)
        hub.recall_scene(target.id)
    typer.echo(f"{target.name}: recalled")


def fan(
    name: Annotated[str, typer.Argument(help="The fan, as `show` names it.")],
    speed: Annotated[Speed, typer.Argument(help="How fast it is to turn.")],
    room: _InRoom = None,
    vendor: _Vendor = None,
) -> None:
    """Set how fast a fan turns, or turn it off."""
    with cli_errors():
        hub, target = _moved("fan", name, room, vendor)
        hub.set_fan(target.id, speed)
    typer.echo(f"{target.name}: {speed}")


def shade(
    name: Annotated[str, typer.Argument(help="The shade, as `show` names it.")],
    to: Annotated[
        str,
        typer.Argument(metavar="open|close|stop|0-100", help="A number is how far open, percent."),
    ],
    room: _InRoom = None,
    vendor: _Vendor = None,
) -> None:
    """Open, close, move or stop a shade."""
    position = _how_far(to)
    with cli_errors():
        hub, target = _moved("shade", name, room, vendor)
        if position is None:
            hub.stop_shade(target.id)
        else:
            hub.set_shade(target.id, position)
    typer.echo(f"{target.name}: {'stopped' if position is None else _opening(position)}")


def home_commands() -> typer.Typer:
    """The `home` group."""
    group = typer.Typer(
        no_args_is_help=True,
        help="Home Automation: rooms, zones, lights, fans, shades and scenes of the profile.",
    )
    group.command()(show)
    group.command("set")(set_state)
    group.command()(scene)
    group.command()(fan)
    group.command()(shade)
    return group
