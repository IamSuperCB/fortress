# multitude

The multi-user app. Its commands are the same as [`solitude`](../solitude/README.md)'s, with `multitude` in
place of the name. It serves on port 8001, and its data, keys and tokens are kept apart from `solitude`'s.

Run these from `python/`:

```bash
uv run multitude paths
uv run multitude profile list
uv run multitude serve
```

Password sign-in is for the one account the server runs as, so several people need Microsoft sign-in, or keys for
programs.
