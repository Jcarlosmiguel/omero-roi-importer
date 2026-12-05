# Changelog

## Unreleased

- Limits on what one request can ask for: the annotations file is capped
  (20 MB by default), as is the number of shapes in one import (5000 by
  default), with an optional cap on the source file used for the hash
  check. Set `OMERO_ROI_IMPORTER_MAX_XML_MB`,
  `OMERO_ROI_IMPORTER_MAX_ROWS` and `OMERO_ROI_IMPORTER_MAX_SOURCE_MB`
  in OMERO.web's environment to change them.
- Files using XML entity or external references are refused with a clear
  message instead of an error page.
- A row whose geometry is missing or not numeric now stops the import
  with a message, rather than being counted as an unsupported shape or
  raising an error.
- When OMERO refuses a save, the page says so and the detail goes to the
  server log instead of being shown to the user.
- Image IDs written with non-ASCII digits are refused cleanly.

- Full upload -> preview/edit -> commit flow implemented:
  - Parses an OME-XML file's ROIs (`xml_parser.py`, using `defusedxml`
    against entity-expansion attacks since this handles files uploaded
    by any logged-in user) into a review table - one row per shape, with
    an Include checkbox, an editable label, read-only shape/geometry
    summary and description. Supports Polyline, Line, Rectangle,
    Ellipse, Point, Polygon and Label; anything else (e.g. Mask) is
    shown with Include unchecked and disabled, never silently dropped.
  - Optional provenance check: upload the original source slide
    alongside the XML and its SHA1 is compared against the target
    Image's stored `OriginalFile.hash`; without a source file, a weaker
    filename-number heuristic is used instead (e.g. "annotations
    41.ome.xml" vs an Image named "...41...").
  - Commit creates one `omero.model.RoiI` + shape per row still marked
    Include, as a single batch (`saveArray`) so a mid-batch error never
    leaves a partially-imported set.
  - Uses the request's own `conn` (not root), so OMERO's own
    permissions apply naturally - same convention as omero-duplicator.
- Test suite added (47 tests): `xml_parser.py` fully testable without
  OMERO at all (real fixture + edge cases - malformed XML, unsupported
  shape types, element-order variation, differing OME schema
  namespaces); `provenance.py`/`shapes.py`/`views.py` tested with OMERO
  installed, mocking the connection/session rather than needing a live
  server for the test suite itself.
- Verified end-to-end against a real OMERO server this session (not
  just the test suite) - a full login -> preview -> commit walkthrough
  via real HTTP requests against Image 51 with the real `annotations
  41.ome.xml` fixture, deliberately excluding two rows and editing a
  label, then confirming via direct OMERO queries that exactly the
  right ROIs were created with the edited label and the excluded rows
  genuinely weren't duplicated. Caught and fixed one real bug this way
  that the mocked test suite alone couldn't have: saving a new object
  without first setting `conn.SERVICE_OPTS.setOmeroGroup(...)` to the
  target Image's own group fails server-side ("DUMMY permissions are
  not intended for copying").
- Installable with pip straight from the repository alongside other
  OMERO.web plugins and registered through OMERO.web's usual app
  configuration. Not yet on PyPI.
- Security review: no critical findings. Confirmed
  `defusedxml` is configured correctly (external entities and
  entity-expansion both rejected), every view enforces OMERO's own
  permissions via the request's own session, no injection/traversal/
  secrets issues. One real finding worth fixing: `preview_rois` reads
  the entire uploaded file into memory with no size limit - a large
  upload could exhaust server memory (authenticated DoS, not a data
  compromise).
