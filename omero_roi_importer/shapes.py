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

"""Builds a real omero.model shape instance from a parsed row (see
xml_parser.py) - the only file in this plugin that touches omero.model
directly, kept separate so xml_parser.py stays testable without OMERO
installed at all.

Attribute mapping confirmed against real data via an ad hoc BlitzGateway
script before this plugin existed (see notes/design.md) for Polyline and
Line; the rest follow the same OME-XML attribute names directly since
omero.model's setters use the identical names/units.
"""

from omero.model import (
    EllipseI,
    LabelI,
    LineI,
    PointI,
    PolygonI,
    PolylineI,
    RectangleI,
)
from omero.rtypes import rdouble, rint, rstring


def _build_polyline(shape, geometry):
    shape.setPoints(rstring(geometry["Points"]))


def _build_polygon(shape, geometry):
    shape.setPoints(rstring(geometry["Points"]))


def _build_line(shape, geometry):
    shape.setX1(rdouble(float(geometry["X1"])))
    shape.setY1(rdouble(float(geometry["Y1"])))
    shape.setX2(rdouble(float(geometry["X2"])))
    shape.setY2(rdouble(float(geometry["Y2"])))
    marker_start = geometry.get("MarkerStart")
    if marker_start:
        shape.setMarkerStart(rstring(marker_start))


def _build_rectangle(shape, geometry):
    shape.setX(rdouble(float(geometry["X"])))
    shape.setY(rdouble(float(geometry["Y"])))
    shape.setWidth(rdouble(float(geometry["Width"])))
    shape.setHeight(rdouble(float(geometry["Height"])))


def _build_ellipse(shape, geometry):
    shape.setX(rdouble(float(geometry["X"])))
    shape.setY(rdouble(float(geometry["Y"])))
    shape.setRadiusX(rdouble(float(geometry["RadiusX"])))
    shape.setRadiusY(rdouble(float(geometry["RadiusY"])))


def _build_point(shape, geometry):
    shape.setX(rdouble(float(geometry["X"])))
    shape.setY(rdouble(float(geometry["Y"])))


def _build_label(shape, geometry):
    shape.setX(rdouble(float(geometry["X"])))
    shape.setY(rdouble(float(geometry["Y"])))


# Mirrors xml_parser.SHAPE_GEOMETRY_ATTRS 1:1 - every shape_type parse_ome_xml
# marks supported=True must have an entry here, and vice versa.
SHAPE_BUILDERS = {
    "Polyline": (PolylineI, _build_polyline),
    "Polygon": (PolygonI, _build_polygon),
    "Line": (LineI, _build_line),
    "Rectangle": (RectangleI, _build_rectangle),
    "Ellipse": (EllipseI, _build_ellipse),
    "Point": (PointI, _build_point),
    "Label": (LabelI, _build_label),
}


def build_shape(shape_type, geometry, label):
    """Builds an unsaved omero.model shape instance. Raises KeyError if
    shape_type isn't supported - callers must only reach here for rows
    where xml_parser already marked supported=True."""
    shape_class, builder = SHAPE_BUILDERS[shape_type]
    shape = shape_class()
    builder(shape, geometry)
    shape.setTextValue(rstring(label))
    stroke_color = geometry.get("StrokeColor")
    if stroke_color is not None:
        shape.setStrokeColor(rint(int(stroke_color)))
    return shape
