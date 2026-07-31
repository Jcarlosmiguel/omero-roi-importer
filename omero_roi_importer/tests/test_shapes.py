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

"""Tests for shapes.py - needs real omero.model, so only runs where OMERO
is actually installed (not on a plain local checkout without it - see
notes/design.md's verification plan)."""

import pytest

from omero_roi_importer.shapes import SHAPE_BUILDERS, build_shape
from omero_roi_importer.xml_parser import SHAPE_GEOMETRY_ATTRS


def test_every_parseable_shape_type_has_a_builder():
    # xml_parser marks a shape_type supported=True based on this exact
    # set - if the two ever drift apart, a "supported" row would raise
    # KeyError in commit_rois() instead of failing cleanly at parse time.
    assert set(SHAPE_BUILDERS) == set(SHAPE_GEOMETRY_ATTRS)


def test_build_polyline():
    shape = build_shape(
        "Polyline",
        {"Points": "1,2 3,4", "StrokeColor": "16711935"},
        "a label",
    )
    assert shape.getPoints().getValue() == "1,2 3,4"
    assert shape.getTextValue().getValue() == "a label"
    assert shape.getStrokeColor().getValue() == 16711935


def test_build_polygon():
    shape = build_shape("Polygon", {"Points": "1,2 3,4 5,6"}, "poly")
    assert shape.getPoints().getValue() == "1,2 3,4 5,6"


def test_build_line_with_marker():
    shape = build_shape(
        "Line",
        {
            "X1": "1.5", "Y1": "2.5", "X2": "3.5", "Y2": "4.5",
            "MarkerStart": "Arrow",
        },
        "an arrow",
    )
    assert shape.getX1().getValue() == 1.5
    assert shape.getY1().getValue() == 2.5
    assert shape.getX2().getValue() == 3.5
    assert shape.getY2().getValue() == 4.5
    assert shape.getMarkerStart().getValue() == "Arrow"


def test_build_line_without_marker_leaves_it_unset():
    shape = build_shape(
        "Line", {"X1": "1", "Y1": "2", "X2": "3", "Y2": "4"}, "no marker"
    )
    assert shape.getMarkerStart() is None


def test_build_rectangle():
    shape = build_shape(
        "Rectangle",
        {"X": "1", "Y": "2", "Width": "10", "Height": "20"},
        "rect",
    )
    assert shape.getX().getValue() == 1
    assert shape.getWidth().getValue() == 10


def test_build_ellipse():
    shape = build_shape(
        "Ellipse", {"X": "1", "Y": "2", "RadiusX": "5", "RadiusY": "6"}, "ell"
    )
    assert shape.getRadiusX().getValue() == 5
    assert shape.getRadiusY().getValue() == 6


def test_build_point():
    shape = build_shape("Point", {"X": "1", "Y": "2"}, "pt")
    assert shape.getX().getValue() == 1
    assert shape.getY().getValue() == 2


def test_build_label():
    shape = build_shape("Label", {"X": "1", "Y": "2"}, "lbl")
    assert shape.getX().getValue() == 1
    assert shape.getTextValue().getValue() == "lbl"


def test_no_stroke_color_leaves_it_unset():
    shape = build_shape("Point", {"X": "1", "Y": "2"}, "no color")
    assert shape.getStrokeColor() is None


def test_unsupported_shape_type_raises_keyerror():
    with pytest.raises(KeyError):
        build_shape("Mask", {}, "should not build")
