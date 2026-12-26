# solitude

The single-user app. It has the same commands as `multitude` and keeps its own data.

Run these from `python/`:

```bash
uv run solitude status            # the operating system and account
uv run solitude paths             # where the data is
uv run solitude overview          # folders and document names, as JSON
uv run solitude profile list      # also: current, create, clone, delete, reset
uv run solitude config list       # the profile's documents; also: show NAME, set NAME
uv run solitude core config list  # the documents shared by every profile
```

`--profile NAME` (`-p`) goes before the command and picks the profile; `IAMSUPERCB_PROFILE` does the same.

```bash
uv run solitude profile create work
uv run solitude -p work config set example --json '{"host": "localhost"}'
uv run solitude -p work config show example
```

`config set` replaces the whole document. Use `--json-file FILE` for anything secret, since `--json` text stays in
your shell history. `show` hides secrets.

`profile delete` and `profile reset` ask first (`--yes` skips the question) and remove the profile's settings,
notes and DICOM archive. Neither acts on the profile in use.

`python -m solitude` works too.
