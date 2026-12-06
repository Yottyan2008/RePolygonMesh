# RePolygonMesh

English | [日本語](README_jp.md)

Automatically restores left/right symmetry to a mesh whose two halves are split differently.

Even on a model built symmetrically, the direction in which quads and n-gons are split into
triangles (which diagonal is used) can differ between the left and right halves. RePolygonMesh is a
Blender extension that mirrors the split pattern of a chosen side (the source side) onto the other
side (the target side), so that the triangulation becomes symmetric.

- Supported versions: **Blender 5.2 LTS and later**
- License: GPL-3.0-or-later ([LICENSE](LICENSE))
- UI available in English and Japanese (follows Blender's language setting)

## Features

- **Already triangulated meshes**: finds places where the diagonals differ between the sides and
  replaces the target-side diagonals with the mirror image of the source side.
- **Meshes that still contain quads / n-gons**: triangulates the source side with the chosen method
  (Beauty / Fixed / Fixed Alternate / Shortest Diagonal / Longest Diagonal for quads, Beauty / Clip
  for n-gons) and mirrors those splits to the target side (Triangulate Symmetrically).
- **Sync Existing Splits** mode: aligns only the existing splits without triangulating anything new.
- Direction `+ → −` or `− → +`. The mirror axis is X / Y / Z in the object's local space (the mirror
  plane passes through the local origin).
- **Analyze Symmetry** (dry run): reports and selects faces whose split differs from the mirror side,
  without changing the mesh.
- Vertices and faces that cannot be matched are left as they are; their count is shown as a warning
  and they are selected so you can find them.
- **Symmetrize Weights**: using the same vertex mapping, mirrors the vertex-group weights of the source
  side to the target side. Left/right group names (`Arm.L` ↔ `Arm.R`, UE's `upperarm_l` ↔
  `upperarm_r`, …) are swapped automatically.
- Works in both Object Mode and Edit Mode (weights also in Weight Paint Mode), and supports undo and the
  *Adjust Last Operation* panel.

## Installation

1. Build the installable zip (either way):
   - Without Blender: `python tools/build_zip.py` → `dist/repolygonmesh-1.0.0.zip`
   - With Blender's official tool:
     `blender --command extension build --source-dir repolygonmesh --output-dir dist`
2. In Blender, open **Edit > Preferences > Get Extensions**, choose **Install from Disk…** from the
   **∨** menu at the top right and select the zip.
   (You can also drag and drop the zip onto the Blender window.)
3. Make sure "RePolygonMesh" is enabled.

## Usage

1. Select a mesh object in the 3D Viewport (Object Mode or Edit Mode).
2. Open the **RePolygonMesh** tab in the sidebar (**N** key).
3. Set the mirror axis, direction, mode and so on, then press **Symmetrize Split Pattern**.
   - To check first, press **Analyze Symmetry**: it reports and selects the differing places without
     changing anything.
4. In Edit Mode the operator is also available from the **Mesh** and **Face** menus
   (the sidebar settings are used as initial values there).
5. After running, you can change the settings and redo it in the *Adjust Last Operation* panel at the
   bottom left.
6. To symmetrize only the weights, press **Symmetrize Weights** (also in the Edit Mode *Mesh* menu and the
   Weight Paint *Weights* menu). To do it together with the split fix, enable **Also Symmetrize Weights**
   and then run **Symmetrize Split Pattern**.

In Object Mode all selected mesh objects are processed; in Edit Mode all objects being edited are
processed.

### Options

| Option | Description |
| --- | --- |
| Mirror Axis | Axis perpendicular to the mirror plane (local X / Y / Z). Default X. |
| Direction | `+ → −`: the + side is the source and the − side is changed. `− → +`: the opposite. |
| Mode | **Triangulate Symmetrically** (default): triangulate the source side's quads / n-gons, then mirror.<br>**Sync Existing Splits**: no triangulation, only align existing splits (if the source side is a quad, the target side is restored to a quad too). |
| Quad Method | How source-side quads are split (Beauty / Fixed / Fixed Alternate / Shortest Diagonal / Longest Diagonal). |
| N-gon Method | How source-side n-gons are split (Beauty / Clip). |
| Center Faces | What to do with faces crossing the mirror plane: **Keep** (default) or **Triangulate** (asymmetric). |
| Tolerance | Maximum distance between a mirrored vertex and its counterpart, and the distance counted as "on the plane". Default 0.0001. |
| Selected Only | Process only the selected faces (and their counterparts on the other side). |
| Select Problems | Select elements that could not be matched (default on). |
| Also Symmetrize Weights | Symmetrize weights after fixing the split pattern (default off). |
| Vertex Groups | **All Groups** (default) or **Active Group Only** (the active group and its left/right partner). |
| Create Missing Mirrored Groups | When the partner group does not exist and the source side has weights in that group, create the partner group (default on; creation is reported as a warning). |
| Near Distance | For vertices without a counterpart, look for a nearby vertex within this distance of the mirrored position (default 0.001; values below the tolerance are treated as the tolerance). |
| Weight Tolerance | Maximum weight difference for which a nearby vertex is considered to already have the mirrored weights (default 0.001). |

## Weight symmetrization

- Each target-side vertex receives the weights of its counterpart on the other side, with the
  left/right part of the group name swapped (weights of `Arm.L` go to `Arm.R`). Groups without a side
  (`spine_01`, `head`, …) are copied to the same group.
- For the affected groups, the target vertex's existing weights are removed before writing, so no stale
  weights that do not exist on the source side remain. The weight sum of each vertex equals that of the
  source vertex.
- Vertices on the mirror plane average each left/right pair (e.g. `Arm.L`=0.3, `Arm.R`=0.1 → both 0.2).
  Groups without a side are not changed.
- Locked vertex groups (weight lock) are not written to; their names are reported.
- The reported vertex count includes only vertices whose weights actually changed (differences of 1e-6
  or less count as unchanged and are not written back). If nothing changed, "Weights are already
  symmetric" is shown.
- Vertices without a counterpart are not changed. However, if a vertex within *Near Distance* of the
  mirrored position carries weights that match the mirrored weights within *Weight Tolerance*, the vertex
  is treated as already symmetric and excluded from the warning and selection. Otherwise the count is
  reported and the vertices are selected. When run together with the split-pattern fix, the warning
  about vertices without a counterpart is shown only once, by the split-pattern part (topologically they
  still have no counterpart, so they are not excluded by the weight proximity check).
- Left/right names are detected with Blender's own `bpy.utils.flip_name` (including `.L`/`_R`/`-L`,
  `L.`/`R_` prefixes, `Left`/`Right` and UE4/5 lower-case `_l`/`_r` suffixes), plus side tokens inside the
  name (`foot_l_ik`, MetaHuman `FACIAL_L_Eye`, Character Creator `CC_Base_L_Thigh`) and namespaced names
  (Mixamo `mixamorig:LeftHand`). A pair is only formed when a group with the flipped name actually exists.

## How it works

1. Each vertex is mirrored in local space and its counterpart on the other side is looked up with a
   KD-tree (only one-to-one matches within the tolerance are used). Vertices on the plane
   (|coordinate| ≤ tolerance) are their own counterpart.
2. It finds the target-side edges whose mirror edge does not exist on the source side (= "wrong
   diagonals") and the source-side edges whose mirror edge does not exist on the target side
   (= "missing diagonals").
3. Joining the faces adjacent to each of those edges yields "regions" that are mirror images of each
   other (corresponding to the original quads / n-gons). The outlines of the regions always match on both
   sides; regions whose outline does not match, that have holes or interior vertices, etc. are skipped
   and reported.
   Faces that are already symmetric (every vertex has a counterpart and the mirrored vertices form an
   existing face) are never included in the warning count or the problem selection.
4. Where corresponding regions have different internal diagonals, the target-side region is merged into
   a single face and split again along the mirror image of the source-side diagonals. No vertices are
   ever added or removed, and outline edges are not changed.

In *Triangulate Symmetrically* mode the source-side faces are triangulated before this. Symmetric n-gons
crossing the mirror plane that have two vertices on the plane are cut in two along the plane before
being triangulated.

## Preserved data

| Data | Status |
| --- | --- |
| Vertices (position, count, order), shape keys, vertex groups, vertex attributes | Unchanged (vertices are never moved, added or removed; weights change only with *Also Symmetrize Weights*) |
| UV maps, color attributes and other face-corner data | Preserved (taken from the original corner of the same vertex) |
| Material index, smooth / flat | Preserved (taken from the original target-side face) |
| Seam, sharp, crease etc. of outline edges | Preserved |
| Attributes of newly created diagonal edges | Copied from the corresponding source-side diagonal (seam, sharp, crease, bevel weight, …) |
| Custom split normals | Preserved (the original normals are set again afterwards; in Edit Mode with custom normals the operator temporarily switches to Object Mode internally) |

## Limitations and notes

- **Faces crossing the mirror plane** (such as a strip of quads along the center) cannot be split
  symmetrically without adding vertices, so they are kept and their count is reported (choose
  *Center Faces: Triangulate* to triangulate them asymmetrically). Asymmetric center faces that are
  already triangulated cannot be fixed either and are reported and selected.
- Meshes whose center vertices are duplicated on the left and right (not merged) are not supported.
  Merge them first, e.g. with *Merge by Distance*.
- Regions whose outline itself (the boundary of the quad / n-gon) differs between the sides, regions with
  interior vertices (radial splits etc.) and non-manifold edges are skipped and reported.
- If the triangles of one target-side quad have different materials or UVs (e.g. a seam inside the
  quad), one of the values is used when they are merged.
- Edge attributes set on removed diagonals are lost (new diagonals copy them from the source side).
- Hidden faces are not processed. The object transform is ignored; everything is evaluated in local
  space.
- With *Select Problems* on, the selection is replaced when there are problems.
- Weight symmetrization only handles vertex-group weights (armature bones and other attributes are not
  changed). Left/right pairs are detected by name only; when no group with the flipped name exists and
  *Create Missing Mirrored Groups* is off, the group is skipped and reported. One-sided groups without
  weights on the source side are not touched.
- Rough speed: for a mesh of about 180k triangles, analysis takes about 1 s and fixing 4–5 s (measured in
  the test environment).

## Development and tests

Tests run against the `bpy` module from PyPI (Blender 5.2). They also run automatically on GitHub Actions
for every push and pull request.

```sh
uv venv .venv --python 3.13
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest tests
```

The tests generate meshes in code, deliberately split the two sides differently, and run the operators on
every mirror axis, in both directions and in Object Mode / Edit Mode. They check that the edge topology
becomes an exact mirror image, that UVs, colors, materials, shape keys, custom normals etc. are
preserved, and that the zip installs as a Blender extension.

### Releasing

Releases are built by GitHub Actions (`.github/workflows/release.yml`):

1. Set the new `version` in `repolygonmesh/blender_manifest.toml` and, optionally, add release notes as
   `.github/release-notes/v<version>.md` (otherwise notes are generated from the merged pull requests).
2. Merge that into `main`, then either push the tag `v<version>` or run **Actions > Release > Run workflow**.
3. The workflow runs the tests, builds `repolygonmesh-<version>.zip`, and publishes the release with the
   zip attached and its SHA-256 in the notes.

## File layout

```
repolygonmesh/            The extension itself (its contents become the zip)
  LICENSE                 Full GPL-3.0 text (shipped in the zip; identical to the root LICENSE)
  blender_manifest.toml   Extension manifest
  __init__.py             Registration
  core.py                 Algorithm (bmesh only, no UI)
  weights.py              Weight symmetrization (bmesh deform layer)
  naming.py               Left/right name flipping (flip_name + UE / MetaHuman / Mixamo)
  operators.py            Operators (symmetrize / analyze)
  properties.py           Property definitions (sidebar settings, shared by operators)
  ui.py                   Sidebar panel and menus
  translations.py         Japanese translations
tools/build_zip.py        Builds the installable zip without Blender
tests/                    pytest tests
.github/workflows/        GitHub Actions (tests, release build)
.github/release-notes/    Release notes per version
LICENSE                   Full GPL-3.0 text
README.md / README_jp.md  English / Japanese README
```

## License

Copyright (C) 2026 Yottyan2008

This program is free software: you can redistribute it and/or modify it under the terms of the GNU
General Public License as published by the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful, but **WITHOUT ANY WARRANTY**; without even
the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See [LICENSE](LICENSE) for
the full text of the GNU General Public License.
