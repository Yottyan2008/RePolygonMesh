# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panel and menu entries."""

import bpy

from .operators import (
    MESH_OT_repolygonmesh_analyze,
    MESH_OT_repolygonmesh_symmetrize,
    OBJECT_OT_repolygonmesh_symmetrize_weights,
    draw_options,
)
from .properties import PROPERTY_NAMES


def _operator_button(layout, settings, idname, icon, text=None):
    if text is None:
        op = layout.operator(idname, icon=icon)
    else:
        op = layout.operator(idname, icon=icon, text=text)
    for name in PROPERTY_NAMES:
        if hasattr(op, name):  # each operator uses a subset of the options
            setattr(op, name, getattr(settings, name))
    return op


class VIEW3D_PT_repolygonmesh(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "RePolygonMesh"
    bl_label = "Symmetric Split"

    @classmethod
    def poll(cls, context):
        return context.mode in {"OBJECT", "EDIT_MESH", "PAINT_WEIGHT"}

    def draw(self, context):
        settings = context.scene.repolygonmesh
        layout = self.layout
        draw_options(layout, settings, kind="PANEL")
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = 1.3
        _operator_button(col, settings, MESH_OT_repolygonmesh_symmetrize.bl_idname, "MOD_MIRROR")
        _operator_button(col, settings, MESH_OT_repolygonmesh_analyze.bl_idname, "VIEWZOOM")
        col.separator()
        _operator_button(col, settings, OBJECT_OT_repolygonmesh_symmetrize_weights.bl_idname, "MOD_VERTEX_WEIGHT")


def menu_func(self, context):
    layout = self.layout
    layout.separator()
    layout.operator(MESH_OT_repolygonmesh_symmetrize.bl_idname, icon="MOD_MIRROR")
    layout.operator(MESH_OT_repolygonmesh_analyze.bl_idname, icon="VIEWZOOM")
    layout.operator(OBJECT_OT_repolygonmesh_symmetrize_weights.bl_idname, icon="MOD_VERTEX_WEIGHT")


def menu_func_weights(self, context):
    layout = self.layout
    layout.separator()
    layout.operator(OBJECT_OT_repolygonmesh_symmetrize_weights.bl_idname, icon="MOD_VERTEX_WEIGHT")


MENUS = ("VIEW3D_MT_edit_mesh", "VIEW3D_MT_edit_mesh_faces")
WEIGHT_MENUS = ("VIEW3D_MT_paint_weight",)

classes = (VIEW3D_PT_repolygonmesh,)


def _menus():
    for name in MENUS:
        yield name, menu_func
    for name in WEIGHT_MENUS:
        yield name, menu_func_weights


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    for name, func in _menus():
        menu = getattr(bpy.types, name, None)
        if menu is not None:
            menu.append(func)


def unregister():
    for name, func in _menus():
        menu = getattr(bpy.types, name, None)
        if menu is not None:
            menu.remove(func)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
