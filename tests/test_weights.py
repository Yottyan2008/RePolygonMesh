# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the "Symmetrize Weights" feature."""

import random

import bpy
import pytest

import meshutil as M

DIRECTIONS = ("POS_TO_NEG", "NEG_TO_POS")
SRC_SIGN = {"POS_TO_NEG": 1, "NEG_TO_POS": -1}

# Independent pairing table for the groups used in the mesh tests.
PAIRS = {
    "Arm.L": "Arm.R", "Arm.R": "Arm.L",
    "upperarm_l": "upperarm_r", "upperarm_r": "upperarm_l",
    "index_01_l": "index_01_r", "index_01_r": "index_01_l",
    "FACIAL_L_Eye": "FACIAL_R_Eye", "FACIAL_R_Eye": "FACIAL_L_Eye",
    "spine_01": "spine_01", "head": "head",
}
GROUPS = list(PAIRS)


# ---------------------------------------------------------------------------
# Name flipping
# ---------------------------------------------------------------------------

FLIP_TABLE = [
    # Blender conventions
    ("Arm.L", "Arm.R"), ("Arm.R", "Arm.L"), ("Arm_L", "Arm_R"), ("arm.l", "arm.r"), ("Arm-L", "Arm-R"),
    ("Arm.L.001", "Arm.R.001"), ("L.Arm", "R.Arm"), ("L_arm", "R_arm"), ("l_arm", "r_arm"),
    ("LeftArm", "RightArm"), ("Left Arm", "Right Arm"), ("ArmLeft", "ArmRight"), ("Arm_Left", "Arm_Right"),
    ("arm_left", "arm_right"), ("Bone.l", "Bone.r"),
    # Unreal Engine 4/5 mannequin / MetaHuman body
    ("upperarm_l", "upperarm_r"), ("upperarm_r", "upperarm_l"), ("clavicle_l", "clavicle_r"),
    ("thigh_r", "thigh_l"), ("calf_l", "calf_r"), ("foot_r", "foot_l"), ("ball_l", "ball_r"),
    ("index_01_l", "index_01_r"), ("ring_01_l", "ring_01_r"), ("pinky_03_r", "pinky_03_l"),
    ("thumb_02_l", "thumb_02_r"), ("upperarm_twist_01_l", "upperarm_twist_01_r"),
    ("lowerarm_twist_02_r", "lowerarm_twist_02_l"), ("ik_hand_l", "ik_hand_r"), ("ik_foot_r", "ik_foot_l"),
    ("lowerarm_l", "lowerarm_r"), ("eyeball_l", "eyeball_r"),
    # infix / namespaced (not handled by bpy.utils.flip_name)
    ("foot_l_ik", "foot_r_ik"), ("FACIAL_L_Eye", "FACIAL_R_Eye"), ("FACIAL_R_EyelidUpperA", "FACIAL_L_EyelidUpperA"),
    ("CC_Base_L_Thigh", "CC_Base_R_Thigh"), ("mixamorig:LeftHand", "mixamorig:RightHand"),
    ("mixamorig:RightUpLeg", "mixamorig:LeftUpLeg"),
    # must NOT flip
    ("pelvis", "pelvis"), ("spine_01", "spine_01"), ("spine_05", "spine_05"), ("neck_01", "neck_01"),
    ("head", "head"), ("root", "root"), ("ball", "ball"), ("Hips", "Hips"), ("lower", "lower"),
    ("roll", "roll"), ("Tail", "Tail"), ("ik_foot_root", "ik_foot_root"), ("ik_hand_gun", "ik_hand_gun"),
    ("l", "l"), ("r", "r"), ("Left", "Left"), ("wheel_rl", "wheel_rl"),
    ("a_l_b_r", "a_l_b_l"), ("x_l_y_r_z", "x_l_y_r_z"),
    ("mixamorig:Hips", "mixamorig:Hips"),
]


@pytest.mark.parametrize("name,expected", FLIP_TABLE)
def test_flip_side_name(clean_scene, name, expected):
    from repolygonmesh.naming import flip_side_name
    assert flip_side_name(name) == expected
    if expected != name:
        assert flip_side_name(expected) == name


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def last_wresult():
    import repolygonmesh.operators as ops
    return ops.LAST_WEIGHT_RESULT


def weights_of(ob, vi):
    names = [g.name for g in ob.vertex_groups]
    return {names[g.group]: g.weight for g in ob.data.vertices[vi].groups}


def all_weights(ob):
    return [weights_of(ob, v.index) for v in ob.data.vertices]


def set_weights(ob, vi, mapping):
    for g in ob.vertex_groups:
        g.remove([vi])
    for name, w in mapping.items():
        ob.vertex_groups[name].add([vi], w, "REPLACE")


def make_weighted(axis="X", seed=0, groups=GROUPS, nx=6, ny=4, triangulate=False):
    bm = M.bm_grid(nx, ny)
    if triangulate:
        M.randomize_splits(bm, random.Random(seed))
    ob = M.to_object(bm, axis)
    for name in groups:
        ob.vertex_groups.new(name=name)
    rng = random.Random(seed)
    for v in ob.data.vertices:
        chosen = rng.sample(groups, rng.randint(0, min(4, len(groups))))
        set_weights(ob, v.index, {n: round(rng.uniform(0.05, 1.0), 3) for n in chosen})
    return ob


def run_weights(mode=None, **kw):
    """Run the weights operator in Object ("OBJECT"), Edit ("EDIT") or Weight Paint mode."""
    if mode == "EDIT":
        bpy.ops.object.mode_set(mode="EDIT")
    elif mode == "WEIGHT_PAINT":
        bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    try:
        ret = bpy.ops.object.repolygonmesh_symmetrize_weights(**kw)
    finally:
        if mode in {"EDIT", "WEIGHT_PAINT"}:
            bpy.ops.object.mode_set(mode="OBJECT")
    assert ret == {"FINISHED"}
    return last_wresult()


def flip_dict(d, pairs=PAIRS, only=None):
    out = {}
    for n, w in d.items():
        if only is not None and n not in only:
            continue
        out[pairs[n]] = w
    return out


def assert_weights_close(a, b):
    assert set(a) == set(b), (a, b)
    for k in a:
        assert a[k] == pytest.approx(b[k], abs=1e-6), k


def expected_center(before, pairs=PAIRS):
    out = dict(before)
    done = set()
    for n in list(pairs):
        p = pairs[n]
        if p == n or n in done:
            continue
        done.update((n, p))
        if n in before or p in before:
            avg = (before.get(n, 0.0) + before.get(p, 0.0)) / 2
            out[n] = out[p] = avg
    return out


def check_mirrored(ob, before, axis, direction, groups_affected=None):
    me = ob.data
    mm = M.mirror_map(me, axis)
    side = M.sides(me, axis)
    src = SRC_SIGN[direction]
    for v in me.vertices:
        i = v.index
        after = weights_of(ob, i)
        if side[i] == src:
            assert_weights_close(after, before[i])
        elif side[i] == 0:
            if groups_affected is None:
                assert_weights_close(after, expected_center(before[i]))
        else:
            source = before[mm[i]]
            if groups_affected is None:
                exp = flip_dict(source)
                assert_weights_close(after, exp)
                assert sum(after.values()) == pytest.approx(sum(source.values()), abs=1e-5)
            else:
                exp = {n: w for n, w in before[i].items() if n not in groups_affected}
                exp.update(flip_dict(source, only=groups_affected))
                assert_weights_close(after, exp)


# ---------------------------------------------------------------------------
# Operator tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["OBJECT", "EDIT", "WEIGHT_PAINT"])
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("axis", M.AXES)
def test_weights_all_axes(clean_scene, axis, direction, mode):
    ob = make_weighted(axis, seed=M.AXES.index(axis) * 2 + DIRECTIONS.index(direction))
    before = all_weights(ob)
    res = run_weights(mode=mode, axis=axis, direction=direction)
    assert res.mirrored_verts > 0 and res.averaged_verts > 0
    assert not res.unmatched_verts and not res.created_groups and not res.missing_groups
    check_mirrored(ob, before, axis, direction)
    # Second run is a no-op.
    res = run_weights(axis=axis, direction=direction)
    assert res.mirrored_verts == 0 and res.averaged_verts == 0


def test_active_group_only(clean_scene):
    ob = make_weighted("X", seed=3)
    ob.vertex_groups.active_index = ob.vertex_groups["upperarm_r"].index
    before = all_weights(ob)
    run_weights(axis="X", direction="POS_TO_NEG", weight_groups="ACTIVE")
    me = ob.data
    side = M.sides(me, "X")
    for v in me.vertices:
        after = weights_of(ob, v.index)
        if side[v.index] == 0:
            exp = expected_center({k: w for k, w in before[v.index].items() if k.startswith("upperarm")},
                                  {"upperarm_l": "upperarm_r", "upperarm_r": "upperarm_l"})
            exp.update({k: w for k, w in before[v.index].items() if not k.startswith("upperarm")})
            assert_weights_close(after, exp)
    check_mirrored(ob, before, "X", "POS_TO_NEG", groups_affected={"upperarm_l", "upperarm_r"})


def test_locked_group_skipped(clean_scene):
    ob = make_weighted("X", seed=4)
    ob.vertex_groups["Arm.R"].lock_weight = True
    before = all_weights(ob)
    res = run_weights(axis="X", direction="POS_TO_NEG")
    assert res.locked_groups == ["Arm.R"]
    me = ob.data
    mm = M.mirror_map(me, "X")
    side = M.sides(me, "X")
    for v in me.vertices:
        i = v.index
        after = weights_of(ob, i)
        assert after.get("Arm.R") == before[i].get("Arm.R")  # never modified
        if side[i] == -1:
            # Arm.L on the target side still receives the source Arm.R weights.
            exp = before[mm[i]].get("Arm.R")
            assert after.get("Arm.L") == (pytest.approx(exp) if exp is not None else None)
        if side[i] == 0:
            assert after.get("Arm.L") == before[i].get("Arm.L")  # pair not averaged


def test_center_averaging(clean_scene):
    ob = make_weighted("X", seed=5, groups=["Arm.L", "Arm.R", "spine_01"])
    me = ob.data
    centers = [v.index for v in me.vertices if abs(v.co.x) < 1e-6]
    a, b = centers[:2]
    set_weights(ob, a, {"Arm.L": 0.3, "Arm.R": 0.1, "spine_01": 0.6})
    set_weights(ob, b, {"Arm.L": 0.4})
    run_weights(axis="X")
    assert_weights_close(weights_of(ob, a), {"Arm.L": 0.2, "Arm.R": 0.2, "spine_01": 0.6})
    assert_weights_close(weights_of(ob, b), {"Arm.L": 0.2, "Arm.R": 0.2})


def test_stale_target_weight_removed(clean_scene):
    ob = make_weighted("X", seed=6, groups=["upperarm_l", "upperarm_r", "spine_01"])
    me = ob.data
    mm = M.mirror_map(me, "X")
    t = next(v.index for v in me.vertices if v.co.x < -0.5)
    s = mm[t]
    set_weights(ob, s, {"spine_01": 1.0})
    set_weights(ob, t, {"upperarm_r": 0.7, "spine_01": 0.3})
    run_weights(axis="X", direction="POS_TO_NEG")
    assert_weights_close(weights_of(ob, t), {"spine_01": 1.0})


@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_missing_mirrored_group_created(clean_scene, edit):
    ob = make_weighted("X", seed=7, groups=["hand_l", "spine_01", "foot_r"])
    me = ob.data
    side = M.sides(me, "X")
    # foot_r only has weights on the target side: it must be left alone.
    for v in me.vertices:
        w = weights_of(ob, v.index)
        w.pop("foot_r", None)
        if side[v.index] == -1:
            w["foot_r"] = 0.5
        set_weights(ob, v.index, w)
    before = all_weights(ob)
    res = run_weights(mode="EDIT" if edit else None, axis="X", direction="POS_TO_NEG")
    assert res.created_groups == ["hand_r"]
    assert "hand_r" in ob.vertex_groups and "foot_l" not in ob.vertex_groups
    mm = M.mirror_map(me, "X")
    pairs = {"hand_l": "hand_r", "hand_r": "hand_l", "spine_01": "spine_01"}
    for v in me.vertices:
        i = v.index
        after = weights_of(ob, i)
        if side[i] == -1:
            exp = flip_dict({k: w for k, w in before[mm[i]].items() if k in pairs}, pairs)
            exp["foot_r"] = 0.5
            assert_weights_close(after, exp)


def test_missing_mirrored_group_not_created(clean_scene):
    ob = make_weighted("X", seed=8, groups=["hand_l", "spine_01"])
    before = all_weights(ob)
    res = run_weights(axis="X", create_missing_groups=False)
    assert res.missing_groups == ["hand_l"]
    assert "hand_r" not in ob.vertex_groups
    me = ob.data
    side = M.sides(me, "X")
    mm = M.mirror_map(me, "X")
    for v in me.vertices:
        after = weights_of(ob, v.index)
        assert after.get("hand_l") == before[v.index].get("hand_l")  # skipped
        if side[v.index] == -1:
            exp = before[mm[v.index]].get("spine_01")
            assert after.get("spine_01") == (pytest.approx(exp) if exp is not None else None)


@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_unmatched_vertices(clean_scene, edit):
    ob = make_weighted("X", seed=9)
    me = ob.data
    vi = next(v.index for v in me.vertices if v.co.x < -0.5 and abs(v.co.y) < 0.6)
    me.vertices[vi].co.x -= 0.01
    me.update()
    before = all_weights(ob)
    res = run_weights(mode="EDIT" if edit else None, axis="X")
    assert len(res.unmatched_verts) == 2
    assert weights_of(ob, vi) == before[vi]
    assert me.vertices[vi].select
    assert sum(v.select for v in me.vertices) == 2


def test_selected_only(clean_scene):
    ob = make_weighted("X", seed=10)
    me = ob.data
    for v in me.vertices:
        v.select = v.co.y > 0.1 and v.co.x < -0.1  # part of the target side
    before = all_weights(ob)
    run_weights(axis="X", selected_only=True)
    mm = M.mirror_map(me, "X")
    for v in me.vertices:
        after = weights_of(ob, v.index)
        if v.co.x < -1e-6:
            if v.co.y > 0.1:
                assert_weights_close(after, flip_dict(before[mm[v.index]]))
            else:
                assert_weights_close(after, before[v.index])


def test_no_vertex_groups(clean_scene):
    M.to_object(M.bm_grid(2, 2), "X")
    res = run_weights(axis="X")
    assert res.no_groups


def test_weights_keep_other_data(clean_scene):
    """The Object Mode round trip keeps UVs and custom normals."""
    bm = M.bm_grid(4, 4)
    bm.loops.layers.uv.new("UVMap")
    ob = M.to_object(bm, "X")
    me = ob.data
    for i, d in enumerate(me.uv_layers[0].data):
        d.uv = (i * 0.01, i * 0.02)
    me.normals_split_custom_set([(0.3, 0.1, 0.9)] * len(me.loops))
    ob.vertex_groups.new(name="Arm.L").add([0, 1, 2], 0.5, "REPLACE")
    ob.vertex_groups.new(name="Arm.R")
    uv_before = [tuple(d.uv) for d in me.uv_layers[0].data]
    n_before = [tuple(n.vector) for n in me.corner_normals]
    run_weights(axis="X")
    assert [tuple(d.uv) for d in me.uv_layers[0].data] == uv_before
    for a, b in zip(n_before, [tuple(n.vector) for n in me.corner_normals]):
        assert a == pytest.approx(b, abs=1e-4)


# ---------------------------------------------------------------------------
# Combined with the split-pattern operator
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
@pytest.mark.parametrize("direction", DIRECTIONS)
def test_combined_with_mesh_symmetrize(clean_scene, direction, edit):
    ob = make_weighted("Y", seed=11, triangulate=True)
    before = all_weights(ob)
    if edit:
        bpy.ops.object.mode_set(mode="EDIT")
    try:
        ret = bpy.ops.mesh.repolygonmesh_symmetrize(axis="Y", direction=direction, mode="SYNC", also_weights=True)
    finally:
        if edit:
            bpy.ops.object.mode_set(mode="OBJECT")
    assert ret == {"FINISHED"}
    import repolygonmesh.operators as ops
    assert ops.LAST_RESULT.fixed_regions > 0
    assert ops.LAST_WEIGHT_RESULT.mirrored_verts > 0
    assert M.asymmetric_edges(ob.data, "Y") == []
    check_mirrored(ob, before, "Y", direction)


def test_mesh_symmetrize_leaves_weights_by_default(clean_scene):
    ob = make_weighted("X", seed=12, triangulate=True)
    before = all_weights(ob)
    assert bpy.ops.mesh.repolygonmesh_symmetrize(axis="X", mode="SYNC") == {"FINISHED"}
    import repolygonmesh.operators as ops
    assert ops.LAST_WEIGHT_RESULT is None
    assert all_weights(ob) == before


def test_weights_with_shape_key_active_in_edit_mode(clean_scene):
    ob = make_weighted("X", seed=13)
    ob.shape_key_add(name="Basis")
    key = ob.shape_key_add(name="Key", from_mix=False)
    rng = random.Random(0)
    for d in key.data:
        d.co.x += rng.uniform(-0.2, 0.2)
    ob.active_shape_key_index = 1
    before = all_weights(ob)
    res = run_weights(mode="EDIT", axis="X")
    assert not res.unmatched_verts
    check_mirrored(ob, before, "X", "POS_TO_NEG")


# ---------------------------------------------------------------------------
# Change counting and near-vertex handling
# ---------------------------------------------------------------------------

def test_changed_count_uses_epsilon(clean_scene):
    from repolygonmesh.weights import WEIGHT_EPSILON
    ob = make_weighted("X", seed=20)
    run_weights(axis="X")
    me = ob.data
    t = next(v.index for v in me.vertices if v.co.x < -0.5 and weights_of(ob, v.index))
    name, w = next(iter(weights_of(ob, t).items()))
    tiny = w + WEIGHT_EPSILON / 4
    ob.vertex_groups[name].add([t], tiny, "REPLACE")
    stored = weights_of(ob, t)[name]
    res = run_weights(axis="X")
    assert res.mirrored_verts == 0 and res.averaged_verts == 0  # "Weights are already symmetric"
    assert weights_of(ob, t)[name] == stored  # not rewritten
    ob.vertex_groups[name].add([t], w + 0.01, "REPLACE")
    res = run_weights(axis="X")
    assert res.mirrored_verts == 1
    assert weights_of(ob, t)[name] == pytest.approx(w, abs=1e-6)


def test_center_pair_equal_not_counted(clean_scene):
    ob = make_weighted("X", seed=21, groups=["Arm.L", "Arm.R"])
    run_weights(axis="X")
    me = ob.data
    c = next(v.index for v in me.vertices if abs(v.co.x) < 1e-6)
    set_weights(ob, c, {"Arm.L": 0.4, "Arm.R": 0.4 + 1e-7})
    res = run_weights(axis="X")
    assert res.averaged_verts == 0 and res.mirrored_verts == 0


def _near_setup(offset, weight_delta=0.0, seed=22):
    """Symmetric weights, then move one target vertex by ``offset`` along X."""
    ob = make_weighted("X", seed=seed, groups=["Arm.L", "Arm.R", "spine_01"])
    run_weights(axis="X")
    me = ob.data
    vi = next(v.index for v in me.vertices if v.co.x < -0.5 and abs(v.co.y) < 0.6)
    set_weights(ob, vi, {"Arm.R": 0.5, "spine_01": 0.25})
    mm = M.mirror_map(me, "X")
    set_weights(ob, mm[vi], {"Arm.L": 0.5 + weight_delta, "spine_01": 0.25})
    me.vertices[vi].co.x -= offset
    me.update()
    for v in me.vertices:
        v.select = False
    return ob, vi


@pytest.mark.parametrize("edit", [False, True], ids=["object", "edit"])
def test_near_vertex_with_equal_weights_not_reported(clean_scene, edit):
    ob, vi = _near_setup(offset=0.0005)
    before = all_weights(ob)
    res = run_weights(mode="EDIT" if edit else None, axis="X", near_distance=0.001)
    assert res.unmatched_verts == []
    assert res.near_symmetric_verts == 2  # the moved vertex and its former partner
    assert not any(v.select for v in ob.data.vertices)
    assert all_weights(ob) == before  # not modified


def test_near_vertex_with_different_weights_reported(clean_scene):
    ob, vi = _near_setup(offset=0.0005, weight_delta=0.05)
    before = weights_of(ob, vi)
    res = run_weights(axis="X", near_distance=0.001, weight_tolerance=0.001)
    assert len(res.unmatched_verts) == 2 and res.near_symmetric_verts == 0
    assert ob.data.vertices[vi].select
    assert weights_of(ob, vi) == before


def test_weight_tolerance_option(clean_scene):
    ob, vi = _near_setup(offset=0.0005, weight_delta=0.0005)
    res = run_weights(axis="X", near_distance=0.001, weight_tolerance=0.001)
    assert res.unmatched_verts == []
    res = run_weights(axis="X", near_distance=0.001, weight_tolerance=0.0001)
    assert len(res.unmatched_verts) == 2


def test_no_near_vertex_reported(clean_scene):
    ob, vi = _near_setup(offset=0.01)
    res = run_weights(axis="X", near_distance=0.001)
    assert len(res.unmatched_verts) == 2 and res.near_symmetric_verts == 0
    assert ob.data.vertices[vi].select


def test_near_distance_validation(clean_scene):
    from repolygonmesh.weights import WeightSettings
    assert WeightSettings(tolerance=1e-3, near_distance=1e-5).effective_near_distance == 1e-3
    assert WeightSettings(tolerance=1e-4, near_distance=1e-2).effective_near_distance == 1e-2
    rna = bpy.ops.object.repolygonmesh_symmetrize_weights.get_rna_type().properties
    assert rna["near_distance"].hard_min == 0.0 and rna["near_distance"].default == pytest.approx(0.001)
    assert rna["weight_tolerance"].default == pytest.approx(0.001)
    # A near distance below the tolerance behaves like the tolerance (no near search beyond it).
    ob, vi = _near_setup(offset=0.0005)
    res = run_weights(axis="X", tolerance=1e-4, near_distance=1e-6)
    assert len(res.unmatched_verts) == 2
    # Equal to/greater than the offset: accepted.
    res = run_weights(axis="X", tolerance=1e-4, near_distance=0.001)
    assert res.unmatched_verts == []


def test_combined_unmatched_reported_once(clean_scene):
    """Mesh + weights: the mesh keeps its unmatched-vertex warning; the weight part adds none."""
    ob, vi = _near_setup(offset=0.0005)
    assert bpy.ops.mesh.repolygonmesh_symmetrize(axis="X", mode="SYNC", also_weights=True) == {"FINISHED"}
    import repolygonmesh.operators as ops
    assert len(ops.LAST_RESULT.unmatched_verts) == 2
    assert ops.LAST_WEIGHT_RESULT.unmatched_verts == []
    assert ops.LAST_WEIGHT_RESULT.near_symmetric_verts == 2
    msg = ops._format_report(ops.LAST_RESULT, False, 1) + "; " + "; ".join(
        ops._format_weight_report(ops.LAST_WEIGHT_RESULT, include_unmatched=False))
    assert msg.count("have no mirror counterpart") == 1
