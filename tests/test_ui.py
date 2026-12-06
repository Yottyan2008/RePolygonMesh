# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw functions run against a recording layout (background ``bpy`` cannot draw UI)."""

import bpy
import pytest


class _OpProps:
    def __init__(self, idname):
        mod, name = idname.split(".")
        self._rna = getattr(getattr(bpy.ops, mod), name).get_rna_type()
        self.values = {}

    @property
    def bl_rna(self):
        return self._rna

    def __getattr__(self, key):
        rna = object.__getattribute__(self, "_rna")
        if key in rna.properties:
            values = object.__getattribute__(self, "values")
            return values.get(key, rna.properties[key].default)
        raise AttributeError(key)

    def __setattr__(self, key, value):
        if key.startswith("_") or key == "values":
            object.__setattr__(self, key, value)
            return
        assert key in self._rna.properties, key
        self.values[key] = value


class RecordingLayout:
    def __init__(self, log):
        self.log = log
        self.use_property_split = False
        self.use_property_decorate = True
        self.active = True
        self.scale_y = 1.0

    def column(self, **_kw):
        return RecordingLayout(self.log)

    row = column

    def separator(self, **_kw):
        pass

    def label(self, text="", **_kw):
        self.log.append(("label", text))

    def prop(self, data, name, **_kw):
        assert name in data.bl_rna.properties, name
        self.log.append(("prop", name))

    def operator(self, idname, **_kw):
        mod, name = idname.split(".")
        assert getattr(getattr(bpy.ops, mod), name).idname() is not None
        props = _OpProps(idname)
        self.log.append(("operator", idname, props))
        return props


class _Fake:
    def __init__(self, layout, **attrs):
        self.layout = layout
        for k, v in attrs.items():
            setattr(self, k, v)


def test_panel_draw(clean_scene):
    log = []
    panel = _Fake(RecordingLayout(log))
    bpy.types.VIEW3D_PT_repolygonmesh.draw(panel, bpy.context)
    props = [e[1] for e in log if e[0] == "prop"]
    for name in ("axis", "direction", "mode", "quad_method", "ngon_method", "center_faces",
                 "tolerance", "selected_only", "select_problems"):
        assert name in props
    for name in ("also_weights", "weight_groups", "create_missing_groups", "near_distance", "weight_tolerance"):
        assert name in props
    assert ("label", "Weights") in log
    ops = [e for e in log if e[0] == "operator"]
    assert [e[1] for e in ops] == ["mesh.repolygonmesh_symmetrize", "mesh.repolygonmesh_analyze",
                                   "object.repolygonmesh_symmetrize_weights"]
    # Buttons pass every sidebar option the operator has explicitly.
    assert ops[0][2].values["axis"] == bpy.context.scene.repolygonmesh.axis
    assert len(ops[0][2].values) == 14
    assert set(ops[2][2].values) == {"axis", "direction", "tolerance", "selected_only", "select_problems",
                                     "weight_groups", "create_missing_groups", "near_distance",
                                     "weight_tolerance"}


def test_menu_draw(clean_scene):
    import repolygonmesh.ui as ui
    log = []
    ui.menu_func(_Fake(RecordingLayout(log)), bpy.context)
    assert [e[1] for e in log if e[0] == "operator"] == ["mesh.repolygonmesh_symmetrize",
                                                        "mesh.repolygonmesh_analyze",
                                                        "object.repolygonmesh_symmetrize_weights"]
    log = []
    ui.menu_func_weights(_Fake(RecordingLayout(log)), bpy.context)
    assert [e[1] for e in log if e[0] == "operator"] == ["object.repolygonmesh_symmetrize_weights"]
    assert ui.menu_func_weights in bpy.types.VIEW3D_MT_paint_weight._dyn_ui_initialize()


@pytest.mark.parametrize("op_name", ["mesh.repolygonmesh_symmetrize", "mesh.repolygonmesh_analyze",
                                     "object.repolygonmesh_symmetrize_weights"])
def test_redo_panel_draw(clean_scene, op_name):
    """Each operator's own ``draw`` only uses properties the operator has."""
    log = []
    fake = _OpProps(op_name)
    object.__setattr__(fake, "layout", RecordingLayout(log))
    op_cls = {
        "mesh.repolygonmesh_symmetrize": bpy.types.MESH_OT_repolygonmesh_symmetrize,
        "mesh.repolygonmesh_analyze": bpy.types.MESH_OT_repolygonmesh_analyze,
        "object.repolygonmesh_symmetrize_weights": bpy.types.OBJECT_OT_repolygonmesh_symmetrize_weights,
    }[op_name]
    op_cls.draw(fake, bpy.context)
    props = [e[1] for e in log if e[0] == "prop"]
    assert "axis" in props and "direction" in props
    if op_name.endswith("weights"):
        assert "weight_groups" in props and "mode" not in props
