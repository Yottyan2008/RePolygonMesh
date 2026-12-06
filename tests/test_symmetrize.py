# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional tests of the RePolygonMesh operators (run with the ``bpy`` module)."""

import random

import bmesh
import bpy
import pytest
from mathutils import Vector

import meshutil as M

DIRECTIONS = ("POS_TO_NEG", "NEG_TO_POS")
SRC_SIGN = {"POS_TO_NEG": 1, "NEG_TO_POS": -1}


def last_result():
    import repolygonmesh.operators as ops
    return ops.LAST_RESULT


def run(edit=False, **kw):
    """Run the symmetrize operator in Object Mode or Edit Mode."""
    if edit:
        bpy.ops.object.mode_set(mode="EDIT")
    try:
        ret = bpy.ops.mesh.repolygonmesh_symmetrize(**kw)
    finally:
        if edit:
            bpy.ops.object.mode_set(mode="OBJECT")
    assert ret == {"FINISHED"}
    return last_result()


def analyze(edit=False, **kw):
    if edit:
        bpy.ops.object.mode_set(mode="EDIT")
    try:
        ret = bpy.ops.mesh.repolygonmesh_analyze(**kw)
    finally:
        if edit:
            bpy.ops.object.mode_set(mode="OBJECT")
    assert ret == {"FINISHED"}
    return last_result()


def random_grid(nx, ny, axis, seed=0, triangulate=True):
    bm = M.bm_grid(nx, ny)
    if triangulate:
        M.randomize_splits(bm, random.Random(seed))
    return M.to_object(bm, axis)


def assert_symmetric(me, axis):
    bad = M.asymmetric_edges(me, axis)
    assert bad == [], f"{len(bad)} asymmetric edges"


def mirrored_edges(me, axis, edges):
    mm = M.mirror_map(me, axis)
    return {tuple(sorted((mm[a], mm[b]))) for a, b in edges}


def independent_center_asym(me, axis):
    mm = M.mirror_map(me, axis)
    vsets = {frozenset(p.vertices) for p in me.polygons}
    out = 0
    for i in M.center_faces(me, axis):
        p = me.polygons[i]
        mv = [mm[v] for v in p.vertices]
        if any(m < 0 for m in mv) or frozenset(mv) not in vsets:
            out += 1
    return out


# ---------------------------------------------------------------------------
# Registration / UI
# ---------------------------------------------------------------------------

def test_registered(clean_scene):
    assert hasattr(bpy.ops.mesh, "repolygonmesh_symmetrize")
    assert hasattr(bpy.ops.mesh, "repolygonmesh_analyze")
    assert hasattr(bpy.types, "VIEW3D_PT_repolygonmesh")
    assert hasattr(bpy.types.Scene, "repolygonmesh")
    op_cls = bpy.types.MESH_OT_repolygonmesh_symmetrize
    assert {"REGISTER", "UNDO"} <= set(op_cls.bl_options)
    s = bpy.context.scene.repolygonmesh
    assert (s.axis, s.direction, s.mode) == ("X", "POS_TO_NEG", "TRIANGULATE")
    assert s.tolerance == pytest.approx(1e-4)
    import repolygonmesh.ui as ui
    for name in ui.MENUS:
        menu = getattr(bpy.types, name)
        assert ui.menu_func in menu._dyn_ui_initialize(), name


def test_poll_requires_mesh(clean_scene):
    assert not bpy.ops.mesh.repolygonmesh_symmetrize.poll()
    random_grid(2, 2, "X")
    assert bpy.ops.mesh.repolygonmesh_symmetrize.poll()


# ---------------------------------------------------------------------------
# Sync mode on fully triangulated meshes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("axis", M.AXES)
def test_sync_grid(clean_scene, axis, direction, edit):
    ob = random_grid(6, 4, axis, seed=M.AXES.index(axis) * 2 + DIRECTIONS.index(direction))
    me = ob.data
    assert M.asymmetric_edges(me, axis), "test mesh must start asymmetric"
    src = SRC_SIGN[direction]
    src_edges = M.side_edges(me, axis, src)
    n_faces, n_verts = len(me.polygons), len(me.vertices)

    res = run(edit=edit, axis=axis, direction=direction, mode="SYNC")

    assert_symmetric(me, axis)
    assert M.winding_consistent(me)
    assert len(me.polygons) == n_faces and len(me.vertices) == n_verts
    assert set(M.face_sizes(me)) == {3}
    # The source side is untouched, the target side is its mirror image.
    assert M.side_edges(me, axis, src) == src_edges
    assert M.side_edges(me, axis, -src) == mirrored_edges(me, axis, src_edges)
    assert res.fixed_regions > 0
    assert res.problem_count == 0


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("axis", M.AXES)
def test_sync_character(clean_scene, axis, direction):
    """Quads + n-gons + a centre strip, randomly triangulated."""
    bm = M.bm_character(random.Random(1))
    M.randomize_splits(bm, random.Random(7))
    ob = M.to_object(bm, axis)
    me = ob.data
    src = SRC_SIGN[direction]
    src_edges = M.side_edges(me, axis, src)
    n_faces = len(me.polygons)
    expected_center_asym = independent_center_asym(me, axis)
    assert expected_center_asym > 0

    res = run(axis=axis, direction=direction, mode="SYNC", select_problems=False)

    bad = set(M.asymmetric_edges(me, axis))
    assert bad <= M.center_edges(me, axis), "only edges crossing the plane may stay asymmetric"
    assert M.winding_consistent(me)
    assert len(me.polygons) == n_faces
    assert M.side_edges(me, axis, src) == src_edges
    assert M.side_edges(me, axis, -src) == mirrored_edges(me, axis, src_edges)
    assert len(res.unmatched_verts) == 0
    assert len(res.problem_faces) == 0
    assert len(res.center_asym_faces) == expected_center_asym


def test_sync_vertex_order_randomized(clean_scene):
    """Matching must not depend on vertex/edge/face order."""
    ob = random_grid(6, 6, "X", seed=5)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.sort_elements(type="RANDOMIZE", elements={"VERT", "EDGE", "FACE"}, seed=3)
    bpy.ops.object.mode_set(mode="OBJECT")
    run(axis="X", mode="SYNC")
    assert_symmetric(ob.data, "X")


def test_sync_mixed_quads_and_tris(clean_scene):
    """Partially triangulated mesh: the target copies quads *and* splits of the source."""
    rng = random.Random(11)
    bm = M.bm_grid(6, 6)
    faces = [f for f in bm.faces if rng.random() < 0.6]
    M.randomize_splits(bm, rng, faces)
    ob = M.to_object(bm, "X")
    me = ob.data
    run(axis="X", direction="NEG_TO_POS", mode="SYNC")
    assert_symmetric(me, "X")
    mm = M.mirror_map(me, "X")
    vsets = {frozenset(p.vertices) for p in me.polygons}
    for p in me.polygons:
        assert frozenset(mm[v] for v in p.vertices) in vsets
    assert M.winding_consistent(me)


def test_already_symmetric_is_noop(clean_scene):
    ob = random_grid(6, 4, "X", seed=2)
    me = ob.data
    run(axis="X", mode="SYNC")
    assert_symmetric(me, "X")
    before = M.snapshot(me)
    res = run(axis="X", mode="SYNC")
    assert not res.changed
    assert res.fixed_regions == 0
    assert M.snapshot(me) == before
    res = run(axis="X", mode="TRIANGULATE")
    assert not res.changed
    assert M.snapshot(me) == before


# ---------------------------------------------------------------------------
# Triangulate mode
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("quad_method", ("BEAUTY", "FIXED", "ALTERNATE", "SHORT_EDGE", "LONG_EDGE"))
@pytest.mark.parametrize("axis", M.AXES)
def test_triangulate_quads(clean_scene, axis, quad_method):
    # A slightly irregular (but symmetric) grid so that the methods differ.
    bm = M.bm_grid(6, 4)
    for v in bm.verts:
        v.co.y += 0.13 * v.co.x * v.co.x
        v.co.z = 0.2 * v.co.y * v.co.y
    ob = M.to_object(bm, axis)
    me = ob.data
    n_quads = len(me.polygons)
    # Reference: what Blender's own triangulation does to the source side.
    ref = bmesh.new()
    ref.from_mesh(me)
    a = M.AXIS_INDEX[axis]
    src_faces = [f for f in ref.faces if all(v.co[a] >= -1e-4 for v in f.verts)]
    bmesh.ops.triangulate(ref, faces=src_faces, quad_method=quad_method)
    ref_me = bpy.data.meshes.new("ref")
    ref.to_mesh(ref_me)
    ref.free()

    res = run(axis=axis, direction="POS_TO_NEG", mode="TRIANGULATE", quad_method=quad_method)

    assert_symmetric(me, axis)
    assert set(M.face_sizes(me)) == {3}
    assert len(me.polygons) == 2 * n_quads
    assert M.winding_consistent(me)
    assert res.triangulated_faces == n_quads // 2
    assert res.fixed_regions == n_quads // 2
    assert M.side_edges(me, axis, 1) == M.side_edges(ref_me, axis, 1)


@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
@pytest.mark.parametrize("direction", DIRECTIONS)
def test_triangulate_character(clean_scene, direction, edit):
    bm = M.bm_character(random.Random(2))
    ob = M.to_object(bm, "Y")
    me = ob.data
    center = M.center_faces(me, "Y")
    center_big = [i for i in center if len(me.polygons[i].vertices) > 3]
    assert center_big

    res = run(edit=edit, axis="Y", direction=direction, mode="TRIANGULATE", ngon_method="EAR_CLIP")

    assert_symmetric(me, "Y")
    assert M.winding_consistent(me)
    center_after = M.center_faces(me, "Y")
    assert len(center_after) == len(center)
    for p in me.polygons:
        if p.index not in center_after:
            assert len(p.vertices) == 3
    assert res.center_kept_faces == len(center_big)
    assert res.problem_count == 0


def test_triangulate_center_faces_option(clean_scene):
    bm = M.bm_character(random.Random(2))
    ob = M.to_object(bm, "X")
    me = ob.data
    n_center = len([i for i in M.center_faces(me, "X") if len(me.polygons[i].vertices) > 3])
    res = run(axis="X", mode="TRIANGULATE", center_faces="TRIANGULATE")
    assert set(M.face_sizes(me)) == {3}
    assert res.center_triangulated_faces == n_center
    # Only the triangulated centre faces may be asymmetric.
    assert set(M.asymmetric_edges(me, "X")) <= M.center_edges(me, "X")


def test_triangulate_center_ngon_cut_on_plane(clean_scene):
    """A symmetric n-gon spanning the plane with two plane vertices is cut along the plane."""
    bm = M.bm_grid(4, 4)
    plane_edges = [e for e in bm.edges
                   if abs(e.verts[0].co.x) < 1e-6 and abs(e.verts[1].co.x) < 1e-6
                   and len(e.link_faces) == 2]
    bmesh.ops.dissolve_edges(bm, edges=plane_edges[:1], use_verts=False)
    assert sorted({len(f.verts) for f in bm.faces}) == [4, 6]
    ob = M.to_object(bm, "Z")
    me = ob.data
    res = run(axis="Z", mode="TRIANGULATE", direction="NEG_TO_POS")
    assert res.center_split_faces == 1
    assert set(M.face_sizes(me)) == {3}
    assert_symmetric(me, "Z")
    assert res.problem_count == 0 and res.center_kept_faces == 0


# ---------------------------------------------------------------------------
# Data preservation
# ---------------------------------------------------------------------------

def _cell_of(co, n=6, size=1.0):
    h = 2.0 * size / n
    return (min(n - 1, int((co.x + size) / h)), min(n - 1, int((co.y + size) / h)))


def _prepare_attribute_mesh(seed):
    """6x6 grid with per-cell UV islands, colours, materials, smooth flags,
    seams/sharp edges on cell outlines and vertex group weights."""
    bm = M.bm_grid(6, 6)
    uv = bm.loops.layers.uv.new("UVMap")
    uv2 = bm.loops.layers.uv.new("Second")
    col = bm.loops.layers.color.new("Col")
    pcol = bm.verts.layers.float_color.new("PCol")
    info = {}
    h = 2.0 / 6
    for f in bm.faces:
        c = _cell_of(f.calc_center_median())
        x0, y0 = -1.0 + c[0] * h, -1.0 + c[1] * h
        mat = (c[0] + 2 * c[1]) % 3
        smooth = (c[0] * c[1]) % 2 == 0
        f.material_index = mat
        f.smooth = smooth
        for loop in f.loops:
            co = loop.vert.co
            loop[uv].uv = (c[0] * 2 + (co.x - x0) / h, c[1] * 2 + (co.y - y0) / h)
            loop[uv2].uv = (co.x + c[0], co.y - c[1])
            loop[col] = (c[0] / 6, c[1] / 6, 0.5, 1.0)
        info[c] = (mat, smooth)
    for v in bm.verts:
        v[pcol] = (v.co.x, v.co.y, 0.25, 1.0)
    for e in bm.edges:
        if abs(e.verts[0].co.y - 1 / 3) < 1e-6 and abs(e.verts[1].co.y - 1 / 3) < 1e-6:
            e.seam = True
        if abs(e.verts[0].co.x + 1 / 3) < 1e-6 and abs(e.verts[1].co.x + 1 / 3) < 1e-6:
            e.smooth = False
    M.randomize_splits(bm, random.Random(seed))
    ob = M.to_object(bm, "X")
    for i in range(3):
        ob.data.materials.append(bpy.data.materials.new(f"M{i}"))
    vg = ob.vertex_groups.new(name="Group")
    for v in ob.data.vertices:
        vg.add([v.index], (v.co.x + 1.0) / 2.0, "REPLACE")
    return ob, info


@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_attributes_preserved(clean_scene, edit):
    ob, info = _prepare_attribute_mesh(seed=4)
    me = ob.data
    seams_before = {tuple(sorted(e.vertices)) for e in me.edges if e.use_seam}
    sharp_before = {tuple(sorted(e.vertices)) for e in me.edges if e.use_edge_sharp}
    weights_before = [ob.vertex_groups[0].weight(v.index) for v in me.vertices]
    pcol_before = [tuple(d.color) for d in me.color_attributes["PCol"].data]
    assert seams_before and sharp_before

    res = run(edit=edit, axis="X", mode="SYNC")
    assert res.fixed_regions > 0
    assert_symmetric(me, "X")

    h = 2.0 / 6
    uv = me.uv_layers["UVMap"].data
    uv2 = me.uv_layers["Second"].data
    col = me.color_attributes["Col"].data
    for p in me.polygons:
        c = _cell_of(p.center)
        mat, smooth = info[c]
        assert p.material_index == mat
        assert p.use_smooth == smooth
        x0, y0 = -1.0 + c[0] * h, -1.0 + c[1] * h
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            assert tuple(uv[li].uv) == pytest.approx((c[0] * 2 + (co.x - x0) / h, c[1] * 2 + (co.y - y0) / h),
                                                     abs=1e-5)
            assert tuple(uv2[li].uv) == pytest.approx((co.x + c[0], co.y - c[1]), abs=1e-5)
            assert tuple(col[li].color_srgb)[:2] == pytest.approx((c[0] / 6, c[1] / 6), abs=1e-2)
    assert {tuple(sorted(e.vertices)) for e in me.edges if e.use_seam} == seams_before
    assert {tuple(sorted(e.vertices)) for e in me.edges if e.use_edge_sharp} == sharp_before
    assert [ob.vertex_groups[0].weight(v.index) for v in me.vertices] == weights_before
    assert [tuple(d.color) for d in me.color_attributes["PCol"].data] == pcol_before


def test_new_diagonals_copy_source_edge_flags(clean_scene):
    bm = M.bm_grid(4, 4)
    M.randomize_splits(bm, random.Random(9))
    crease = bm.edges.layers.float.new("crease_edge")
    for e in bm.edges:
        is_diag = abs(e.verts[0].co.x - e.verts[1].co.x) > 1e-6 and abs(e.verts[0].co.y - e.verts[1].co.y) > 1e-6
        if is_diag and min(e.verts[0].co.x, e.verts[1].co.x) >= -1e-6:
            e.smooth = False
            e[crease] = 0.75
    ob = M.to_object(bm, "X")
    me = ob.data
    edges_before = M.edge_set(me)
    run(axis="X", direction="POS_TO_NEG", mode="SYNC")
    assert_symmetric(me, "X")
    crease_attr = me.attributes["crease_edge"].data
    new_edges = [e for e in me.edges if tuple(sorted(e.vertices)) not in edges_before]
    assert new_edges
    for e in new_edges:
        assert e.use_edge_sharp, "new diagonals copy the sharp flag of their source edge"
        assert crease_attr[e.index].value == pytest.approx(0.75)
    for e in me.edges:
        a, b = (me.vertices[i].co for i in e.vertices)
        if abs(a.x - b.x) <= 1e-6 or abs(a.y - b.y) <= 1e-6:
            assert not e.use_edge_sharp, "outline edges keep their flags"


@pytest.mark.parametrize("active_key", [0, 1])
@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_shape_keys_preserved(clean_scene, edit, active_key):
    ob = random_grid(6, 4, "X", seed=12)
    me = ob.data
    ob.shape_key_add(name="Basis")
    key = ob.shape_key_add(name="Key 1", from_mix=False)
    rng = random.Random(1)
    for d in key.data:
        d.co += Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 0.5)))
    ob.active_shape_key_index = active_key
    before = {kb.name: [tuple(d.co) for d in kb.data] for kb in me.shape_keys.key_blocks}

    res = run(edit=edit, axis="X", mode="SYNC")

    assert res.fixed_regions > 0
    assert res.problem_count == 0
    assert_symmetric(me, "X")
    after = {kb.name: [tuple(d.co) for d in kb.data] for kb in me.shape_keys.key_blocks}
    assert after.keys() == before.keys()
    for name in before:
        for a, b in zip(before[name], after[name]):
            assert a == pytest.approx(b, abs=1e-6), name


@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_custom_normals_preserved(clean_scene, edit):
    bm = M.bm_grid(6, 4)
    for v in bm.verts:
        v.co.z = 0.3 * v.co.x * v.co.x
    M.randomize_splits(bm, random.Random(21))
    ob = M.to_object(bm, "X")
    me = ob.data

    def wanted(co):
        return (Vector((co.x, co.y * 0.5, 2.0))).normalized()

    me.normals_split_custom_set([wanted(me.vertices[lp.vertex_index].co) for lp in me.loops])
    for lp, n in zip(me.loops, me.corner_normals):
        assert tuple(n.vector) == pytest.approx(tuple(wanted(me.vertices[lp.vertex_index].co)), abs=2e-3)

    res = run(edit=edit, axis="X", mode="SYNC")
    assert res.fixed_regions > 0
    assert_symmetric(me, "X")
    assert me.has_custom_normals
    for lp, n in zip(me.loops, me.corner_normals):
        assert tuple(n.vector) == pytest.approx(tuple(wanted(me.vertices[lp.vertex_index].co)), abs=2e-3)


# ---------------------------------------------------------------------------
# Unmatched parts, tolerance, scope
# ---------------------------------------------------------------------------

def _interior_vertex(me, side):
    for v in me.vertices:
        if v.co.x * side > 0.4 and abs(v.co.y) < 0.6 and abs(v.co.x) < 0.9:
            return v.index
    raise AssertionError


@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_unmatched_vertex_left_unchanged_and_selected(clean_scene, edit):
    ob = random_grid(6, 6, "X", seed=31)
    me = ob.data
    vi = _interior_vertex(me, -1)  # target side for POS_TO_NEG
    me.vertices[vi].co.x -= 0.01
    me.update()
    around = {tuple(sorted(e.vertices)) for e in me.edges if vi in e.vertices}
    faces_around = {frozenset(p.vertices) for p in me.polygons if vi in p.vertices}

    res = run(edit=edit, axis="X", direction="POS_TO_NEG", mode="SYNC")

    assert len(res.unmatched_verts) == 2  # moved vertex and its former partner
    assert len(res.problem_faces) > 0
    # Faces using the moved vertex are untouched.
    assert {tuple(sorted(e.vertices)) for e in me.edges if vi in e.vertices} == around
    assert {frozenset(p.vertices) for p in me.polygons if vi in p.vertices} == faces_around
    # Everything not touching the unmatched vertices is fixed.
    mm = M.mirror_map(me, "X")
    unmatched = {i for i, m in enumerate(mm) if m < 0}
    assert vi in unmatched and len(unmatched) == 2
    pf_verts = set()
    for p in me.polygons:
        if unmatched & set(p.vertices):
            pf_verts |= set(p.vertices)
    for a, b in M.asymmetric_edges(me, "X"):
        assert a in pf_verts or b in pf_verts or mm[a] in pf_verts or mm[b] in pf_verts
    # Problems are selected.
    assert me.vertices[vi].select
    assert sum(p.select for p in me.polygons) == len(res.problem_faces)


def test_tolerance(clean_scene):
    ob = random_grid(6, 6, "X", seed=41)
    me = ob.data
    vi = _interior_vertex(me, -1)
    me.vertices[vi].co.y += 5e-5
    me.update()
    res = run(axis="X", mode="SYNC", tolerance=1e-4)
    assert res.problem_count == 0
    assert_symmetric(me, "X")

    ob2 = random_grid(6, 6, "X", seed=41)
    me2 = ob2.data
    me2.vertices[vi].co.y += 5e-5
    me2.update()
    bpy.context.view_layer.objects.active = ob2
    for o in bpy.context.scene.objects:
        o.select_set(o is ob2)
    res = run(axis="X", mode="SYNC", tolerance=1e-6)
    assert len(res.unmatched_verts) == 2


def test_selected_only(clean_scene):
    ob = random_grid(6, 6, "X", seed=51)
    me = ob.data
    for p in me.polygons:
        p.select = False
    for e in me.edges:
        e.select = False
    for v in me.vertices:
        v.select = v.co.y >= -1e-6 and v.co.x <= 1e-6  # upper part of the target side
    res = run(axis="X", mode="SYNC", selected_only=True)
    assert res.fixed_regions > 0
    bad = M.asymmetric_edges(me, "X")
    assert bad, "unselected regions must stay as they were"
    for a, b in bad:
        assert me.vertices[a].co.y <= 1e-6 and me.vertices[b].co.y <= 1e-6
    # Upper half symmetric now.
    mm = M.mirror_map(me, "X")
    es = M.edge_set(me)
    for a, b in es:
        if me.vertices[a].co.y > 1e-6 or me.vertices[b].co.y > 1e-6:
            assert tuple(sorted((mm[a], mm[b]))) in es


def test_hidden_faces_untouched(clean_scene):
    ob = random_grid(6, 6, "X", seed=61)
    me = ob.data
    hidden = set()
    for p in me.polygons:
        if p.center.x < 0 and p.center.y > 0:
            p.hide = True
            hidden.add(frozenset(p.vertices))
    run(edit=True, axis="X", mode="SYNC", select_problems=False)
    for vs in hidden:
        assert vs in {frozenset(p.vertices) for p in me.polygons}


# ---------------------------------------------------------------------------
# Analyze, multiple objects, invoke
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_analyze_is_dry_run(clean_scene, edit):
    ob = random_grid(6, 6, "X", seed=71)
    me = ob.data
    before = M.snapshot(me)
    res = analyze(edit=edit, axis="X")
    assert M.snapshot(me) == before
    n = res.fixed_regions
    assert n > 0
    assert sum(p.select for p in me.polygons) == len(res.mismatched_faces) == 2 * n
    res2 = run(axis="X", mode="SYNC")
    assert res2.fixed_regions == n
    res3 = analyze(axis="X")
    assert res3.fixed_regions == 0


def test_multiple_objects(clean_scene):
    a = random_grid(6, 4, "X", seed=81)
    b = random_grid(4, 4, "X", seed=82)
    a.select_set(True)
    b.select_set(True)
    bpy.context.view_layer.objects.active = a
    run(axis="X", mode="SYNC")
    assert_symmetric(a.data, "X")
    assert_symmetric(b.data, "X")


def test_multiple_objects_edit_mode(clean_scene):
    a = random_grid(6, 4, "X", seed=83)
    b = random_grid(4, 4, "X", seed=84)
    a.select_set(True)
    b.select_set(True)
    bpy.context.view_layer.objects.active = a
    run(edit=True, axis="X", mode="SYNC")
    assert_symmetric(a.data, "X")
    assert_symmetric(b.data, "X")


def test_invoke_fills_unset_options_from_sidebar(clean_scene):
    """``invoke`` (menus, F3 search) uses the sidebar settings for options the caller
    did not set.  Background ``bpy`` never calls ``invoke``, so the helper it uses is
    tested directly."""
    from repolygonmesh.operators import fill_unset_from_settings

    class FakeProps:
        def __init__(self, explicit):
            self.explicit = explicit

        def is_property_set(self, name):
            return name in self.explicit

    class FakeOp:
        def __init__(self, explicit):
            self.properties = FakeProps(explicit)
            self.axis, self.direction, self.mode = "X", "POS_TO_NEG", "TRIANGULATE"

    s = bpy.context.scene.repolygonmesh
    s.axis, s.direction, s.mode = "Z", "NEG_TO_POS", "SYNC"
    try:
        op = FakeOp(explicit={"direction"})
        fill_unset_from_settings(op, s)
    finally:
        s.axis, s.direction, s.mode = "X", "POS_TO_NEG", "TRIANGULATE"
    assert (op.axis, op.direction, op.mode) == ("Z", "POS_TO_NEG", "SYNC")


def test_selected_only_triangulate(clean_scene):
    """Only the selected quads (and their mirror counterparts) are triangulated."""
    bm = M.bm_grid(6, 6)
    ob = M.to_object(bm, "X")
    me = ob.data
    for p in me.polygons:
        p.select = False
    for e in me.edges:
        e.select = False
    for v in me.vertices:
        v.select = v.co.y >= -1e-6 and v.co.x >= -1e-6  # upper part of the source side only
    res = run(edit=True, axis="X", mode="TRIANGULATE", quad_method="FIXED", selected_only=True)
    assert res.triangulated_faces == 9 and res.fixed_regions == 9
    for p in me.polygons:
        if p.center.y > 0:
            assert len(p.vertices) == 3
        else:
            assert len(p.vertices) == 4
    assert_symmetric(me, "X")


# ---------------------------------------------------------------------------
# Already symmetric faces are never reported / selected as problems
# ---------------------------------------------------------------------------

def _symmetric_face_ids(me, axis):
    mm = M.mirror_map(me, axis)
    vsets = {frozenset(p.vertices) for p in me.polygons}
    out = set()
    for p in me.polygons:
        m = [mm[v] for v in p.vertices]
        if all(x >= 0 for x in m) and frozenset(m) in vsets:
            out.add(p.index)
    return out


@pytest.mark.parametrize("dry_run", [False, True], ids=["run", "analyze"])
@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_symmetric_faces_not_reported(clean_scene, edit, dry_run):
    """Around an unmatched vertex, only genuinely mismatched faces are reported and selected."""
    bm = M.bm_grid(6, 6)
    # Make the region around the vertex symmetric first, then break it.
    ob = M.to_object(bm, "X")
    me = ob.data
    run(axis="X", mode="TRIANGULATE")
    vi = _interior_vertex(me, -1)
    me.vertices[vi].co.x -= 0.01
    me.update()
    symmetric = _symmetric_face_ids(me, "X")
    asym = {p.index for p in me.polygons} - symmetric
    assert asym and symmetric
    res = (analyze if dry_run else run)(edit=edit, axis="X", mode="SYNC")
    assert len(res.problem_faces) == len(asym), "exactly the faces using the unmatched vertices"
    selected = {p.index for p in me.polygons if p.select}
    assert selected == asym
    assert not (selected & _symmetric_face_ids(me, "X"))
    assert len(res.unmatched_verts) == 2  # unmatched-vertex warning unchanged


def test_mismatched_faces_still_reported(clean_scene):
    """Faces whose outline has no counterpart stay in the warning."""
    bm = M.bm_grid(4, 4)
    # Extra vertex in the middle of a target quad: the target outline differs from the source.
    target_quad = next(f for f in bm.faces if f.calc_center_median().x < -0.5)
    bmesh.ops.poke(bm, faces=[target_quad])
    ob = M.to_object(bm, "X")
    me = ob.data
    symmetric = _symmetric_face_ids(me, "X")
    res = run(axis="X", mode="SYNC")
    reported = {p.index for p in me.polygons if p.select}
    assert len(res.problem_faces) == len(reported) > 0
    assert not (reported & symmetric)
    # The poked fan (4 triangles) and the mirror quad are the mismatch.
    assert len(res.problem_faces) == 5


def test_combined_run_excludes_symmetric_faces(clean_scene):
    bm = M.bm_grid(6, 6)
    ob = M.to_object(bm, "X")
    me = ob.data
    run(axis="X", mode="TRIANGULATE")
    ob.vertex_groups.new(name="Arm.L").add([v.index for v in me.vertices if v.co.x > 0], 0.5, "REPLACE")
    ob.vertex_groups.new(name="Arm.R")
    vi = _interior_vertex(me, -1)
    me.vertices[vi].co.x -= 0.01
    me.update()
    asym = {p.index for p in me.polygons} - _symmetric_face_ids(me, "X")
    res = run(axis="X", mode="SYNC", also_weights=True)
    assert len(res.problem_faces) == len(asym)
    assert {p.index for p in me.polygons if p.select} == asym


def test_drop_symmetric_faces_guard(clean_scene):
    """The final guard removes symmetric faces from any problem list (e.g. after a failed join)."""
    from repolygonmesh import core
    bm = M.bm_grid(4, 4)
    bm.verts.index_update()
    mm = core.MirrorMap([v.co.copy() for v in bm.verts], 0, 1e-4)
    res = core.Result()
    res.problem_faces = list(bm.faces)
    res.center_asym_faces = list(bm.faces)[:2]
    core._drop_symmetric_faces(bm, mm.mirror, res)
    assert res.problem_faces == [] and res.center_asym_faces == []
    bm.free()
