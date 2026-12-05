#!/usr/bin/env python
#
# Copyright (c) 2026 Joao Miguel.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

import json
import logging
import os

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError
from omero.model import ImageI, RoiI
from omeroweb.webclient.decorators import login_required, render_response

from .provenance import check_provenance
from .shapes import SHAPE_BUILDERS, build_shape
from .xml_parser import parse_ome_xml

logger = logging.getLogger(__name__)


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


# Limits on what one request may ask the server to do. An annotations file
# is text and is read into memory whole, so it gets a firm cap. The optional
# source file is only hashed in chunks; 0 means no limit beyond the web
# server's own request-size limit.
MAX_XML_BYTES = _env_int("OMERO_ROI_IMPORTER_MAX_XML_MB", 20) * 1024 * 1024
MAX_SOURCE_BYTES = (
    _env_int("OMERO_ROI_IMPORTER_MAX_SOURCE_MB", 0) * 1024 * 1024
)
MAX_ROWS = _env_int("OMERO_ROI_IMPORTER_MAX_ROWS", 5000)


def _base_context(obj_id=""):
    return {
        "template": "omero_roi_importer/index.html",
        "obj_id": obj_id,
    }


def _get_target_image(conn, obj_id):
    """Returns (image, error_message) - error_message is None on success.
    Uses the request's own conn (not root), so OMERO's own permissions
    apply naturally: an Image the current user can't see is indistinguishable
    from one that doesn't exist, same as the rest of OMERO.web."""
    obj_id = str(obj_id or "").strip()
    # isdigit() alone also accepts characters such as superscript digits,
    # which int() then rejects.
    if not (obj_id.isascii() and obj_id.isdigit()) or len(obj_id) > 18:
        return None, "Please provide a valid numeric Image ID."
    image = conn.getObject("Image", int(obj_id))
    if image is None:
        return None, (
            "Image %s not found (or you don't have access to it)."
            % obj_id
        )
    return image, None


@login_required()
@render_response()
def index(request, conn=None, **kwargs):
    """Bare form: target Image ID + OME-XML file upload + optional source
    file for the provenance hash check."""
    context = _base_context()
    # Pre-fill from an "Open with ROI Importer" launch (see
    # static/omero_roi_importer/openwith.js) - unlike omero_duplicator's
    # equivalent, openwith.js here only ever sends obj_id, no obj_type,
    # since this plugin only ever targets a single Image.
    obj_id = request.GET.get("obj_id", "")
    if obj_id:
        context["obj_id"] = obj_id
    return context


@login_required()
@render_response()
def preview_rois(request, conn=None, **kwargs):
    """Parses the uploaded OME-XML server-side (no OMERO writes yet),
    renders the review/edit table - one row per parsed shape, each with
    its full geometry round-tripped as a hidden JSON field so /commit
    doesn't need to re-parse the original file or hold server-side
    session state."""
    obj_id = request.POST.get("obj_id", "").strip()
    context = _base_context(obj_id)

    image, error = _get_target_image(conn, obj_id)
    if error:
        context["error"] = error
        return context

    xml_file = request.FILES.get("xml_file")
    if xml_file is None:
        context["error"] = "Please choose an OME-XML file to upload."
        return context

    if xml_file.size > MAX_XML_BYTES:
        context["error"] = (
            "This annotations file is larger than the %d MB limit."
            % (MAX_XML_BYTES // (1024 * 1024))
        )
        return context

    source_file = request.FILES.get("source_file")
    if (
        source_file is not None
        and MAX_SOURCE_BYTES
        and source_file.size > MAX_SOURCE_BYTES
    ):
        context["error"] = (
            "The source file is larger than the %d MB limit."
            % (MAX_SOURCE_BYTES // (1024 * 1024))
        )
        return context

    try:
        rows = parse_ome_xml(xml_file.read(MAX_XML_BYTES + 1))
    except ParseError as exc:
        context["error"] = "Could not parse this file as XML: %s" % exc
        return context
    except DefusedXmlException:
        context["error"] = (
            "This file uses XML features that are not accepted here "
            "(entity or external references)."
        )
        return context
    except (ValueError, TypeError, AttributeError):
        logger.exception("Unexpected failure reading an annotations file")
        context["error"] = "This file could not be read as OME-XML."
        return context

    if not rows:
        context["error"] = "No <ROI> elements found in this file."
        return context

    if len(rows) > MAX_ROWS:
        context["error"] = (
            "This file contains %d shapes; the limit for one import is %d."
            % (len(rows), MAX_ROWS)
        )
        return context

    context["provenance"] = check_provenance(
        conn, image, xml_file.name, source_file
    )

    preview_rows = []
    for idx, row in enumerate(rows):
        preview_rows.append({
            "idx": idx,
            "roi_id": row["roi_id"],
            "shape_type": row["shape_type"],
            "supported": row["supported"],
            "label": row["label"],
            "description": row["description"],
            "summary": row["summary"],
            "geometry_json": json.dumps(row["geometry"]),
        })

    context["rows"] = preview_rows
    context["image_name"] = image.getName()
    return context


@login_required()
@render_response()
def commit_rois(request, conn=None, **kwargs):
    """Creates one omero.model.RoiI + shape per row still marked Include,
    using each row's (possibly-edited) label and hidden geometry fields.
    Built as one batch (saveArray) rather than saving each row
    individually - either everything is written, or nothing is, rather
    than risking a partially-imported set on a mid-batch error."""
    obj_id = request.POST.get("obj_id", "").strip()
    context = _base_context(obj_id)

    image, error = _get_target_image(conn, obj_id)
    if error:
        context["error"] = error
        return context

    # Without this, saving a brand-new object while the session's group
    # context is anything other than one specific real group (e.g. root's
    # default "cross-group" context) fails server-side with "DUMMY
    # permissions are not intended for copying" - confirmed against a
    # real save this session. New ROIs/shapes belong in the same group as
    # the Image they're attached to.
    conn.SERVICE_OPTS.setOmeroGroup(image.getDetails().getGroup().getId())

    row_ids = request.POST.getlist("row_id")
    if len(row_ids) > MAX_ROWS:
        context["error"] = (
            "Too many rows in one import (%d; the limit is %d)."
            % (len(row_ids), MAX_ROWS)
        )
        return context
    rois_to_save = []
    skipped_unsupported = 0

    for row_id in row_ids:
        if request.POST.get("include_%s" % row_id) != "1":
            continue

        shape_type = request.POST.get("shape_type_%s" % row_id, "")
        label = request.POST.get("label_%s" % row_id, "").strip()
        geometry_raw = request.POST.get("geometry_%s" % row_id, "{}")

        corrupted = (
            "Corrupted row data (row %s) - please re-upload and "
            "preview again." % row_id
        )
        try:
            geometry = json.loads(geometry_raw)
        except ValueError:
            context["error"] = corrupted
            return context
        if not isinstance(geometry, dict):
            context["error"] = corrupted
            return context

        # Defense in depth: the template disables Include for unsupported
        # shape types, but never trust that a client actually respected
        # that - build_shape() would raise KeyError for anything not in
        # shapes.SHAPE_BUILDERS anyway, this just skips it cleanly with a
        # count instead of failing the whole batch.
        if shape_type not in SHAPE_BUILDERS:
            skipped_unsupported += 1
            continue

        # A supported shape type with missing or non-numeric geometry is
        # not "unsupported", it is a damaged row: stop rather than import
        # a partial set.
        try:
            shape = build_shape(shape_type, geometry, label)
        except (KeyError, ValueError, TypeError):
            context["error"] = corrupted
            return context

        roi = RoiI()
        roi.setImage(ImageI(image.getId(), False))
        roi.addShape(shape)
        rois_to_save.append(roi)

    if not rois_to_save:
        if skipped_unsupported:
            context["error"] = (
                "Nothing to import - every included row had an "
                "unsupported shape type."
            )
        else:
            context["error"] = (
                "Nothing to import - no rows were marked Include."
            )
        return context

    try:
        conn.getUpdateService().saveArray(rois_to_save, conn.SERVICE_OPTS)
    except Exception:
        # The full server-side error goes to the log, not to the page.
        logger.exception(
            "Saving %d ROI(s) to Image %s failed",
            len(rois_to_save), image.getId(),
        )
        context["error"] = (
            "OMERO couldn't save these ROIs. Nothing was imported. "
            "The server log has the details."
        )
        return context

    context["success"] = "Imported %d ROI(s) into Image %s (%s)." % (
        len(rois_to_save), image.getId(), image.getName(),
    )
    if skipped_unsupported:
        context["success"] += (
            " %d row(s) skipped (unsupported shape type)."
            % skipped_unsupported
        )
    return context
