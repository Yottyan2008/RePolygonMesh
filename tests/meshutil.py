# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mesh builders and independent symmetry checks used by the tests.

Builders create geometry that is mirror symmetric across X = 0 and then
cyclically permute the coordinates so that the mirror axis becomes X, Y or Z.
The symmetry checks deliberately do not use the add-on code.
"""

import random

import bmesh
import bpy
from mathutils import Vector

AXES = ("X", "Y", "Z")
AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}


def permute(co, axis):
    """Map canonical coordinates (mirror axis = X) to mirror axis ``axis``."""
    x, y, z = co
    if axis == "X":
        return Vector((x, y, z))
    if axis == "Y":
        return Vector((z, x, y))
    return Vector((y, z, x))


# ---------------------------------------------------------------------------
# Builders (return a BMesh with canonical orientation)
# ---------------------------------------------------------------------------

def bm_grid(nx, ny, size=1.0):
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=nx, y_segments=ny, size=size)
    return bm


def bm_character(rng=None):
    """A closed box-like 'character': 5 x 4 x 4 quads per side (centre strip on X),
    plus symmetric hexagons and one hexagon spanning the centre strip."""
    rng = rng or random.Random(0)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    # Make it a bit less regular (still symmetric): scale along axes.
    for v in bm.verts:
        v.co = Vector((v.co.x * 1.0, v.co.y * 0.6, v.co.z * 1.4))
    x_edges = [e for e in bm.edges if abs(e.verts[0].co.x - e.verts[1].co.x) > 1e-6]
    bmesh.ops.subdivide_edges(bm, edges=x_edges, cuts=4, use_grid_fill=True)
    other = [e for e in bm.edges if abs(e.verts[0].co.x - e.verts[1].co.x) <= 1e-6]
    bmesh.ops.subdivide_edges(bm, edges=other, cuts=3, use_grid_fill=True)
    # Bulge the shape a little so that quads are not all planar/rectangular.
    for v in bm.verts:
        v.co.y += 0.15 * (1.0 - v.co.x * v.co.x) * (1 if v.co.y > 0 else -1)
        v.co.z += 0.1 * v.co.x * v.co.x
    _add_symmetric_ngons(bm, rng, count=4)
    _add_center_ngon(bm)
    return bm


def _mirror_lookup(bm, tol=1e-5):
    table = {}
    for v in bm.verts:
        table[_round_key(v.co, tol)] = v
    def find(co):
        return table.get(_round_key(Vector((-co.x, co.y, co.z)), tol))
    return find


def _round_key(co, tol):
    return tuple(int(round(c / tol)) for c in co)


def _add_symmetric_ngons(bm, rng, count):
    """Dissolve ``count`` +X edges together with their mirror edges."""
    find = _mirror_lookup(bm)
    used_faces = set()
    candidates = [e for e in bm.edges
                  if len(e.link_faces) == 2
                  and all(v.co.x > 0.05 for f in e.link_faces for v in f.verts)]
    rng.shuffle(candidates)
    done = 0
    for e in candidates:
        if done >= count:
            break
        if any(f in used_faces for f in e.link_faces):
            continue
        a, b = find(e.verts[0].co), find(e.verts[1].co)
        me = next((x for x in a.link_edges if x.other_vert(a) is b), None) if a and b else None
        if me is None or any(f in used_faces for f in me.link_faces):
            continue
        if any(len(f.verts) != 4 for f in list(e.link_faces) + list(me.link_faces)):
            continue
        used_faces.update(e.link_faces)
        used_faces.update(me.link_faces)
        bmesh.ops.dissolve_edges(bm, edges=[e, me], use_verts=False)
        done += 1
    assert done == count


def _add_center_ngon(bm):
    """Merge two centre-strip quads (both straddle the plane) into a hexagon."""
    for e in bm.edges:
        x0, x1 = e.verts[0].co.x, e.verts[1].co.x
        if x0 * x1 < 0 and abs(x0 + x1) < 1e-6 and len(e.link_faces) == 2:
            if all(len(f.verts) == 4 for f in e.link_faces) and e.verts[0].co.z > 0.5:
                bmesh.ops.dissolve_edges(bm, edges=[e], use_verts=False)
                return
    raise AssertionError("no centre edge found")


def randomize_splits(bm, rng, faces=None):
    """Triangulate every quad/n-gon with a random diagonal pattern (asymmetric)."""
    faces = [f for f in (faces if faces is not None else bm.faces) if len(f.verts) > 3]
    for f in faces:
        if len(f.verts) == 4:
            bmesh.ops.triangulate(bm, faces=[f], quad_method=rng.choice(("FIXED", "ALTERNATE")))
        else:
            # random fan triangulation from a random apex
            verts = list(f.verts)
            n = len(verts)
            k = rng.randrange(n)
            apex = verts[k]
            others = {x.other_vert(apex) for x in apex.link_edges}
            if any(verts[(k + j) % n] in others for j in range(2, n - 1)):
                bmesh.ops.triangulate(bm, faces=[f], ngon_method="EAR_CLIP")
                continue
            cur = f
            for j in range(2, n - 1):
                target = verts[(k + j) % n]
                new_face, _loop = bmesh.utils.face_split(cur, apex, target)
                nxt = verts[(k + j + 1) % n]
                if nxt in new_face.verts:
                    cur = new_face


def to_object(bm, axis="X", name="Mesh"):
    for v in bm.verts:
        v.co = permute(v.co, axis)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    return ob


# ---------------------------------------------------------------------------
# Independent checks
# ---------------------------------------------------------------------------

def mirror_map(me, axis, tol=1e-4):
    """Brute-force mirror map: vertex index -> mirror index (or -1)."""
    a = AXIS_INDEX[axis]
    cos = [v.co.copy() for v in me.vertices]
    result = []
    for i, c in enumerate(cos):
        if abs(c[a]) <= tol:
            result.append(i)
            continue
        m = c.copy()
        m[a] = -m[a]
        hits = [j for j, d in enumerate(cos) if (d - m).length <= tol]
        result.append(hits[0] if len(hits) == 1 else -1)
    return result


def sides(me, axis, tol=1e-4):
    a = AXIS_INDEX[axis]
    return [0 if abs(v.co[a]) <= tol else (1 if v.co[a] > 0 else -1) for v in me.vertices]


def edge_set(me):
    return {tuple(sorted(e.vertices)) for e in me.edges}


def asymmetric_edges(me, axis, tol=1e-4):
    mm = mirror_map(me, axis, tol)
    es = edge_set(me)
    bad = []
    for a, b in es:
        ma, mb = mm[a], mm[b]
        if ma < 0 or mb < 0 or tuple(sorted((ma, mb))) not in es:
            bad.append((a, b))
    return bad


def center_faces(me, axis, tol=1e-4):
    s = sides(me, axis, tol)
    out = []
    for p in me.polygons:
        vs = {s[i] for i in p.vertices}
        if 1 in vs and -1 in vs:
            out.append(p.index)
    return out


def center_edges(me, axis, tol=1e-4):
    """Edges whose two vertices are on opposite sides of the plane."""
    s = sides(me, axis, tol)
    return {tuple(sorted(e.vertices)) for e in me.edges if s[e.vertices[0]] * s[e.vertices[1]] < 0}


def side_edges(me, axis, side, tol=1e-4):
    """Edges having at least one vertex on ``side`` and none on the other side."""
    s = sides(me, axis, tol)
    out = set()
    for e in me.edges:
        a, b = s[e.vertices[0]], s[e.vertices[1]]
        if (a == side or b == side) and a != -side and b != -side:
            out.add(tuple(sorted(e.vertices)))
    return out


def winding_consistent(me):
    directed = {}
    for p in me.polygons:
        vs = list(p.vertices)
        for i in range(len(vs)):
            d = (vs[i], vs[(i + 1) % len(vs)])
            if d in directed:
                return False
            directed[d] = p.index
    return True


def face_sizes(me):
    return sorted(len(p.vertices) for p in me.polygons)


def snapshot(me):
    """A comparable description of the mesh topology and corner data."""
    uv = me.uv_layers.active.data if me.uv_layers.active else None
    polys = []
    for p in me.polygons:
        corners = []
        for li in p.loop_indices:
            vi = me.loops[li].vertex_index
            corners.append((vi, tuple(round(c, 6) for c in uv[li].uv) if uv else None))
        polys.append((tuple(corners), p.material_index, p.use_smooth))
    return {
        "verts": [tuple(round(c, 6) for c in v.co) for v in me.vertices],
        "edges": sorted(edge_set(me)),
        "polys": sorted(polys),
    }
