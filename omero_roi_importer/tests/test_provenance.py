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

"""Tests for provenance.py. Only imports omero for typing/query building
(omero.sys.ParametersI) - not because it needs a live server for most of
this module's own logic, hence the light mocking here rather than
anything heavier."""

import hashlib
from unittest.mock import MagicMock

from omero_roi_importer.provenance import (
    check_provenance,
    filename_heuristic_match,
    sha1_of_uploaded_file,
    target_image_hashes,
)


class FakeUploadedFile:
    """Enough of Django's UploadedFile interface for sha1_of_uploaded_file -
    chunked reading, same as a real multipart upload."""

    def __init__(self, data, chunk_size=8):
        self._data = data
        self._chunk_size = chunk_size

    def chunks(self):
        for i in range(0, len(self._data), self._chunk_size):
            yield self._data[i:i + self._chunk_size]


def test_sha1_of_uploaded_file_matches_hashlib():
    data = b"some slide bytes, pretend this is much bigger"
    expected = hashlib.sha1(data).hexdigest()
    assert sha1_of_uploaded_file(FakeUploadedFile(data)) == expected


def test_target_image_hashes_queries_via_fileset():
    conn = MagicMock()
    conn.getQueryService.return_value.projection.return_value = [
        [MagicMock(val="abc123")],
        [MagicMock(val="def456")],
    ]
    hashes = target_image_hashes(conn, 51)
    assert hashes == {"abc123", "def456"}


def test_target_image_hashes_skips_none_rows():
    conn = MagicMock()
    conn.getQueryService.return_value.projection.return_value = [
        [None],
        [MagicMock(val="abc123")],
    ]
    assert target_image_hashes(conn, 51) == {"abc123"}


def test_filename_heuristic_match_true():
    assert filename_heuristic_match(
        "test 41.ome.tif", "annotations 41.ome.xml"
    ) is True


def test_filename_heuristic_match_false():
    assert filename_heuristic_match(
        "test 41.ome.tif", "annotations 99.ome.xml"
    ) is False


def test_filename_heuristic_match_none_when_no_number():
    assert filename_heuristic_match(
        "no digits here", "annotations.xml"
    ) is None
    assert filename_heuristic_match("image 41", "no digits here") is None


def test_check_provenance_hash_match():
    conn = MagicMock()
    conn.getQueryService.return_value.projection.return_value = [
        [MagicMock(val="matching-hash")],
    ]
    image = MagicMock()
    image.getId.return_value = 51

    source_file = FakeUploadedFile(b"x")
    real_hash = sha1_of_uploaded_file(FakeUploadedFile(b"x"))
    conn.getQueryService.return_value.projection.return_value = [
        [MagicMock(val=real_hash)],
    ]

    result = check_provenance(conn, image, "annotations.xml", source_file)
    assert result["status"] == "match"
    assert "51" in result["message"]


def test_check_provenance_hash_mismatch():
    conn = MagicMock()
    conn.getQueryService.return_value.projection.return_value = [
        [MagicMock(val="totally-different-hash")],
    ]
    image = MagicMock()
    image.getId.return_value = 51

    result = check_provenance(
        conn, image, "annotations.xml", FakeUploadedFile(b"x")
    )
    assert result["status"] == "mismatch"


def test_check_provenance_falls_back_to_heuristic_match():
    image = MagicMock()
    image.getName.return_value = "test 41.ome.tif"

    result = check_provenance(
        MagicMock(), image, "annotations 41.ome.xml", None
    )
    assert result["status"] == "heuristic_match"


def test_check_provenance_falls_back_to_heuristic_mismatch():
    image = MagicMock()
    image.getName.return_value = "test 41.ome.tif"

    result = check_provenance(
        MagicMock(), image, "annotations 99.ome.xml", None
    )
    assert result["status"] == "heuristic_mismatch"


def test_check_provenance_unknown_when_nothing_to_compare():
    image = MagicMock()
    image.getName.return_value = "no digits"

    result = check_provenance(MagicMock(), image, "no digits either", None)
    assert result["status"] == "unknown"
