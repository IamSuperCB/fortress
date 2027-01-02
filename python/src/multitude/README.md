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

## Notes

[As in `solitude`](../solitude/README.md#notes), except that a note in the core or a profile is **private** or
**shared**. A new one is private unless you say `--visibility shared`, and `notes visibility PATH shared` or
`private` changes it. Everyone signed in can read and change a shared note; only its creator can delete it or make
it private.

**Private notes are private in the web app only.** They are ordinary files of the account the server runs as, so
that account, and anyone who can use it, can read every user's private notes.

The command line is that account: it sees the same private notes as signing in with its password. A key or a
Microsoft user is someone else, with their own; a new key is a new user.

**Registered folders belong to the server's own account.** Over the web only that account, signed in with its
password, can list, read or change them; others get `403`. They have no private or shared notes.

## DICOM

[As in `solitude`](../solitude/README.md#dicom), except that the listener is the AE title `MULTITUDE` on port
11113. DICOM has no users, so over the web only the server's own account, signed in with its password, can see or
change the listener.

## Informatics

[As in `solitude`](../solitude/README.md#informatics). Over the web everyone signed in has worklists of their own and
shares the teaching files, but only the server's own account may search the archive and retrieve from it.

## Home Automation

[As in `solitude`](../solitude/README.md#home-automation). Over the web everyone signed in may see, switch and move
what a profile's hubs have. Pairing and changing a hub's settings are done on the command line, which is the server's
own account. The server's log says who changed which ID.

## Vendors

[As in `solitude`](../solitude/README.md#vendors). Over the web everyone signed in may use a vendor the profile has
on, but only the server's own account may launch as another PACS user than themselves.
[The rule](../iamsupercb/vendors/README.md#who-you-may-launch-as).

## Over the web

The server's settings, the folders and the documents can be read over the web only by the server's own account,
signed in with its password. Others get `403`. Everyone signed in can list the profiles, see which system the server
runs on, and read how a profile's Informatics archive and vendors are connected to: hosts, ports and titles, never a
key or a secret. Sectra's `unseal` needs no sign-in at all: see
[why](../iamsupercb/vendors/README.md#the-route-without-sign-in).
