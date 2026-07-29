//
// Copyright (c) 2026 Joao Miguel.
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as
// published by the Free Software Foundation, either version 3 of the
// License, or (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <http://www.gnu.org/licenses/>.
//

// Registers the ROI Importer as an "Open with..." option in the webclient
// tree, for a single selected Image only (ROIs apply to one image, unlike
// omero-duplicator's Dataset/Image/Project scope).
OME.setOpenWithUrlProvider("omero_roi_importer", function(selected, url) {
    if (!selected || selected.length !== 1 || selected[0].type !== "image") {
        return url;
    }
    return url + "?obj_id=" + selected[0].id;
});
