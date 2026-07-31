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

"""Parses an OME-XML file's <ROI>/<Shape> elements into plain dicts - no
OMERO or Django imports here, so this is testable with nothing but the XML
itself. See notes/design.md for the shape-type table this implements.

Uses defusedxml rather than the stdlib xml.etree.ElementTree directly -
this parses files uploaded by any logged-in OMERO user, so it needs to be
safe against XML entity-expansion attacks ("billion laughs"), which plain
ElementTree has no protection against.
"""

from defusedxml.ElementTree import fromstring

# Attributes each shape type needs to actually build the OMERO shape later
# (see shapes.py) - Text/StrokeColor are common to all and handled
# separately below, not repeated per type here.
SHAPE_GEOMETRY_ATTRS = {
    "Polyline": ("Points",),
    "Polygon": ("Points",),
    "Line": ("X1", "Y1", "X2", "Y2", "MarkerStart"),
    "Rectangle": ("X", "Y", "Width", "Height"),
    "Ellipse": ("X", "Y", "RadiusX", "RadiusY"),
    "Point": ("X", "Y"),
    "Label": ("X", "Y"),
}


def _local_name(tag):
    """Strips the namespace off an ElementTree tag - OME-XML's schema
    version (and therefore its xmlns) varies across files/exporters, and
    matching by local name only is more robust than hardcoding one exact
    namespace URI."""
    return tag.rsplit("}", 1)[-1]


def _summarize_geometry(shape_type, geometry):
    """Short, read-only description shown in the preview table - not used
    for anything else, purely informational."""
    if shape_type in ("Polyline", "Polygon"):
        points = geometry.get("Points", "")
        count = len([p for p in points.split() if p.strip()])
        return "%d point(s)" % count
    if shape_type == "Line":
        return "(%s, %s) -> (%s, %s)" % (
            geometry.get("X1"), geometry.get("Y1"),
            geometry.get("X2"), geometry.get("Y2"),
        )
    if shape_type == "Rectangle":
        return "%sx%s at (%s, %s)" % (
            geometry.get("Width"), geometry.get("Height"),
            geometry.get("X"), geometry.get("Y"),
        )
    if shape_type == "Ellipse":
        return "radius (%s, %s) at (%s, %s)" % (
            geometry.get("RadiusX"), geometry.get("RadiusY"),
            geometry.get("X"), geometry.get("Y"),
        )
    if shape_type in ("Point", "Label"):
        return "(%s, %s)" % (geometry.get("X"), geometry.get("Y"))
    return ""


def parse_ome_xml(xml_bytes):
    """Returns a list of row dicts, one per <ROI>'s child shape (an OME-XML
    ROI wraps exactly one shape inside a <Union> in every file seen so far -
    if a real file ever has more than one, each still becomes its own row,
    just sharing the same roi_id for reference).

    Each row: roi_id, shape_id, shape_type, supported (bool), label,
    description, summary, geometry (dict of raw string attribute values,
    exactly what shapes.py needs to build the real OMERO shape - kept as
    strings here, not converted to float/int, so a row round-tripped
    through a hidden form field and re-parsed as JSON needs no special
    handling).
    """
    root = fromstring(xml_bytes)
    rows = []

    for roi_el in root:
        if _local_name(roi_el.tag) != "ROI":
            continue

        roi_id = roi_el.get("ID", "")
        roi_name = roi_el.get("Name", "")
        description = ""
        shape_els = []

        # Single pass over this ROI's children - Description and Union
        # aren't guaranteed to appear in any particular order, so collect
        # both before building rows rather than assuming Description
        # always comes first (true in every file seen so far, but not
        # guaranteed by the schema).
        for child in roi_el:
            local = _local_name(child.tag)
            if local == "Description":
                description = (child.text or "").strip()
            elif local == "Union":
                shape_els.extend(child)

        for shape_el in shape_els:
            shape_type = _local_name(shape_el.tag)
            attrs = dict(shape_el.attrib)

            geometry = {
                key: attrs.get(key)
                for key in SHAPE_GEOMETRY_ATTRS.get(shape_type, ())
                if attrs.get(key) is not None
            }
            stroke_color = attrs.get("StrokeColor")
            if stroke_color is not None:
                geometry["StrokeColor"] = stroke_color

            label = attrs.get("Text") or roi_name

            rows.append({
                "roi_id": roi_id,
                "shape_id": attrs.get("ID", ""),
                "shape_type": shape_type,
                "supported": shape_type in SHAPE_GEOMETRY_ATTRS,
                "label": label,
                "description": description,
                "summary": _summarize_geometry(shape_type, geometry),
                "geometry": geometry,
            })

    return rows
