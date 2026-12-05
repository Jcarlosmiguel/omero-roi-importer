# omero-roi-importer

An OMERO.web plugin that imports ROIs from an OME-XML file into a target
Image, with a review step before anything is written to OMERO: parsed ROIs
are shown in an editable table (per-row label edit, per-row include/exclude
checkbox) so unwanted entries can be dropped and labels cleaned up before
committing.

## Why

Built to close a gap found while testing a companion tool
([omero-duplicator](https://github.com/Jcarlosmiguel/omero-duplicator)):
OME-TIFF images recovered from a legacy Slidepath DIH installation import
into OMERO fine via the standard `omero import` CLI, but their associated
OME-XML ROI annotations had no import path at all. A first real annotation
file exercised this in practice and mixed genuinely useful ROIs with
"rubbish" ones - a blind bulk-import isn't good enough, hence the review
table.

## Features

- **Preview before committing** - the uploaded OME-XML is parsed
  server-side into a review table (one row per shape: type, geometry
  summary, description, an editable label, and an Include checkbox) with
  no OMERO writes until you commit. Supports Polyline, Line, Rectangle,
  Ellipse, Point, Polygon and Label; anything else (e.g. Mask) is shown
  with Include unchecked and disabled, never silently dropped.
- **Optional provenance check** - upload the original source slide
  alongside the XML and its hash is compared against the target Image's
  own stored file hash; without a source file, a weaker filename-number
  heuristic is used instead (e.g. "annotations 41.ome.xml" vs an Image
  named "...41...").
- **Safe against malicious XML** - parsing goes through `defusedxml`, not
  the stdlib XML parser, specifically because this file is uploaded by
  any logged-in user: external entities and entity-expansion ("billion
  laughs") attacks are rejected before they can do anything.
- **All-or-nothing commit** - creates one ROI + shape per row still
  marked Include as a single batch, so a mid-batch error never leaves a
  partially-imported set.
- **"Open with ROI Importer"** - select an Image in the webclient tree
  and open it directly with this plugin; the target Image ID is
  pre-filled from your selection. Opens in a new tab.
- **Uses your own OMERO permissions** - runs on the request's own
  session (never a root/admin connection), same convention as
  omero-duplicator - an Image you can't see is indistinguishable from
  one that doesn't exist, and write access is enforced by OMERO itself.

## Requirements

- OMERO.web 5.x
- Python 3.9+

## Installing

Not yet published to PyPI. Install directly from GitHub for now:

```bash
pip install git+https://github.com/Jcarlosmiguel/omero-roi-importer.git
```

Register the app and an "Open with" entry:

```bash
omero config append omero.web.apps '"omero_roi_importer"'

omero config append omero.web.open_with '["omero_roi_importer", "omero_roi_importer_index", {"supported_objects": ["images"], "script_url": "omero_roi_importer/openwith.js", "label": "ROI Importer", "target": "_blank"}]'
```

Restart `omero-web`.

If you're running OMERO.web in Docker from a pre-built image (e.g.
`omero-web-standalone`), install the package at image-build time rather
than into a running container, so it survives a redeploy - add to your
`omero-web` image's Dockerfile:

```dockerfile
RUN pip install git+https://github.com/Jcarlosmiguel/omero-roi-importer.git
```

### Development install

```bash
git clone https://github.com/Jcarlosmiguel/omero-roi-importer.git
pip install -e ./omero-roi-importer
```

## Usage

Open the plugin directly, or use "Open with ROI Importer" from an Image
in the webclient tree (pre-fills the Image ID).

1. Enter the target Image ID (if not already pre-filled) and choose an
   OME-XML file to upload. Optionally also upload the original source
   slide file for a stronger provenance check.
2. **Preview** parses the file and shows every ROI found, with its shape
   type, geometry, and description. Untick any row you don't want, edit
   labels as needed.
3. **Commit** creates the still-included rows as real ROIs on the target
   Image, all in one batch.

## Known limitations

- Upload limits: the annotations file may be up to 20 MB and one import
  may hold up to 5000 shapes. Both can be changed, and a cap added for
  the optional source file, with the environment variables
  `OMERO_ROI_IMPORTER_MAX_XML_MB`, `OMERO_ROI_IMPORTER_MAX_ROWS` and
  `OMERO_ROI_IMPORTER_MAX_SOURCE_MB` (0 means no cap) set for OMERO.web.
  The web server's own request-size limit still applies on top.
- Only the shape types listed under Features are supported; unrecognised
  types are shown but can't be included.
- Not yet published to PyPI - installation is directly from GitHub (see
  Installing above).

## License

GNU Affero General Public License v3 (AGPL-3.0) - see [LICENSE](LICENSE).

## Copyright

Copyright (C) 2026 Joao Miguel.
