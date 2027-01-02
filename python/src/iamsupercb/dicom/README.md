# dicom

DICOM: one archive per profile, lossless conversion, drawing, and asking and being asked over the network.

| Module | What it does |
| --- | --- |
| `repo` | The archive: two layouts, a query index, copying and moving between profiles, and browsing |
| `scu` | Asking other systems: echo, store, find, get and move |
| `scp` | The listener: its settings, AE titles, the requests it answers and a service that follows them |
| `receive` | Keeping an instance a peer sends, for both of the above |
| `transcode` | Converting between transfer syntaxes without losing anything |
| `contexts` | Which presentation contexts to ask a peer for |
| `render` | A frame as an image (needs the `imaging` extra) |
| `tls` | Server and client contexts, TLS 1.2 or later |
| `remote` | AE titles, allowed callers and destinations |
| `connection`, `connection_cli` | A profile's connection to another system, as informatics and Sectra keep one, without TLS: its settings, its C-ECHO (one at a time to each system), and their `settings` and `status` commands |
| `sop_classes`, `status`, `transfer_syntaxes` | The constants of the standard, and naming a transfer syntax |
| `errors` | What these modules raise, with messages that hold no patient data or path |
| `netlog` | Stops `pydicom` and `pynetdicom` from logging, as their messages can name a patient |
| `cli`, `archive_cli`, `filter_options`, `scp/cli`, `scp/ae_cli`, `scu/cli` | The `dicom` commands, described in the [app's README](../../solitude/README.md#dicom) |

`pydicom` and `pynetdicom` load only when something needs them.

## Use

```python
from pydicom import dcmread
from pydicom.dataset import Dataset

from iamsupercb import paths
from iamsupercb.dicom.repo.factory import archive_dir, open_repo
from iamsupercb.dicom.transcode import transcode

paths.use_app("solitude")
archive = open_repo(archive_dir())
archive.store(dcmread("scan.dcm"))

query = Dataset()
query.PatientName = "Doe*"
for header in archive.find(query):
    instance = archive.retrieve(header.SOPInstanceUID)
    transcode(instance, "1.2.840.10008.1.2.5")  # RLE Lossless
```

## The archive

Under a profile's `ephemeral/dicom/archive/`, readable by its owner only:

```text
<study>/<series>/<instance>.dcm   layout `hierarchical`, the default
<instance>.dcm                    layout `filesystem`
.iamsupercb-repo.json             which of the two this archive is
.iamsupercb-index.sqlite          a cache for queries and listing; holds patient names, IDs, accession numbers and descriptions
.lock
```

- The layout is recorded once. Asking for another one later changes nothing.
- A UID names a file only if it is digits separated by single dots, at most 64 characters. An instance with any
  other is refused.
- The files are the record. The index is brought up to date before each query, so files added or removed by hand
  are seen, and it can be deleted at any time. One added by hand is found by queries, but can only be retrieved or
  deleted if it is named `<instance>.dcm` after its SOP Instance UID: deleting a study or series that holds another
  counts it as failed.
- Storing an instance again replaces it, and moves it if its study or series changed.
- A study or series folder that is a link is not part of the archive: nothing in it is found, and a store into it is
  refused. The archive folder itself may be a link.
- A move keeps in the source an instance that was stored there again while it was being moved, and counts it as failed.
- A store into the archive of a profile that has been deleted is refused; it does not make the profile again.
- A file that can't be read is passed over with a warning. A folder that can't be read is an error, as an answer
  without it would look complete.

**Queries** match whole values. `*` and `?` are wildcards, several values separated by `\` are alternatives, and
case counts. Empty values and sequences aren't matched on. There are no date ranges.

With 10,000 instances on an SSD, a query naming a patient, study, series or instance took 0.2 s, one that has to
read every file 2.4 s, and the first query, which builds the index, 3.7 s (measured 2026-12-25).

To store, retrieve, delete or look for one instance, the `hierarchical` layout looks in every series folder, as
nothing records where each instance is. With 10,000 series that takes 40 to 100 ms an instance (measured
2026-12-27, with the folders already in the system's cache). A delete, copy or move of many looks through each
archive once for all of them, except that every instance stored still looks for itself: moving 100 took 0.4 s out of
an archive of 2,000 series, and 3 s into one (measured 2027-01-01).

## Conversion

Every transfer syntax can be stored as it is. Conversion makes only uncompressed little endian (implicit and
explicit) and RLE, and with the `imaging` extra JPEG-LS Lossless and JPEG 2000 Lossless. Lossy compression, big
endian and deflated are never made.

The listener does not accept Deflated, whatever `transfer_syntaxes` lists: what arrives in it is inflated without a
limit, so a few hundred kilobytes sent could take gigabytes of memory. A caller that offers nothing else is refused.
For the same reason `scu get`, `scu move`, searches and status checks don't ask for it, and a system that answers in
it unasked is hung up on. `scu store` still offers a deflated file the syntax it is in.

- Pixel values and the SOP Instance UID are kept. An instance that can't be converted that way is left as it was.
- The JPEG codecs keep only the `BitsStored` bits of each pixel. An instance that holds anything else in the other
  bits, such as an old-style overlay, is refused for them; RLE keeps every bit.
- What those codecs made is decoded and compared before it is accepted.
- Colours stay as they were (YBR is not turned into RGB). Colour planes are stored pixel by pixel.
- JPEG 2000 can't compress an image smaller than 32×32, and JPEG-LS can fail on a tiny noisy one.

## Asking other systems

The commands are in the [app's README](../../solitude/README.md#asking-other-systems). Their settings are the
profile's `dicom_scu` document, seeded once from `IAMSUPERCB_DICOM_SCU_<FIELD>`:

| Field | Default |
| --- | --- |
| `ae_title` | `SOLITUDE_SCU` or `MULTITUDE_SCU` |
| `default_remote_host`, `default_remote_port`, `default_remote_ae` | `localhost`, `104`, `REMOTE_SCP` |
| `timeout` | `30` seconds |
| `max_pdu_length` | `16382` (`0` is unlimited) |
| `transfer_syntaxes` | `[]` (every one) |
| `tls`, `tls_verify` | `false`, `true` |
| `tls_cafile`, `tls_certfile`, `tls_keyfile`, `tls_server_hostname` | empty |

With `tls`, the remote's certificate must name the host called, or `tls_server_hostname` if that is set.

`get` can ask for 120 kinds of storage, the network library's usual set, since one association has room for no
more than 128 contexts. An instance of another kind is counted as failed: use `move` for it.

## The listener

One port serves every **called AE title** of the core document `dicom_scp`, and each AE title is the archive of
one profile.

```json
{
  "enabled": true,
  "ae_titles": {
    "SOLITUDE": {
      "profile": "default",
      "allowed_callers": [{"ae_title": "CT1", "host": "10.0.0.0/24"}],
      "move_destinations": [{"ae_title": "WORKSTATION", "host": "10.0.0.7", "port": 11112}]
    }
  }
}
```

| Field | Default |
| --- | --- |
| `enabled` | `false` |
| `host`, `port` | `127.0.0.1`, `11112` (`solitude`) or `11113` (`multitude`) |
| `timeout` | `30` seconds |
| `max_pdu_length`, `maximum_associations` | `16382`, `10` |
| `transfer_syntaxes`, `repo_type` | `[]` (every one), `hierarchical` |
| `tls_certfile`, `tls_keyfile`, `tls_cafile`, `tls_require_client_cert` | empty, empty, empty, `true` |
| `min_free_mb` | `1024`; a store that would leave less free is refused, `0` sets no limit |
| `ae_titles` | one, named like the app, for the `default` profile, with no callers |

It is seeded once from `IAMSUPERCB_DICOM_SCP_<FIELD>` (not `ae_titles`), and `core config set dicom_scp` replaces
it whole. `scp/ae_titles.py` changes one thing at a time, safely while others do the same.

Each AE title has `profile`, `allowed_callers` (a calling AE title, from any host or from an address or subnet),
`allow_any_caller`, `move_destinations` (`ae_title`, `host`, `port`, optionally `tls` and `transfer_syntaxes`), and
optionally its own `transfer_syntaxes` and `repo_type`. A profile that an AE title serves can't be deleted.

In an AE title, its callers and its destinations, a field that may be left out may also be `null`. Of the listener's
own fields, `enabled`, `transfer_syntaxes`, `repo_type`, `min_free_mb` and the three TLS files may be; the others
refuse it. A change over the web refuses `null` for every field, so that none is reset by mistake.

### Who gets in

- Nobody, until the listener is enabled **and** a caller is listed or `allow_any_caller` is set.
- AE titles and addresses are not authentication. To authenticate callers, set `tls_cafile`: a client certificate
  it issued is then required. Without TLS, images and names travel in clear text.
- A refusal carries the standard code (`0x07` no such AE title, `0x03` caller not allowed, `0x01` its profile is
  gone, `0x02` too many are open); the reason goes to the log.

### How many at once

- `maximum_associations` counts only callers that asked for an association and were not refused.
- A connection that has not asked yet is waiting. At most 32 from one address may wait, and 128 in all, or
  `maximum_associations` if that is more. One past either closes the one that has waited longest, so a caller that
  asks at once still gets in. The log says when this happens, at most once a minute.
- Each waiting connection still takes two threads and some processor time until it asks or `timeout` passes.
- A connection that stops in the middle of a message, before or after asking, is dropped once `timeout` passes
  with nothing more, and its place is free again.
- A connection that hangs up without saying anything, such as a port check, is dropped and not logged.

### What it answers

- **C-ECHO**, and **C-STORE**: each instance is kept byte for byte, in the syntax it arrived in. Retired storage
  classes are not taken.
- **C-FIND** from the archive: one answer for each thing at the level asked for. Matching is as for the archive, so
  there are no date ranges and no `ModalitiesInStudy`.
- **C-GET** and **C-MOVE**: only when the request names what it wants exactly. C-MOVE sends only to the AE title's
  listed destinations, calling as that AE title, and always with TLS to a destination marked `tls`.

A change to AE titles applies to the next association; an open one keeps its terms. A change of host, port,
timeout or TLS, including a renewed certificate file, opens a new socket and leaves open associations to finish.
Disabling the listener, or a document that can't be read, ends them and every connection still waiting to ask. A
start that fails, such as on a port in use,
is tried again only when the settings or the TLS files change.

### Running it

- The web server (`solitude serve`, `multitude serve`) starts it, looks at the document every 3 seconds, and stops
  it when it stops. A listener that fails is logged, and the web server carries on.
- `dicom scp serve` runs it alone, and does the same. It won't start while the listener is off or has no AE title.
  Ctrl+C asks before stopping, and settings are followed while it asks; `SIGTERM` stops at once, and so does
  `kill -INT` on one in the background.

The commands are in the [app's README](../../solitude/README.md#being-called).

### Over the web

Under `/api/core/dicom`, with a session. In `multitude` only the server's own account, signed in with its password,
may use these: anyone else gets `403`.

| Route | What it does |
| --- | --- |
| `GET /scp` | The state, the port and what each AE title received |
| `GET`, `PATCH /scp/settings` | The settings; a change answers `{settings, restarts_listener}` |
| `GET`, `POST /scp/ae-titles` | List; add (`ae_title`, `profile` and any other field of an AE title) |
| `GET`, `PUT`, `DELETE /scp/ae-titles/{ae_title}` | Read; serve another profile (`{profile}`); remove |
| `POST`, `DELETE .../callers` | Allow `{ae_title, host}`; remove with `?caller=CT1` (repeatable) and `&host=` |
| `PUT .../allow-any-caller` | `{allow}` |
| `POST`, `DELETE .../destinations` | Add `{ae_title, host, port, tls}`; remove with `?destination=WS` (repeatable) |

A change is the same one the command line makes, applies at once and is logged with who made it. A refusal is
`404` (not there), `409` (there already, or callers are listed) or `422` (not a valid value). No answer holds a
server path: the settings only say whether each TLS file is set, and the files are set from the command line.

A profile's archive is under `/api/profiles/{profile}/dicom/archive`, for the same accounts:

| Route | What it does |
| --- | --- |
| `POST /studies/search` | `{studies, total, all, page, left_out}`: a page of the studies found, newest first |
| `GET /studies/{study}`, `.../series/{series}` | A study with a page of its series; a series with a page of its instances |
| `GET /instances/{instance}` | `{frames}`, 0 where there is no image |
| `GET /instances/{instance}/tags` | `{lines, total, page}`: a page of its elements, a sequence's items set in |
| `GET /instances/{instance}/image?frame=0` | The frame as a PNG (needs the `imaging` extra), of 40 million values at most |
| `GET /instances/{instance}/file` | The file as it is kept, sent a piece at a time |
| `GET /studies/{study}/zip`, `.../series/{series}/zip` | Its files, as `<series>/<instance>.dcm` |
| `DELETE` on a study, series or instance | `{removed, failed}` |
| `POST /transfer` | `{destination, study_uid}`, with `series_uid`, `move` and `overwrite` if wanted |

The lists take `sort`, `descending`, `page` (from 1) and `size` (25, up to 200), in the query, or for the studies in
the body, beside `patient_name`, `patient_id`, `accession_number`, `modality` and `date`: what is typed about a
patient then stays out of addresses, which logs keep. A search matches part of a value in any case. A page past the
end is the last one. Each list is sorted by:

| List | `sort` |
| --- | --- |
| Studies | `study_date` (newest first), `patient_name`, `patient_id`, `accession_number`, `description`, `modalities`, `series`, `instances` |
| Series | `number`, `modality`, `description`, `instances` |
| Instances | `number`, `instance_uid` |
| Tags | `tag`, `name`, `vr`, `value` |

Rows with no value come last either way. `total` counts the rows of the list, `all` every study whatever is searched
for, and `left_out` the files that can't be listed. A page costs what the whole list does: the index is read and checked
against the files each time.

To draw a frame, only the file's header and that frame are read. A deflated file, and one whose pixels are not as
long as its tags say, is read whole.

A study, series or instance is named by its UID and nothing else: anything but digits and dots is refused, so no
address is a wildcard. Deleting can't be undone. Deletes, copies and moves are logged with who, the profile and how
many, and nothing about a patient.

## Logging

The listener logs AE titles, addresses, profile names and instance UIDs, never a patient's name or ID, a path or a
secret. `pynetdicom`'s own logging is switched off: its errors can quote a data set.
