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

"""Tests for xml_parser.py - pure Python, no OMERO/Django needed. Real
fixture data (fixtures/annotations_41.ome.xml) confirmed against a real
Image via a full manual HTTP walkthrough this session - see
notes/design.md."""

import os

import pytest
from defusedxml.ElementTree import ParseError

from omero_roi_importer.xml_parser import parse_ome_xml

FIXTURE_PATH = os.path.join(
    os.path.dirname(__file__), "fixtures", "annotations_41.ome.xml"
)


def _fixture_bytes():
    with open(FIXTURE_PATH, "rb") as f:
        return f.read()


def test_parses_all_rows_from_real_fixture():
    rows = parse_ome_xml(_fixture_bytes())
    assert len(rows) == 15
    assert all(row["supported"] for row in rows)


def test_shape_type_counts_match_real_fixture():
    rows = parse_ome_xml(_fixture_bytes())
    polylines = [r for r in rows if r["shape_type"] == "Polyline"]
    lines = [r for r in rows if r["shape_type"] == "Line"]
    assert len(polylines) == 7
    assert len(lines) == 8


def test_polyline_row_geometry():
    rows = parse_ome_xml(_fixture_bytes())
    row = rows[0]
    assert row["roi_id"] == "ROI:0"
    assert row["shape_type"] == "Polyline"
    assert row["label"] == "Annotation 21965 (marked invisible in dih)"
    assert row["description"] == ""
    assert row["geometry"]["Points"] == (
        "29477.0546875,6721.6708984375 29964.0078125,6087.060546875"
    )
    assert row["geometry"]["StrokeColor"] == "16711935"
    assert row["summary"] == "2 point(s)"


def test_line_row_geometry_and_description():
    rows = parse_ome_xml(_fixture_bytes())
    row = rows[2]
    assert row["shape_type"] == "Line"
    assert row["label"] == "Arrow: Annotation 21962 (marked invisible in dih)"
    assert row["description"] == (
        "Arrow: start (11440, 6035) -> end (11627, 5916)"
    )
    assert row["geometry"]["X1"] == "33586.31405727449"
    assert row["geometry"]["MarkerStart"] == "Arrow"


def test_label_falls_back_to_roi_name_when_shape_has_no_text():
    xml = b"""<?xml version="1.0"?>
    <OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">
      <ROI ID="ROI:0" Name="Fallback Name">
        <Union>
          <Rectangle ID="Shape:0" X="1" Y="2" Width="3" Height="4"/>
        </Union>
      </ROI>
    </OME>"""
    rows = parse_ome_xml(xml)
    assert len(rows) == 1
    assert rows[0]["label"] == "Fallback Name"
    assert rows[0]["shape_type"] == "Rectangle"
    assert rows[0]["supported"] is True
    assert rows[0]["summary"] == "3x4 at (1, 2)"


def test_unsupported_shape_type_flagged_not_dropped():
    xml = b"""<?xml version="1.0"?>
    <OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">
      <ROI ID="ROI:0" Name="A mask">
        <Union>
          <Mask ID="Shape:0" X="0" Y="0" Width="10" Height="10"/>
        </Union>
      </ROI>
    </OME>"""
    rows = parse_ome_xml(xml)
    assert len(rows) == 1
    assert rows[0]["shape_type"] == "Mask"
    assert rows[0]["supported"] is False


def test_description_found_regardless_of_element_order():
    # Union before Description - not the order seen in real files, but not
    # ruled out by the schema either. See the comment in parse_ome_xml.
    xml = b"""<?xml version="1.0"?>
    <OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">
      <ROI ID="ROI:0" Name="Reordered">
        <Union>
          <Point ID="Shape:0" X="1" Y="2" Text="a point"/>
        </Union>
        <Description>came after Union</Description>
      </ROI>
    </OME>"""
    rows = parse_ome_xml(xml)
    assert rows[0]["description"] == "came after Union"


def test_ignores_non_roi_top_level_elements():
    xml = b"""<?xml version="1.0"?>
    <OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">
      <Instrument ID="Instrument:0"/>
      <ROI ID="ROI:0" Name="Real one">
        <Union>
          <Point ID="Shape:0" X="1" Y="2"/>
        </Union>
      </ROI>
    </OME>"""
    rows = parse_ome_xml(xml)
    assert len(rows) == 1


def test_malformed_xml_raises_parse_error():
    with pytest.raises(ParseError):
        parse_ome_xml(b"<OME><ROI unclosed")


def test_namespace_variation_still_parses():
    # Different OME schema version than the real fixture - local-name
    # matching (see _local_name) should handle this regardless.
    xml = b"""<?xml version="1.0"?>
    <OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2015-01">
      <ROI ID="ROI:0" Name="Old schema">
        <Union>
          <Ellipse ID="Shape:0" X="1" Y="2" RadiusX="3" RadiusY="4"/>
        </Union>
      </ROI>
    </OME>"""
    rows = parse_ome_xml(xml)
    assert len(rows) == 1
    assert rows[0]["shape_type"] == "Ellipse"
