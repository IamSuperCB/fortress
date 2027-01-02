# home

**Home Automation**: the rooms, zones, lights, fans, shades and scenes of a profile's hubs, and switching and moving
them. What any home system has is here; what is one system's own is its [vendor's](../vendors/README.md). The vendors so
far are [Philips Hue](../vendors/README.md#philips-hue) and [Lutron Caséta](../vendors/README.md#lutron-caséta).

| Module | What it does |
| --- | --- |
| `model` | `Overview`, `Room`, `Zone`, `Light`, `Fan` and its `Speed`, `Shade`, `Scene` |
| `hubs` | `Hub`, what a vendor's system is asked through; which vendors have one; `wanted`, what a change may be |
| `errors` | `NotSetUpError`, `UnknownTargetError`, `UnusableChangeError`, all `HomeError` |
| `cli` | The `home` commands |

A profile has the hubs of the vendors it has switched on, as its `vendors` document lists them:

```bash
uv run solitude vendors philips hue pair --host 192.168.1.20    # then press the button on the bridge
uv run solitude vendors lutron caseta pair --host 192.168.1.30  # then press the button on the back of the hub
uv run solitude config set vendors --json '{"enabled": ["philips", "lutron"]}'  # keep any other vendor listed
```

## Command line

```bash
uv run solitude home show                                    # rooms, what is in them, and what is in no room
uv run solitude home set --room Kitchen --off                # the lights of a room
uv run solitude home set --light "Desk lamp" --brightness 40 # 1 to 100 percent; switches on
uv run solitude home set --room Office --light Ceiling --off # that room's, where several share the name
uv run solitude home set --zone Downstairs --off             # the lights of a zone, Hue's alone
uv run solitude home scene Relax --room Kitchen              # --room or --zone where several share the name
uv run solitude home set --room Kitchen --off --vendor lutron # where both systems have a Kitchen
uv run solitude home fan "Ceiling fan" low                   # off, low, medium, medium-high or high
uv run solitude home shade Blind 40                          # open, close, stop, or 0 (closed) to 100 (open)
uv run solitude home shade Blind stop --room "Living Room"
```

`-p NAME` before `home` picks the profile. Names are those the hub's own app gives, in any case. A name that two of a
kind share is refused. Say which with `--vendor` (`philips` or `lutron`) where they are in two systems, or with
`--room` for a light, a fan, a shade or a room's scene, or `--zone` for a light or a scene of a zone. Otherwise rename
one in the hub's app. Of two rooms or zones with one name, `set` means the one that has lights.

## Zones

A **zone** is a group of lights across rooms, such as Downstairs, made in the Hue app. It is switched, dimmed and has
scenes as a room does. Each of its lights stays in its room, or among those in no room, so a light can be in a room
and in several zones. `show` lists the zones after the rooms, with their lights by name. Only Hue has them.

A scene of a zone often has the name of a room's, as the Hue app gives the same names to both. `scene` then needs
`--room` or `--zone`.

A hub that is off, not paired or set up wrongly is left out, with a line that says why, and the others are still shown
and told. `show` then exits `1`. What only that hub has is not found; where both have a name, only the one that
answers is switched.

## Where the systems differ

| | Philips Hue | Lutron Caséta |
| --- | --- | --- |
| Scenes | each room's and zone's own | of the whole home |
| Zones | groups of lights across rooms | none |
| A room is switched | as one, by the bridge | one light at a time |
| A light switched on, with no brightness | as it was before | to 100%, unless it is on already |
| Fans and shades | none | those of each room, and those in no room |

For a Caséta room, which Lutron has no command for:

- Switching it **on** turns on its dimmers and wall switches that are off. It leaves **plug-in switches** alone, so a
  room switch never powers an appliance; a room with only those says so.
- Switching it **off** turns off every light in it, plug-ins too.
- Its **brightness** moves its dimmers alone, and is the average of those that are on.
- A room's switch and slider move **lights only**: never a fan, a shade or a contact closure. A room with no light,
  such as one with only a blind, has no switch.

A fan turns at off, low, medium, medium high or high. A shade is 0 (closed) to 100 (open) percent, as
pylutron-caseta has it, and can be stopped on its way. No real fan or shade has been tried yet.

## Over the web

Under `/api/profiles/{profile}/home`, for everyone signed in:

| Route | What it does |
| --- | --- |
| `GET` | `{"hubs": [...]}`: each hub's `vendor`, `name`, `problem`, `rooms`, `zones`, `scenes`, `other_lights`, `other_fans` and `other_shades` |
| `GET {vendor}` | that one hub. The others are not asked, so a slow one holds nothing up; `404` when the vendor is not switched on |
| `PUT {vendor}/rooms/{id}`, `PUT {vendor}/zones/{id}`, `PUT {vendor}/lights/{id}` | `{"on": bool, "brightness": 1..100}`, at least one of them; `204` |
| `POST {vendor}/scenes/{id}/recall` | recalls the scene; `204` |
| `PUT {vendor}/fans/{id}` | `{"speed": "off" \| "low" \| "medium" \| "medium-high" \| "high"}`; `204` |
| `PUT {vendor}/shades/{id}` | `{"position": 0..100}`, 0 closed and 100 open; `204` |
| `POST {vendor}/shades/{id}/stop` | stops the shade where it is; `204` |

A room holds `id`, `name`, `on`, `brightness`, `lights`, `fans`, `shades` and `scenes`; a zone `id`, `name`, `on`,
`brightness`, `lights` and `scenes`; a light `id`, `name`, `on` and `brightness`; a fan `id`, `name` and `speed`; a
shade `id`, `name` and `position`; a scene `id` and `name`. A hub's own `scenes` are those of the whole home. A
`brightness` of `null` means it can't be dimmed; a `speed` or a `position` of `null`, that the hub didn't tell it. No
hubs means no home vendor is switched on. A hub that can't be asked is still listed, with why in `problem` and no rooms.
So is one whose settings document does not fit, though asked on its own it answers `422`.

| A change answers | When |
| --- | --- |
| `404` | the vendor is not switched on, or the hub has nothing with that ID |
| `409` | the vendor is not set up, such as a bridge not yet paired |
| `422` | what is asked makes no sense, such as off with a brightness, or dimming a light that only switches |
| `502` | the hub can't be reached, would not do it, or is busy |

The server speaks to a hub one request at a time. At most 8 more wait for it, none longer than its `timeout`; one past
that is told the hub is busy, as a `problem` for a look and `502` for a change. This keeps a hub that stops answering
from holding every thread the server has.

A hub that answers slowly is given up on. A request to a Hue bridge has `timeout` seconds in all, retries included.
Each answer of a Caséta hub has `timeout` seconds, and a whole look or change, which asks many things, three times
that.

Everyone signed in may switch and move, not only the server's account. The server's log says who changed which ID; it
does not record the names of anything.

## In the web UI

**Home Automation**, under Core, shows the profile picked in the sidebar:

- **Home Automation** itself is an overview: the rooms of every system the profile has on, each with a switch and
  nothing else (none where the room has no light), a count of what is in no room, and under **Zones** a switch for each
  of Hue's zones. With no system on, it points at the pages below.
- **Philips Hue rooms**, under it, has a card for each room of the bridge, with a switch, a slider where it can be
  dimmed, its scenes and its lights, and a card for the lights in no room. Under **Zones** is a card of the same kind
  for each zone. A light of a zone is on its room's card too, and shows the same on both. With Hue off, the page gives
  the commands that set it up.
- **Lutron Caséta rooms** is the same for the Caséta hub, with the scenes of the whole home above its rooms. A fan is
  a list of speeds; a shade is Open, Stop, Close and a slider.

On all of them:

- A slider asks the hub when it is let go, not while it is dragged.
- Changes that could undo each other, such as a room or a zone, its lights and its scenes, are never on their way at
  once: they go in the order asked. So do a room and a zone that share a light. A scene of the whole home waits for all
  that was asked of its hub before it. Of what waits for one thing only the latest is sent, unless something that
  reaches it was asked for in between.
- **Stop** is sent at once, and a position still waiting to be sent is dropped. The server speaks to a hub one request
  at a time, so Stop can wait for the one under way.
- What you ask is shown at once, and taken back if it is refused, with why in that room's card.
- A page asks only the systems it shows, each on its own, every 5 seconds while it is seen, so what is changed
  elsewhere shows up. It waits for one answer before asking for the next, so a hub slow to answer is still heard.
- One look at a Caséta hub serves everyone who asks within 2 seconds of it. A change made here is looked at anew; one
  made at a wall switch, in Lutron's app or by the command line can show that much later.

## From Python

```python
from iamsupercb import paths
from iamsupercb.home.hubs import hub, wanted

paths.use_app("solitude")
found = hub("philips")  # or hub("philips", "work")
room = found.overview().rooms[0]
found.switch_room(room.id, *wanted(None, 40))  # these block until the hub has answered
```

## Another home system

Its package goes in [`vendors`](../vendors/README.md#adding-a-vendor), with a class that is a `Hub`, and one entry in
`HUBS` in `hubs.py`. For the web it needs one entry in `react/src/home/systems.ts`, which gives it a page and a place
in the overview; the pages draw any hub.
