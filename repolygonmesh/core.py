# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Core algorithm of RePolygonMesh (no UI, no operator code).

The algorithm works on a :class:`bmesh.types.BMesh` and makes the way polygons
are split into triangles on the *target* half of a mirror-symmetric mesh match
the *source* half.

Outline
-------
1.  Every vertex is classified as being on the ``+`` side, on the ``-`` side or
    on the mirror plane (``|coord| <= tolerance``).  A KD-tree finds the mirror
    partner of every off-plane vertex.  Plane vertices map to themselves.
    Ambiguous or non-mutual matches are treated as *unmatched*.
2.  Using the vertex map, every target edge is checked for a mirror edge on the
    source side and vice versa.  Target edges without a mirror are "wrong
    splits" (W), source edges without a mirror are "missing splits" (M).
3.  Target faces are merged across W edges into regions, source faces across M
    edges.  Because both halves refine the same graph of common edges, the
    regions on both sides correspond one to one and their outlines are mirror
    images of each other.  Regions must be simple polygons (a disk without
    interior vertices); everything else is reported and left untouched.
4.  For every matched pair whose internal edges differ, the target region is
    joined into one polygon (``bmesh.utils.face_join``) and split again along
    the mirrored internal edges of the source region
    (``bmesh.utils.face_split``).  No vertex is created or removed, the outline
    is never touched and corner data (UVs, colours, ...) is carried over from
    the original corners.

In "triangulate" mode the source half is triangulated first (with the chosen
quad/n-gon method), and faces straddling the mirror plane that can be cut
symmetrically along two on-plane vertices are cut first.  Then step 1-4 runs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import bmesh
from mathutils import Vector
from mathutils.kdtree import KDTree

SIDE_PLANE = 0

FACE_PLANE = 0
FACE_SOURCE = 1
FACE_TARGET = 2
FACE_CENTER = 3

QUAD_METHODS = ("BEAUTY", "FIXED", "ALTERNATE", "SHORT_EDGE", "LONG_EDGE")
NGON_METHODS = ("BEAUTY", "EAR_CLIP")


@dataclass
class Settings:
    axis: int = 0  # 0 = X, 1 = Y, 2 = Z (object local space)
    direction: str = "POS_TO_NEG"  # source side -> target side
    tolerance: float = 1e-4
    mode: str = "SYNC"  # "SYNC" or "TRIANGULATE"
    quad_method: str = "BEAUTY"
    ngon_method: str = "BEAUTY"
    center_faces: str = "KEEP"  # "KEEP" or "TRIANGULATE"
    selected_only: bool = False
    dry_run: bool = False

    @property
    def source_sign(self) -> int:
        return 1 if self.direction == "POS_TO_NEG" else -1


@dataclass
class Result:
    fixed_regions: int = 0
    """Target regions whose split pattern was rebuilt (or would be, in dry run)."""
    triangulated_faces: int = 0
    """Source faces that were triangulated (triangulate mode)."""
    center_split_faces: int = 0
    """Faces crossing the plane that were cut symmetrically along the plane."""
    center_triangulated_faces: int = 0
    """Faces crossing the plane that were triangulated (possibly asymmetric)."""
    center_kept_faces: int = 0
    """Faces crossing the plane left as n-gons/quads in triangulate mode."""
    unmatched_verts: list = field(default_factory=list)
    problem_faces: list = field(default_factory=list)
    """Faces that could not be matched with the other side (left unchanged)."""
    center_asym_faces: list = field(default_factory=list)
    """Faces crossing the mirror plane that are not symmetric (cannot be fixed)."""
    center_kept_list: list = field(default_factory=list)
    changed_faces: list = field(default_factory=list)
    """Faces created by the rebuild (only valid when not a dry run)."""
    mismatched_faces: list = field(default_factory=list)
    """Target faces that differ from the mirror side (filled in dry run)."""
    changed_selected: list = field(default_factory=list)
    """For every entry of ``changed_faces``: was the original region selected."""

    @property
    def changed(self) -> bool:
        return bool(
            self.fixed_regions or self.triangulated_faces or self.center_split_faces
            or self.center_triangulated_faces
        )

    @property
    def problem_count(self) -> int:
        return len(self.unmatched_verts) + len(self.problem_faces) + len(self.center_asym_faces)

    def merge(self, other: "Result") -> None:
        self.fixed_regions += other.fixed_regions
        self.triangulated_faces += other.triangulated_faces
        self.center_split_faces += other.center_split_faces
        self.center_triangulated_faces += other.center_triangulated_faces
        self.center_kept_faces += other.center_kept_faces
        self.unmatched_verts += other.unmatched_verts
        self.problem_faces += other.problem_faces
        self.center_asym_faces += other.center_asym_faces
        self.center_kept_list += other.center_kept_list
        self.changed_faces += other.changed_faces
        self.mismatched_faces += other.mismatched_faces
        self.changed_selected += other.changed_selected


def _ekey(a: int, b: int) -> tuple:
    return (a, b) if a < b else (b, a)


# ---------------------------------------------------------------------------
# Vertex mirror map
# ---------------------------------------------------------------------------

class MirrorMap:
    """Side classification and mirror partner of every vertex (by index)."""

    def __init__(self, coords, axis: int, tolerance: float):
        n = len(coords)
        self.axis = axis
        self.tolerance = tolerance
        side = [0] * n
        for i, co in enumerate(coords):
            c = co[axis]
            if abs(c) <= tolerance:
                side[i] = SIDE_PLANE
            else:
                side[i] = 1 if c > 0.0 else -1
        self.side = side

        kd = KDTree(max(n, 1))
        for i, co in enumerate(coords):
            kd.insert(co, i)
        kd.balance()
        self.kd = kd
        self.coords = coords

        mirror = [-1] * n
        for i, co in enumerate(coords):
            s = side[i]
            if s == SIDE_PLANE:
                mirror[i] = i
                continue
            p = Vector(co)
            p[axis] = -p[axis]
            candidates = [idx for (_co, idx, _d) in kd.find_range(p, tolerance) if side[idx] == -s]
            if len(candidates) == 1:
                mirror[i] = candidates[0]
        # Only keep mutual (one-to-one) matches.
        for i in range(n):
            j = mirror[i]
            if j >= 0 and j != i and mirror[j] != i:
                mirror[i] = -1
        for i in range(n):
            j = mirror[i]
            if j >= 0 and mirror[j] != i:
                mirror[i] = -1
        self.mirror = mirror

    def edge_key(self, a: int, b: int):
        ma, mb = self.mirror[a], self.mirror[b]
        if ma < 0 or mb < 0:
            return None
        return _ekey(ma, mb)


def _vert_coords(bm, coord_layer=None):
    if coord_layer is None:
        return [v.co.copy() for v in bm.verts]
    return [v[coord_layer].copy() for v in bm.verts]


def _classify(vids, side, src, tgt):
    """Classify a face/edge given the indices of its vertices."""
    has_src = has_tgt = False
    for i in vids:
        s = side[i]
        if s == src:
            has_src = True
        elif s == tgt:
            has_tgt = True
    if has_src and has_tgt:
        return FACE_CENTER
    if has_tgt:
        return FACE_TARGET
    if has_src:
        return FACE_SOURCE
    return FACE_PLANE


def _face_edge_keys(fv):
    n = len(fv)
    return [_ekey(fv[k], fv[(k + 1) % n]) for k in range(n)]


class _MeshTables:
    """Plain Python snapshot of the face topology (much faster than BMesh access)."""

    def __init__(self, bm):
        self.faces = bm.faces
        self.fv = [tuple(v.index for v in f.verts) for f in bm.faces]
        self.hide = [f.hide for f in bm.faces]
        self.edge_keys = set()
        for fv in self.fv:
            self.edge_keys.update(_face_edge_keys(fv))
        self.vset_to_face = {}
        for i, fv in enumerate(self.fv):
            self.vset_to_face.setdefault(frozenset(fv), i)
        # edge key -> faces using it
        self.edge_faces = None

    def build_edge_faces(self, face_ids):
        ef = {}
        for i in face_ids:
            for k in _face_edge_keys(self.fv[i]):
                ef.setdefault(k, []).append(i)
        self.edge_faces = ef


# ---------------------------------------------------------------------------
# Regions
# ---------------------------------------------------------------------------

class _UnionFind:
    def __init__(self):
        self.parent = {}

    def add(self, x):
        self.parent.setdefault(x, x)

    def find(self, x):
        p = self.parent
        root = x
        while p[root] != root:
            root = p[root]
        while p[x] != root:
            p[x], x = root, p[x]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


class Region:
    """A group of faces of one side joined across mirror-less edges."""

    __slots__ = ("faces", "internal", "boundary", "valid", "key")

    def __init__(self, faces):
        self.faces = faces  # face indices
        self.internal = []  # edge keys (vertex index pairs)
        self.boundary = []  # edge keys
        self.valid = False
        self.key = None


def _analyse_region(region: Region, fv) -> None:
    """Fill internal/boundary edges and check the region is a simple polygon
    (a disk whose vertices all lie on its single outline)."""
    if len(region.faces) == 1:
        region.boundary = _face_edge_keys(fv[region.faces[0]])
        region.valid = True
        return
    count = {}
    verts = set()
    for i in region.faces:
        for k in _face_edge_keys(fv[i]):
            count[k] = count.get(k, 0) + 1
        verts.update(fv[i])
    region.internal = [k for k, c in count.items() if c == 2]
    region.boundary = [k for k, c in count.items() if c == 1]
    if any(c > 2 for c in count.values()):
        return
    if len(region.internal) != len(region.faces) - 1:
        return
    adj = {}
    for a, b in region.boundary:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    if set(adj) != verts or any(len(n) != 2 for n in adj.values()):
        return
    if len(region.boundary) != len(verts):
        return
    start = next(iter(adj))
    prev, cur, steps = None, start, 0
    while True:
        n0, n1 = adj[cur]
        nxt = n0 if n0 != prev else n1
        prev, cur = cur, nxt
        steps += 1
        if cur == start or steps > len(region.boundary):
            break
    if steps != len(region.boundary):
        return
    region.valid = True


def _build_regions(face_ids, joins, fv):
    uf = _UnionFind()
    for i in face_ids:
        uf.add(i)
    for a, b in joins:
        uf.union(a, b)
    groups = {}
    for i in face_ids:
        groups.setdefault(uf.find(i), []).append(i)
    regions = []
    for group in groups.values():
        r = Region(group)
        _analyse_region(r, fv)
        regions.append(r)
    return regions


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def _scope_set(bm, mm: MirrorMap, settings: Settings):
    """Vertex indices inside the working scope (``None`` = everything)."""
    if not settings.selected_only:
        return None
    sel = {v.index for v in bm.verts if v.select}
    scope = set(sel)
    for i in sel:
        j = mm.mirror[i]
        if j >= 0:
            scope.add(j)
    return scope


def _in_scope(i, tables, scope):
    if tables.hide[i]:
        return False
    if scope is None:
        return True
    return all(v in scope for v in tables.fv[i])


def _index_all(bm):
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.index_update()
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()


def _triangulate_pass(bm, mm: MirrorMap, settings: Settings, result: Result):
    """Triangulate mode: cut centre faces along the plane and triangulate the source half."""
    src = settings.source_sign
    tgt = -src
    side = mm.side
    mirror = mm.mirror
    scope = _scope_set(bm, mm, settings)
    tables = _MeshTables(bm)
    fv = tables.fv
    faces = bm.faces

    center_ngons = []
    to_tri = []
    to_cut = []
    for i, vids in enumerate(fv):
        n = len(vids)
        if n <= 3 or not _in_scope(i, tables, scope):
            continue
        cls = _classify(vids, side, src, tgt)
        if cls == FACE_CENTER:
            # Faces crossing the plane: cut symmetrically along two plane vertices.
            mirrored = [mirror[x] for x in vids]
            symmetric = all(m >= 0 for m in mirrored) and set(mirrored) == set(vids)
            plane_pos = [k for k, x in enumerate(vids) if side[x] == SIDE_PLANE]
            if symmetric and len(plane_pos) == 2 and (plane_pos[1] - plane_pos[0]) % n not in (1, n - 1):
                to_cut.append((i, vids[plane_pos[0]], vids[plane_pos[1]]))
            else:
                center_ngons.append(i)
        elif cls == FACE_SOURCE:
            # Only source faces whose outline exists mirrored on the target side.
            ok = True
            for a, b in _face_edge_keys(vids):
                k = mm.edge_key(a, b)
                if k is None or k not in tables.edge_keys:
                    ok = False
                    break
            if ok:
                to_tri.append(i)

    if settings.dry_run:
        result.center_split_faces += len(to_cut)
        return

    # Resolve every element before modifying: the lookup tables become stale.
    verts = list(bm.verts)
    tri_faces = [faces[i] for i in to_tri]
    remaining = [faces[i] for i in center_ngons]
    for face, a, b in [(faces[i], a, b) for i, a, b in to_cut]:
        new_face, _loop = bmesh.utils.face_split(face, verts[a], verts[b])
        if new_face is None:
            remaining.append(face)
            continue
        result.center_split_faces += 1
        # The halves lie on either side; the source half is triangulated below.
        for f in (face, new_face):
            if len(f.verts) > 3 and _classify([v.index for v in f.verts], side, src, tgt) == FACE_SOURCE:
                tri_faces.append(f)

    if tri_faces:
        bmesh.ops.triangulate(
            bm, faces=tri_faces, quad_method=settings.quad_method, ngon_method=settings.ngon_method
        )
        result.triangulated_faces += len(tri_faces)

    if settings.center_faces == "TRIANGULATE":
        if remaining:
            bmesh.ops.triangulate(
                bm, faces=remaining, quad_method=settings.quad_method, ngon_method=settings.ngon_method
            )
            result.center_triangulated_faces += len(remaining)
    else:
        result.center_kept_faces += len(remaining)
        result.center_kept_list += remaining


def process(bm, settings: Settings, coord_layer=None) -> Result:
    """Run RePolygonMesh on ``bm``.

    :param coord_layer: optional shape-key layer whose coordinates are used for
        the vertex matching (used in Edit Mode when a non-basis shape key is
        active, so matching always happens on the basis shape).
    """
    result = Result()
    _index_all(bm)
    coords = _vert_coords(bm, coord_layer)
    mm = MirrorMap(coords, settings.axis, settings.tolerance)

    if settings.mode == "TRIANGULATE":
        _triangulate_pass(bm, mm, settings, result)
        _index_all(bm)  # vertices are never added or removed, so ``mm`` stays valid

    _sync_pass(bm, mm, settings, result)
    return result


def _sync_pass(bm, mm: MirrorMap, settings: Settings, result: Result) -> None:
    src = settings.source_sign
    tgt = -src
    side = mm.side
    mirror = mm.mirror
    scope = _scope_set(bm, mm, settings)
    tables = _MeshTables(bm)
    fv = tables.fv
    faces = bm.faces
    nf = len(fv)

    def mirrored_vset(vids):
        out = []
        for x in vids:
            m = mirror[x]
            if m < 0:
                return None
            out.append(m)
        return frozenset(out)

    # ---- classify faces; faces whose mirror face exists need no work ----------
    cls = [_classify(vids, side, src, tgt) for vids in fv]
    done = bytearray(nf)
    for i in range(nf):
        c = cls[i]
        if c == FACE_TARGET:
            m = mirrored_vset(fv[i])
            j = tables.vset_to_face.get(m) if m is not None else None
            if j is not None and cls[j] == FACE_SOURCE:
                done[i] = done[j] = 1
        elif c == FACE_CENTER:
            if _in_scope(i, tables, scope):
                m = mirrored_vset(fv[i])
                if m is None or m not in tables.vset_to_face:
                    result.center_asym_faces.append(faces[i])

    target_ids = [i for i in range(nf) if cls[i] == FACE_TARGET and not done[i] and not tables.hide[i]]
    source_ids = [i for i in range(nf) if cls[i] == FACE_SOURCE and not done[i] and not tables.hide[i]]

    # ---- joinable (= mirror-less, interior) edges -------------------------------
    def joins_for(ids):
        tables.build_edge_faces(ids)
        out = []
        for k, users in tables.edge_faces.items():
            if len(users) != 2:
                continue
            mk = mm.edge_key(*k)
            if mk is None or mk in tables.edge_keys:
                continue
            a, b = users
            if mirrored_vset(fv[a]) is None or mirrored_vset(fv[b]) is None:
                continue
            out.append((a, b))
        return out

    t_regions = _build_regions(target_ids, joins_for(target_ids), fv)
    s_regions = _build_regions(source_ids, joins_for(source_ids), fv)

    # ---- keys ---------------------------------------------------------------------
    for r in t_regions:
        if r.valid:
            r.key = frozenset(r.boundary)
    s_by_key = {}
    for r in s_regions:
        if not r.valid:
            continue
        keys = [mm.edge_key(a, b) for a, b in r.boundary]
        if None not in keys:
            r.key = frozenset(keys)
            s_by_key[r.key] = r

    def region_in_scope(r):
        return any(_in_scope(i, tables, scope) for i in r.faces)

    # ---- match ----------------------------------------------------------------------
    used_src = set()
    plans = []
    for r in t_regions:
        s = s_by_key.get(r.key) if r.valid else None
        if s is not None:
            used_src.add(id(s))
        if not region_in_scope(r):
            continue
        if s is None:
            result.problem_faces += [faces[i] for i in r.faces]
            continue
        t_int = set(r.internal)
        s_int = {mm.edge_key(a, b) for a, b in s.internal}
        if t_int == s_int:
            continue  # already symmetric
        plans.append((r, s))

    for r in s_regions:
        if id(r) not in used_src and region_in_scope(r):
            result.problem_faces += [faces[i] for i in r.faces]

    # ---- unmatched vertices -----------------------------------------------------------
    for v in bm.verts:
        if mirror[v.index] >= 0 or v.hide:
            continue
        if scope is not None and v.index not in scope:
            continue
        result.unmatched_verts.append(v)

    if settings.dry_run:
        for r, _s in plans:
            result.mismatched_faces += [faces[i] for i in r.faces]
        result.fixed_regions += len(plans)
        _drop_symmetric_faces(bm, mirror, result)
        return

    # ---- rebuild ------------------------------------------------------------------------
    # Resolve every element before modifying: the lookup tables become stale.
    verts = list(bm.verts)
    resolved = [([faces[i] for i in r.faces], s) for r, s in plans]
    for region_faces, s in resolved:
        was_selected = any(f.select for f in region_faces)
        if len(region_faces) > 1:
            face = bmesh.utils.face_join(region_faces, True)
            if face is None:
                result.problem_faces += [f for f in region_faces if f.is_valid]
                continue
        else:
            face = region_faces[0]
        new_faces = [face]
        ok = True
        for sa, sb in s.internal:
            src_edge = bm.edges.get((verts[sa], verts[sb]))
            a = verts[mirror[sa]]
            b = verts[mirror[sb]]
            host = None
            for f in new_faces:
                fverts = f.verts
                if a in fverts and b in fverts:
                    host = f
                    break
            if host is None:
                ok = False
                break
            new_face, _new_loop = bmesh.utils.face_split(host, a, b, source=src_edge)
            if new_face is None:
                ok = False
                break
            new_faces.append(new_face)
        if not ok:
            result.problem_faces += [f for f in new_faces if f.is_valid]
            continue
        result.fixed_regions += 1
        result.changed_faces += new_faces
        result.changed_selected += [was_selected] * len(new_faces)
    _drop_symmetric_faces(bm, mirror, result)


def is_face_symmetric(face, mirror, vsets) -> bool:
    """True if every vertex of ``face`` is mapped and the mirrored vertex set is an
    existing face (for a face on/over the plane this may be the face itself)."""
    out = []
    for v in face.verts:
        m = mirror[v.index]
        if m < 0:
            return False
        out.append(m)
    return frozenset(out) in vsets


def _drop_symmetric_faces(bm, mirror, result: Result) -> None:
    """Already symmetric faces are never reported nor selected as problems."""
    if not (result.problem_faces or result.center_asym_faces):
        return
    vsets = {frozenset(v.index for v in f.verts) for f in bm.faces}
    seen = set()
    kept = []
    for f in result.problem_faces:
        if f.is_valid and f not in seen and not is_face_symmetric(f, mirror, vsets):
            seen.add(f)
            kept.append(f)
    result.problem_faces = kept
    result.center_asym_faces = [
        f for f in result.center_asym_faces if f.is_valid and not is_face_symmetric(f, mirror, vsets)
    ]


def apply_selection(bm, result: Result, select_problems: bool, dry_run: bool) -> bool:
    """Update the selection after processing.

    Returns ``True`` if the selection was replaced by the problem / mismatch
    elements (so the caller can tell the user).
    """
    problem_faces = [f for f in result.problem_faces + result.center_asym_faces if f.is_valid]
    problem_verts = [v for v in result.unmatched_verts if v.is_valid]
    highlight_faces = list(problem_faces)
    if dry_run:
        highlight_faces += [f for f in result.mismatched_faces if f.is_valid]

    if select_problems and (highlight_faces or problem_verts):
        for f in bm.faces:
            f.select = False
        for e in bm.edges:
            e.select = False
        for v in bm.verts:
            v.select = False
        for f in highlight_faces:
            f.select_set(True)
        for v in problem_verts:
            v.select_set(True)
        bm.select_history.clear()
        return True

    # Keep the user's selection consistent for rebuilt regions.
    if result.changed_faces:
        changed = set()
        for f, sel in zip(result.changed_faces, result.changed_selected):
            if f.is_valid:
                changed.add(f)
                if sel:
                    f.select_set(True)
                else:
                    f.select = False
        # New diagonals of unselected regions must not stay selected.
        for f in changed:
            if f.select:
                continue
            for e in f.edges:
                if e.select and all((lf in changed and not lf.select) for lf in e.link_faces):
                    e.select = False
        bm.select_flush_mode()
    return False
