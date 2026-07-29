# omero-roi-importer

**Under development - not functional yet.**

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

## Status

Scaffolding only. Sibling project to `omero-duplicator` - same OMERO.web
plugin structure, same license.
