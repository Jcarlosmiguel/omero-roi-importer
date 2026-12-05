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

"""Tests for views.py - no real OMERO server/login involved, same
approach as omero-duplicator's own tests: both login_required and
render_response use functools.update_wrapper, so __wrapped__ chains back
to the actual view function.

The one real bug this project's own manual end-to-end testing caught
(missing conn.SERVICE_OPTS.setOmeroGroup() before saving new objects -
see the comment in commit_rois) is exactly the kind of thing these
tests can't catch on their own, since conn is mocked - kept here as a
reminder that this suite covers the view's own branching logic, not
OMERO server-side permission behaviour, which still needs a real
server to verify (as it was, this session).
"""

import json
from unittest.mock import MagicMock, patch
from urllib.parse import urlencode

from django.http import QueryDict

from omero_roi_importer import views

FIXTURE_ROWS_XML_B = b"""<?xml version="1.0"?>
<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">
  <ROI ID="ROI:0" Name="Row zero">
    <Union>
      <Point ID="Shape:0" X="1" Y="2" Text="Row zero"/>
    </Union>
  </ROI>
  <ROI ID="ROI:1" Name="Row one, a mask">
    <Union>
      <Mask ID="Shape:1" X="0" Y="0" Width="1" Height="1"/>
    </Union>
  </ROI>
</OME>"""


class FakeUploadedFile:
    def __init__(self, data, name="upload.xml"):
        self._data = data
        self.name = name

        self.size = len(data)

    def read(self, size=-1):
        return self._data if size is None or size < 0 else self._data[:size]


class FakeRequest:
    def __init__(self, get_params=None, post_params=None, files=None):
        self.GET = get_params or {}
        self.POST = post_params if post_params is not None else QueryDict()
        self.FILES = files or {}


def unwrap(view):
    while hasattr(view, "__wrapped__"):
        view = view.__wrapped__
    return view


raw_index = unwrap(views.index)
raw_preview_rois = unwrap(views.preview_rois)
raw_commit_rois = unwrap(views.commit_rois)


def make_post(fields):
    """fields: {name: value_or_list_of_values} -> an immutable QueryDict,
    same as what Django actually hands a view for request.POST."""
    return QueryDict(urlencode(fields, doseq=True))


def fake_image(image_id=51, name="test 41.ome.tif", group_id=0):
    image = MagicMock()
    image.getId.return_value = image_id
    image.getName.return_value = name
    image.getDetails.return_value.getGroup.return_value.getId.return_value = (
        group_id
    )
    return image


# --- index() -----------------------------------------------------------

def test_index_prefills_obj_id_from_open_with_launch():
    request = FakeRequest(get_params={"obj_id": "51"})
    context = raw_index(request, conn=None)
    assert context["obj_id"] == "51"


def test_index_blank_without_obj_id():
    request = FakeRequest()
    context = raw_index(request, conn=None)
    assert context["obj_id"] == ""


# --- preview_rois() ------------------------------------------------------

def test_preview_rejects_invalid_image_id():
    conn = MagicMock()
    request = FakeRequest(post_params=make_post({"obj_id": "not-a-number"}))
    context = raw_preview_rois(request, conn=conn)
    assert "error" in context


def test_preview_rejects_missing_image():
    conn = MagicMock()
    conn.getObject.return_value = None
    request = FakeRequest(post_params=make_post({"obj_id": "999"}))
    context = raw_preview_rois(request, conn=conn)
    assert "not found" in context["error"]


def test_preview_requires_xml_file():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    request = FakeRequest(post_params=make_post({"obj_id": "51"}), files={})
    context = raw_preview_rois(request, conn=conn)
    assert "error" in context


def test_preview_rejects_unparseable_xml():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    request = FakeRequest(
        post_params=make_post({"obj_id": "51"}),
        files={"xml_file": FakeUploadedFile(b"<not valid")},
    )
    context = raw_preview_rois(request, conn=conn)
    assert "Could not parse" in context["error"]


def test_preview_rejects_xml_with_no_rois():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    request = FakeRequest(
        post_params=make_post({"obj_id": "51"}),
        files={"xml_file": FakeUploadedFile(
            b'<?xml version="1.0"?><OME '
            b'xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">'
            b'</OME>'
        )},
    )
    context = raw_preview_rois(request, conn=conn)
    assert "No <ROI>" in context["error"]


def test_preview_builds_rows_and_provenance():
    conn = MagicMock()
    conn.getObject.return_value = fake_image(name="test 41.ome.tif")
    conn.getQueryService.return_value.projection.return_value = []
    request = FakeRequest(
        post_params=make_post({"obj_id": "51"}),
        files={"xml_file": FakeUploadedFile(
            FIXTURE_ROWS_XML_B, name="annotations 41.ome.xml"
        )},
    )
    context = raw_preview_rois(request, conn=conn)

    assert len(context["rows"]) == 2
    assert context["rows"][0]["idx"] == 0
    assert context["rows"][0]["supported"] is True
    assert context["rows"][1]["supported"] is False
    assert json.loads(context["rows"][0]["geometry_json"]) == {
        "X": "1", "Y": "2"
    }
    assert context["image_name"] == "test 41.ome.tif"
    # No source file uploaded - falls back to the filename heuristic,
    # and "41" appears in both the image name and the xml filename.
    assert context["provenance"]["status"] == "heuristic_match"


# --- commit_rois() -------------------------------------------------------

def test_commit_rejects_invalid_image_id():
    request = FakeRequest(post_params=make_post({"obj_id": "abc"}))
    context = raw_commit_rois(request, conn=MagicMock())
    assert "error" in context


def test_commit_sets_group_context_from_target_image():
    conn = MagicMock()
    image = fake_image(group_id=7)
    conn.getObject.return_value = image
    request = FakeRequest(post_params=make_post({"obj_id": "51"}))
    raw_commit_rois(request, conn=conn)
    conn.SERVICE_OPTS.setOmeroGroup.assert_called_once_with(7)


def test_commit_with_nothing_included_reports_error():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    request = FakeRequest(post_params=make_post({
        "obj_id": "51",
        "row_id": ["0"],
        "shape_type_0": "Point",
        "geometry_0": json.dumps({"X": "1", "Y": "2"}),
        "label_0": "not included",
        # include_0 deliberately absent - a real unchecked checkbox
        # simply isn't submitted at all.
    }))
    context = raw_commit_rois(request, conn=conn)
    assert "no rows were marked Include" in context["error"]
    conn.getUpdateService.return_value.saveArray.assert_not_called()


def test_commit_skips_unsupported_shape_type_defensively():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    request = FakeRequest(post_params=make_post({
        "obj_id": "51",
        "row_id": ["0"],
        "shape_type_0": "Mask",
        "geometry_0": "{}",
        "label_0": "sneaky include on an unsupported type",
        "include_0": "1",
    }))
    context = raw_commit_rois(request, conn=conn)
    assert "unsupported shape type" in context["error"]
    conn.getUpdateService.return_value.saveArray.assert_not_called()


def test_commit_rejects_corrupted_geometry():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    request = FakeRequest(post_params=make_post({
        "obj_id": "51",
        "row_id": ["0"],
        "shape_type_0": "Point",
        "geometry_0": "{not valid json",
        "label_0": "x",
        "include_0": "1",
    }))
    context = raw_commit_rois(request, conn=conn)
    assert "Corrupted row data" in context["error"]


def test_commit_saves_only_included_rows_with_edited_label():
    conn = MagicMock()
    conn.getObject.return_value = fake_image(image_id=51, name="Slide")
    request = FakeRequest(post_params=make_post({
        "obj_id": "51",
        "row_id": ["0", "1"],
        "shape_type_0": "Point",
        "geometry_0": json.dumps({"X": "1", "Y": "2"}),
        "label_0": "edited label",
        "include_0": "1",
        "shape_type_1": "Point",
        "geometry_1": json.dumps({"X": "3", "Y": "4"}),
        "label_1": "not included",
        # include_1 absent - unchecked.
    }))

    with patch.object(views, "RoiI") as mock_roi_cls, patch.object(
        views, "ImageI"
    ) as mock_image_cls:
        mock_roi = MagicMock()
        mock_roi_cls.return_value = mock_roi
        context = raw_commit_rois(request, conn=conn)

    assert mock_roi_cls.call_count == 1
    mock_image_cls.assert_called_once_with(51, False)
    mock_roi.addShape.assert_called_once()
    conn.getUpdateService.return_value.saveArray.assert_called_once_with(
        [mock_roi], conn.SERVICE_OPTS
    )
    assert "Imported 1 ROI(s) into Image 51 (Slide)." == context["success"]


def test_commit_reports_save_failure():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    conn.getUpdateService.return_value.saveArray.side_effect = RuntimeError(
        "server exploded"
    )
    request = FakeRequest(post_params=make_post({
        "obj_id": "51",
        "row_id": ["0"],
        "shape_type_0": "Point",
        "geometry_0": json.dumps({"X": "1", "Y": "2"}),
        "label_0": "x",
        "include_0": "1",
    }))
    context = raw_commit_rois(request, conn=conn)
    # The page says the save failed; the server's own message stays in
    # the log.
    assert "couldn't save" in context["error"]
    assert "server exploded" not in context["error"]


# --- limits and error handling ------------------------------------------

def _preview(xml_bytes, monkeypatch=None, files_extra=None):
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    files = {"xml_file": FakeUploadedFile(xml_bytes)}
    files.update(files_extra or {})
    request = FakeRequest(post_params=make_post({"obj_id": "51"}), files=files)
    return raw_preview_rois(request, conn=conn)


def test_image_id_with_non_ascii_digits_is_rejected_not_crashed():
    conn = MagicMock()
    request = FakeRequest(post_params=make_post({"obj_id": "\u00b2"}))
    context = raw_preview_rois(request, conn=conn)
    assert "valid numeric" in context["error"]
    conn.getObject.assert_not_called()


def test_preview_rejects_oversized_xml(monkeypatch):
    monkeypatch.setattr(views, "MAX_XML_BYTES", 64)
    context = _preview(FIXTURE_ROWS_XML_B)
    assert "larger than" in context["error"]
    assert "rows" not in context


def test_preview_rejects_oversized_source_file(monkeypatch):
    monkeypatch.setattr(views, "MAX_SOURCE_BYTES", 4)
    context = _preview(
        FIXTURE_ROWS_XML_B,
        files_extra={"source_file": FakeUploadedFile(b"0123456789")},
    )
    assert "source file is larger" in context["error"]


def test_preview_rejects_too_many_shapes(monkeypatch):
    monkeypatch.setattr(views, "MAX_ROWS", 1)
    context = _preview(FIXTURE_ROWS_XML_B)
    assert "limit" in context["error"]


def test_preview_reports_entity_expansion_cleanly():
    bomb = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>
<OME><ROI ID="ROI:0" Name="&b;"><Union>
<Point X="1" Y="2"/></Union></ROI></OME>"""
    context = _preview(bomb)
    assert "not accepted" in context["error"]
    assert "rows" not in context


def _commit(fields, monkeypatch=None):
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    request = FakeRequest(post_params=make_post(fields))
    return raw_commit_rois(request, conn=conn), conn


def test_commit_rejects_too_many_rows(monkeypatch):
    monkeypatch.setattr(views, "MAX_ROWS", 2)
    context, conn = _commit({"obj_id": "51", "row_id": ["0", "1", "2"]})
    assert "Too many rows" in context["error"]
    conn.getUpdateService.return_value.saveArray.assert_not_called()


def test_commit_rejects_geometry_that_is_not_an_object():
    context, conn = _commit({
        "obj_id": "51", "row_id": ["0"], "include_0": "1",
        "shape_type_0": "Point", "label_0": "x", "geometry_0": "[1, 2]",
    })
    assert "Corrupted row data" in context["error"]
    conn.getUpdateService.return_value.saveArray.assert_not_called()


def test_commit_rejects_missing_or_non_numeric_geometry():
    bad = ({"X": "1"}, {"X": "abc", "Y": "2"}, {"X": None, "Y": "2"})
    for geometry in bad:
        context, conn = _commit({
            "obj_id": "51", "row_id": ["0"], "include_0": "1",
            "shape_type_0": "Point", "label_0": "x",
            "geometry_0": json.dumps(geometry),
        })
        assert "Corrupted row data" in context["error"], geometry
        conn.getUpdateService.return_value.saveArray.assert_not_called()


def test_commit_save_failure_does_not_show_server_detail():
    conn = MagicMock()
    conn.getObject.return_value = fake_image()
    conn.getUpdateService.return_value.saveArray.side_effect = RuntimeError(
        "internal detail /srv/path"
    )
    request = FakeRequest(post_params=make_post({
        "obj_id": "51", "row_id": ["0"], "include_0": "1",
        "shape_type_0": "Point", "label_0": "x",
        "geometry_0": json.dumps({"X": "1", "Y": "2"}),
    }))
    context = raw_commit_rois(request, conn=conn)
    assert "couldn't save" in context["error"]
    assert "internal detail" not in context["error"]
