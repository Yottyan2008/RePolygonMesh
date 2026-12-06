# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mirror vertex-group weights from the source side to the target side.

Uses the same vertex mirror map as the split-pattern feature
(:class:`core.MirrorMap`).  Works on the deform layer of a BMesh, so the same
code serves Object Mode, Weight Paint Mode (``from_mesh``/``to_mesh``) and Edit
Mode (``from_edit_mesh``).

Rules
-----
* A target vertex receives the weights of its mirror vertex on the source side,
  each group replaced by its left/right partner (:func:`naming.flip_side_name`).
  Groups without a side (``spine_01``, ``head``) are mirrored into themselves.
* Before that, every affected destination group is cleared on the target vertex,
  so no stale weight survives.  Per-vertex weight sums therefore equal those of
  the source vertex.
* Vertices on the mirror plane get the average of each L/R pair (sum preserved);
  groups without a side are left unchanged on them.
* A sided group whose partner does not exist is skipped, unless the source side
  has weights in it and ``create_missing`` is on: then the partner is created.
* Locked destination groups are never modified.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from mathutils import Vector

from . import core
from .naming import flip_side_name

WEIGHT_EPSILON = 1e-6
"""Weights closer than this are considered equal when deciding whether a vertex
changed (unchanged vertices are neither rewritten nor counted)."""


@dataclass
class WeightSettings:
    axis: int = 0
    direction: str = "POS_TO_NEG"
    tolerance: float = 1e-4
    groups: str = "ALL"  # "ALL" or "ACTIVE"
    create_missing: bool = True
    selected_only: bool = False
    near_distance: float = 1e-3
    """Search radius for a near counterpart of an unmatched vertex."""
    weight_tolerance: float = 1e-3
    """Weight difference accepted when comparing an unmatched vertex with its near counterpart."""

    @property
    def effective_near_distance(self) -> float:
        """The near search distance is never smaller than the matching tolerance."""
        return max(self.near_distance, self.tolerance)

    @property
    def source_sign(self) -> int:
        return 1 if self.direction == "POS_TO_NEG" else -1


@dataclass
class WeightResult:
    no_groups: bool = False
    mirrored_verts: int = 0
    """Target vertices whose weights changed."""
    averaged_verts: int = 0
    """Vertices on the mirror plane whose weights changed by averaging."""
    created_groups: list = field(default_factory=list)
    missing_groups: list = field(default_factory=list)
    """Sided groups with weights on the source side but no partner group (skipped)."""
    locked_groups: list = field(default_factory=list)
    unmatched_verts: list = field(default_factory=list)
    """Vertices without mirror counterpart whose weights are not symmetric either."""
    near_symmetric_verts: int = 0
    """Unmatched vertices whose near counterpart already has the mirrored weights
    (not reported, not selected, not modified)."""

    @property
    def changed(self) -> bool:
        return bool(self.mirrored_verts or self.averaged_verts or self.created_groups)

    @property
    def problem_count(self) -> int:
        return len(self.unmatched_verts) + len(self.missing_groups) + len(self.locked_groups)

    def merge(self, other: "WeightResult") -> None:
        self.no_groups = self.no_groups and other.no_groups
        self.mirrored_verts += other.mirrored_verts
        self.averaged_verts += other.averaged_verts
        self.created_groups += other.created_groups
        self.missing_groups += other.missing_groups
        self.locked_groups += other.locked_groups
        self.unmatched_verts += other.unmatched_verts
        self.near_symmetric_verts += other.near_symmetric_verts


def _close(a, b, eps):
    """Same groups and every weight within ``eps``."""
    if a.keys() != b.keys():
        return False
    return all(abs(a[k] - b[k]) <= eps for k in a)


def _close_loose(a, b, eps):
    """Like :func:`_close`, but a missing group counts as weight 0."""
    for k in a.keys() | b.keys():
        if abs(a.get(k, 0.0) - b.get(k, 0.0)) > eps:
            return False
    return True


def symmetrize_weights(bm, settings: WeightSettings, vertex_groups, coord_layer=None) -> WeightResult:
    """Mirror the weights stored in ``bm``.

    :param vertex_groups: ``Object.vertex_groups`` of the mesh owner (names,
        locks, active index, creation of missing partner groups).
    :param coord_layer: optional shape-key layer used for vertex matching.
    """
    result = WeightResult()
    if len(vertex_groups) == 0:
        result.no_groups = True
        return result

    bm.verts.index_update()
    bm.verts.ensure_lookup_table()
    verts = bm.verts
    deform = bm.verts.layers.deform.verify()
    coords = [v.co.copy() for v in verts] if coord_layer is None else [v[coord_layer].copy() for v in verts]
    mm = core.MirrorMap(coords, settings.axis, settings.tolerance)
    side, mirror = mm.side, mm.mirror
    src, tgt = settings.source_sign, -settings.source_sign

    # ---- scope ---------------------------------------------------------------
    if settings.selected_only:
        sel = {v.index for v in verts if v.select}
        scope = set(sel)
        scope.update(mirror[i] for i in sel if mirror[i] >= 0)
    else:
        scope = None

    def in_scope(v):
        return not v.hide and (scope is None or v.index in scope)

    # ---- group pairing ---------------------------------------------------------
    names = [vg.name for vg in vertex_groups]
    index_of = {n: i for i, n in enumerate(names)}
    flipped = [flip_side_name(n) for n in names]
    # dest[g]: group that receives the weights of group g on the other side.
    dest = {}
    missing = []  # sided groups without partner
    for g, (n, fn) in enumerate(zip(names, flipped)):
        if fn == n:
            dest[g] = g
        elif fn in index_of:
            dest[g] = index_of[fn]
        else:
            missing.append(g)

    if settings.groups == "ACTIVE":
        active = vertex_groups.active_index
        if active < 0 or active >= len(names):
            result.no_groups = True
            return result
        wanted = {active}
        if active in dest:
            wanted.add(dest[active])
    else:
        wanted = set(range(len(names)))

    # Source side usage of every group (for missing partner handling).
    used_on_source = set()
    for v in verts:
        if side[v.index] == src and in_scope(v):
            used_on_source.update(v[deform].keys())

    for g in missing:
        if g not in wanted or g not in used_on_source:
            continue
        if settings.create_missing:
            new = vertex_groups.new(name=flipped[g])
            dest[g] = new.index
            dest[new.index] = g
            wanted.add(new.index)
            result.created_groups.append(new.name)
        else:
            result.missing_groups.append(names[g])

    # Locked groups are never written to (they may still be read as a source).
    locked = {i for i, vg in enumerate(vertex_groups) if vg.lock_weight}
    groups = []  # (group, destination)
    locked_hit = set()
    for g in sorted(wanted):
        d = dest.get(g)
        if d is None:
            continue
        if d in locked:
            locked_hit.add(d)
            continue
        groups.append((g, d))
    result.locked_groups = sorted(vertex_groups[d].name for d in locked_hit)
    gdest = dict(groups)
    group_set = {g for g, _d in groups}
    dest_set = {d for _g, d in groups}
    pairs = [(g, d) for g, d in groups if g < d and d in group_set]

    # ---- per vertex ----------------------------------------------------------------
    unmatched = []
    for v in verts:
        i = v.index
        if not in_scope(v):
            continue
        s = side[i]
        if s == core.SIDE_PLANE:
            dv = v[deform]
            changed = False
            for g, p in pairs:
                wg, wp = dv.get(g), dv.get(p)
                if wg is None and wp is None:
                    continue
                if wg is not None and wp is not None and abs(wg - wp) <= WEIGHT_EPSILON:
                    continue  # pair already equal
                avg = ((wg or 0.0) + (wp or 0.0)) * 0.5
                if wg is None or wp is None or wg != avg or wp != avg:
                    dv[g] = avg
                    dv[p] = avg
                    changed = True
            if changed:
                result.averaged_verts += 1
            continue
        m = mirror[i]
        if m < 0:
            unmatched.append(v)
            continue
        if s != tgt:
            continue
        dv = v[deform]
        before = dict(dv.items())
        after = {g: w for g, w in before.items() if g not in dest_set}
        for g, w in verts[m][deform].items():
            if g in group_set:
                after[gdest[g]] = w
        if not _close(after, before, WEIGHT_EPSILON):
            for g in before:
                if g not in after:
                    del dv[g]
            for g, w in after.items():
                dv[g] = w
            result.mirrored_verts += 1

    # ---- unmatched vertices: accept a near counterpart with mirrored weights ---------
    if unmatched:
        near = settings.effective_near_distance
        compare_groups = group_set | dest_set
        axis = settings.axis
        for v in unmatched:
            i = v.index
            p = Vector(mm.coords[i])
            p[axis] = -p[axis]
            best = None
            for _co, j, dist in mm.kd.find_range(p, near):
                if j != i and side[j] == side[i]:
                    continue  # only the opposite side, the plane, or the vertex itself
                if best is None or dist < best[1]:
                    best = (j, dist)
            if best is not None:
                own = {g: w for g, w in v[deform].items() if g in compare_groups}
                expected = {gdest[g]: w for g, w in verts[best[0]][deform].items() if g in group_set}
                if _close_loose(own, expected, settings.weight_tolerance):
                    result.near_symmetric_verts += 1
                    continue
            result.unmatched_verts.append(v)
    return result


def select_unmatched(bm, result: WeightResult) -> bool:
    """Select only the unmatched vertices.  Returns True if anything was selected."""
    if not result.unmatched_verts:
        return False
    for f in bm.faces:
        f.select = False
    for e in bm.edges:
        e.select = False
    for v in bm.verts:
        v.select = False
    for v in result.unmatched_verts:
        if v.is_valid:
            v.select_set(True)
    bm.select_history.clear()
    return True
