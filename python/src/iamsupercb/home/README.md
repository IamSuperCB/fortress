# home

**Home Automation**: the rooms, lights, fans, shades and scenes of a profile's hubs, and switching and moving them. What
any home system has is here; what is one system's own is its [vendor's](../vendors/README.md). The vendors so far are
[Philips Hue](../vendors/README.md#philips-hue) and [Lutron Caséta](../vendors/README.md#lutron-caséta).

| Module | What it does |
| --- | --- |
| `model` | `Overview`, `Room`, `Light`, `Fan` and its `Speed`, `Shade`, `Scene` |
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
uv run solitude home scene Relax --room Kitchen              # --room only where several share the name
uv run solitude home set --room Kitchen --off --vendor lutron # where both systems have a Kitchen
uv run solitude home fan "Ceiling fan" low                   # off, low, medium, medium-high or high
uv run solitude home shade Blind 40                          # open, close, stop, or 0 (closed) to 100 (open)
uv run solitude home shade Blind stop --room "Living Room"
```

`-p NAME` before `home` picks the profile. Names are those the hub's own app gives, in any case. A name that two of a
kind share is refused. Say which with `--vendor` (`philips` or `lutron`) where they are in two systems, or with
`--room` for a fan, a shade or a room's scene. Otherwise rename one in the hub's app. Of two rooms with one name,
`set --room` means the one that has lights.

## Where the systems differ

| | Philips Hue | Lutron Caséta |
| --- | --- | --- |
| Scenes | each room's own | of the whole home |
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
| `GET` | `{"hubs": [...]}`: each hub's `vendor`, `name`, `problem`, `rooms`, `scenes`, `other_lights`, `other_fans` and `other_shades` |
| `GET {vendor}` | that one hub. The others are not asked, so a slow one holds nothing up; `404` when the vendor is not switched on |
| `PUT {vendor}/rooms/{id}`, `PUT {vendor}/lights/{id}` | `{"on": bool, "brightness": 1..100}`, at least one of them; `204` |
| `POST {vendor}/scenes/{id}/recall` | recalls the scene; `204` |
| `PUT {vendor}/fans/{id}` | `{"speed": "off" \| "low" \| "medium" \| "medium-high" \| "high"}`; `204` |
| `PUT {vendor}/shades/{id}` | `{"position": 0..100}`, 0 closed and 100 open; `204` |
| `POST {vendor}/shades/{id}/stop` | stops the shade where it is; `204` |

A room holds `id`, `name`, `on`, `brightness`, `lights`, `fans`, `shades` and `scenes`; a light `id`, `name`, `on` and
`brightness`; a fan `id`, `name` and `speed`; a shade `id`, `name` and `position`; a scene `id` and `name`. A hub's own
`scenes` are those of the whole home. A `brightness` of `null` means it can't be dimmed; a `speed` or a `position` of
`null`, that the hub didn't tell it. No hubs means no home vendor is switched on. A hub that can't be asked is still
listed, with why in `problem` and no rooms.

| A change answers | When |
| --- | --- |
| `404` | the vendor is not switched on, or the hub has nothing with that ID |
| `409` | the vendor is not set up, such as a bridge not yet paired |
| `422` | what is asked makes no sense, such as off with a brightness, or dimming a light that only switches |
| `502` | the hub can't be reached, or would not do it |

Everyone signed in may switch and move, not only the server's account. The server's log says who changed which ID; it
does not record the names of anything.

## In the web UI

**Home Automation**, under Core, shows the profile picked in the sidebar:

- **Home Automation** itself is an overview: the rooms of every system the profile has on, each with a switch and
  nothing else (none where the room has no light), and a count of what is in no room. With no system on, it points at
  the pages below.
- **Philips Hue rooms**, under it, has a card for each room of the bridge, with a switch, a slider where it can be
  dimmed, its scenes and its lights, and a card for the lights in no room. With Hue off, it gives the commands that
  set it up.
- **Lutron Caséta rooms** is the same for the Caséta hub, with the scenes of the whole home above its rooms. A fan is
  a list of speeds; a shade is Open, Stop, Close and a slider.

On all of them:

- A slider asks the hub when it is let go, not while it is dragged. Two changes to one thing are never on their way at
  once: what is asked meanwhile is sent after, and only the latest of it.
- **Stop** is sent at once, and a position still waiting to be sent is dropped. The server speaks to a hub one request
  at a time, so Stop can wait for the one under way.
- What you ask is shown at once, and taken back if it is refused, with why in that room's card.
- A page asks only the systems it shows, each on its own, every 5 seconds while it is seen, so what is changed
  elsewhere shows up. It waits for one answer before asking for the next, so a hub slow to answer is still heard.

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
