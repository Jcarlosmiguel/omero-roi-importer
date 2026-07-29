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

# Scaffolding only - see notes/design.md for the full design (routes, shape
# table, provenance check) to implement here. Not part of the published
# package (notes/ is gitignored), so the design lives there as the source of
# truth for picking this back up.

from omeroweb.webclient.decorators import login_required, render_response

VALID_TYPES = ("Image",)


@login_required()
@render_response()
def index(request, conn=None, **kwargs):
    """Bare form: target Image ID + OME-XML file upload.

    TODO: pre-fill obj_id from "Open with..." (see openwith.js), same
    pattern as omero_duplicator's index().
    """
    context = {"template": "omero_roi_importer/index.html"}
    return context


@login_required()
@render_response()
def preview_rois(request, conn=None, **kwargs):
    """Parse the uploaded OME-XML server-side (no OMERO writes), render the
    review/edit table.

    TODO:
    - Parse each <ROI>/shape per notes/design.md's shape-type table.
    - Flag unsupported shape types (Include unchecked+disabled), never drop
      silently.
    - Provenance check: if a source file is provided, hash it and compare
      against the target Image's OriginalFile.hash (see design notes -
      confirmed working via a direct HQL query against a real image this
      session). Otherwise fall back to the filename-number heuristic.
    - Round-trip parsed geometry as hidden form fields per row so /commit
      doesn't need session state.
    """
    context = {"template": "omero_roi_importer/index.html"}
    return context


@login_required()
@render_response()
def commit_rois(request, conn=None, **kwargs):
    """Create one omero.model.RoiI + shape per row still marked Include,
    using each row's (possibly-edited) label and hidden geometry fields.

    TODO:
    - Build the right shape class per row's shape-type (see design notes).
    - Use the request's own conn (not root) so OMERO's own permissions
      apply naturally - confirmed as the intended approach, matching
      omero_duplicator's own views.
    - Report success/error the same way omero_duplicator's run_duplicate()
      does.
    """
    context = {"template": "omero_roi_importer/index.html"}
    return context
