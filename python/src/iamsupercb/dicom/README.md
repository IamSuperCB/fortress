# dicom

DICOM files: one archive per profile, lossless conversion, drawing and TLS. Sending and receiving aren't built yet.

| Module | What it does |
| --- | --- |
| `repo` | The archive: two layouts, a query index, copying and moving between profiles |
| `transcode` | Converting between transfer syntaxes without losing anything |
| `contexts` | Which presentation contexts to ask a peer for |
| `render` | A frame as an image (needs the `imaging` extra) |
| `tls` | Server and client contexts, TLS 1.2 or later |
| `remote` | AE titles, allowed callers and destinations |
| `sop_classes`, `status`, `transfer_syntaxes` | The constants of the standard, and naming a transfer syntax |
| `netlog` | Stops `pydicom` and `pynetdicom` from logging values, which can name a patient |
| `cli`, `archive_cli`, `filter_options` | The `dicom` commands, described in the [app's README](../../solitude/README.md#dicom) |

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
.iamsupercb-index.sqlite          a cache for queries; holds patient names and IDs
.lock
```

- The layout is recorded once. Asking for another one later changes nothing.
- A UID names a file only if it is digits separated by single dots, at most 64 characters. An instance with any
  other is refused.
- The files are the record. The index is brought up to date before each query, so files added or removed by hand
  are seen, and it can be deleted at any time.
- Storing an instance again replaces it, and moves it if its study or series changed.
- A file that can't be read is passed over with a warning. A folder that can't be read is an error, as an answer
  without it would look complete.

**Queries** match whole values. `*` and `?` are wildcards, several values separated by `\` are alternatives, and
case counts. Empty values and sequences aren't matched on. There are no date ranges.

With 10,000 instances on an SSD, a query naming a patient, study, series or instance took 0.2 s, one that has to
read every file 2.4 s, and the first query, which builds the index, 3.7 s (measured 2026-12-25).

## Conversion

Every transfer syntax can be stored as it is. Conversion makes only uncompressed little endian (implicit and
explicit) and RLE, and with the `imaging` extra JPEG-LS Lossless and JPEG 2000 Lossless. Lossy compression, big
endian and deflated are never made.

- Pixel values and the SOP Instance UID are kept. An instance that can't be converted that way is left as it was.
- The JPEG codecs keep only the `BitsStored` bits of each pixel. An instance that holds anything else in the other
  bits, such as an old-style overlay, is refused for them; RLE keeps every bit.
- What those codecs made is decoded and compared before it is accepted.
- Colours stay as they were (YBR is not turned into RGB). Colour planes are stored pixel by pixel.
- JPEG 2000 can't compress an image smaller than 32×32, and JPEG-LS can fail on a tiny noisy one.
