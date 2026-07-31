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

"""Checks whether an OME-XML annotations file actually belongs to the
target Image, before anything gets written to OMERO - see
notes/design.md's "Provenance check" section. Two independent methods,
in order of preference:

1. Real SHA1 hash comparison, if the user uploaded the original source
   slide alongside the XML - confirmed against real data (Image 51,
   this session) that OMERO's own stored OriginalFile.hash for an
   imported OME-TIFF is a plain SHA1 of the exact bytes, nothing exotic.
2. A filename-number heuristic (weak, advisory only) when no source file
   is given - e.g. "annotations 41.ome.xml" vs an Image named
   "...41...".
"""

import hashlib
import re

import omero.sys

_NUMBER_RE = re.compile(r"(\d+)")


def sha1_of_uploaded_file(uploaded_file):
    hasher = hashlib.sha1()
    for chunk in uploaded_file.chunks():
        hasher.update(chunk)
    return hasher.hexdigest()


def target_image_hashes(conn, image_id):
    """Every OriginalFile.hash used by this Image's Fileset - usually one
    for a single-file format like OME-TIFF, but a real Image can have
    more than one used file, so this checks membership against all of
    them rather than assuming exactly one."""
    query = (
        "select f.hash from Image i "
        "join i.fileset.usedFiles fe join fe.originalFile f "
        "where i.id = :id"
    )
    params = omero.sys.ParametersI()
    params.addId(int(image_id))
    results = conn.getQueryService().projection(
        query, params, conn.SERVICE_OPTS
    )
    return {row[0].val for row in results if row[0] is not None}


def _extract_number(text):
    match = _NUMBER_RE.search(text or "")
    return match.group(1) if match else None


def filename_heuristic_match(image_name, xml_filename):
    """True/False if both a source filename number and the Image's own
    name yield a number to compare, None if either doesn't (nothing to
    conclude either way - not the same as a mismatch)."""
    xml_number = _extract_number(xml_filename)
    image_number = _extract_number(image_name)
    if xml_number is None or image_number is None:
        return None
    return xml_number == image_number


def check_provenance(conn, image, xml_filename, source_file):
    """Returns {"status": ..., "message": ...} - status is one of "match",
    "mismatch" (both from a real hash comparison), "heuristic_match",
    "heuristic_mismatch", or "unknown"."""
    if source_file is not None:
        computed = sha1_of_uploaded_file(source_file)
        target_hashes = target_image_hashes(conn, image.getId())
        if computed in target_hashes:
            return {
                "status": "match",
                "message": (
                    "Source file hash matches Image %s's stored file "
                    "exactly." % image.getId()
                ),
            }
        return {
            "status": "mismatch",
            "message": (
                "Source file hash does NOT match Image %s - you may "
                "have the wrong Image ID or the wrong source file."
                % image.getId()
            ),
        }

    heuristic = filename_heuristic_match(image.getName(), xml_filename)
    if heuristic is True:
        return {
            "status": "heuristic_match",
            "message": (
                "No source file provided - the number in the XML "
                "filename matches a number in the Image name "
                "(weak check, not a guarantee)."
            ),
        }
    if heuristic is False:
        return {
            "status": "heuristic_mismatch",
            "message": (
                "No source file provided, and the number in the XML "
                "filename does NOT match a number in the Image name - "
                "double check this is the right Image before "
                "committing."
            ),
        }
    return {
        "status": "unknown",
        "message": (
            "No source file provided and no comparable number found in "
            "either name - there's no way to verify this XML belongs to "
            "this Image. Proceed with care."
        ),
    }
