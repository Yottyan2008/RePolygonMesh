# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators of RePolygonMesh."""

import bmesh
import bpy
from bpy.app.translations import pgettext_rpt as rpt_

from . import core, weights
from .properties import AXIS_INDEX, PROPERTY_NAMES, common_properties, weight_properties


LAST_RESULT = None
"""Summary of the last split-pattern run (counts only); handy for scripting and tests."""

LAST_WEIGHT_RESULT = None
"""Summary of the last weight run (counts only)."""


def _target_objects(context):
    """Mesh objects to process, de-duplicated by mesh data."""
    if context.mode == "PAINT_WEIGHT":
        ob = context.active_object
        return [ob] if ob is not None and ob.type == "MESH" else []
    if context.mode == "EDIT_MESH":
        objs = list(getattr(context, "objects_in_mode_unique_data", None) or [])
        if not objs and context.edit_object and context.edit_object.type == "MESH":
            objs = [context.edit_object]
        return objs
    objs = [o for o in (context.selected_editable_objects or []) if o.type == "MESH"]
    active = context.active_object
    if active is not None and active.type == "MESH" and active not in objs and not objs:
        objs.append(active)
    seen = set()
    unique = []
    for o in objs:
        if o.data.as_pointer() in seen:
            continue
        seen.add(o.data.as_pointer())
        unique.append(o)
    return unique


def _settings_from(op, dry_run):
    return core.Settings(
        axis=AXIS_INDEX[op.axis],
        direction=op.direction,
        tolerance=op.tolerance,
        mode=op.mode,
        quad_method=op.quad_method,
        ngon_method=op.ngon_method,
        center_faces=op.center_faces,
        selected_only=op.selected_only,
        dry_run=dry_run,
    )


def _weight_settings_from(op):
    return weights.WeightSettings(
        axis=AXIS_INDEX[op.axis],
        direction=op.direction,
        tolerance=op.tolerance,
        groups=op.weight_groups,
        create_missing=op.create_missing_groups,
        selected_only=op.selected_only,
        near_distance=op.near_distance,
        weight_tolerance=op.weight_tolerance,
    )


def _shape_coord_layer(ob, bm):
    """In Edit Mode the vertex coordinates are those of the active shape key;
    return the basis layer so that matching always happens on the basis shape."""
    me = ob.data
    if me.shape_keys is not None and ob.active_shape_key_index != 0:
        ref = me.shape_keys.reference_key
        if ref is not None:
            return bm.verts.layers.shape.get(ref.name)
    return None


def _process_object_mode(ob, settings, select_problems, wsettings=None):
    """Process a mesh that is not in Edit Mode (from_mesh / to_mesh)."""
    me = ob.data
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        corner_normals = None
        corner_layer = None
        if not settings.dry_run and me.has_custom_normals:
            # Remember the final normal of every corner.  New corners created by the
            # rebuild inherit the layer value from the corner of the same vertex in
            # the original region, so the normals can be restored exactly.
            corner_normals = [tuple(n.vector) for n in me.corner_normals]
            corner_layer = bm.loops.layers.int.new("_repolygonmesh_corner")
            i = 0
            for f in bm.faces:
                for loop in f.loops:
                    loop[corner_layer] = i
                    i += 1
        result = core.process(bm, settings)
        wresult = None
        if wsettings is not None and not settings.dry_run:
            # Vertices are never added/removed/moved, so the mirror map is unchanged.
            wresult = weights.symmetrize_weights(bm, wsettings, ob.vertex_groups)
        selection_replaced = core.apply_selection(bm, result, select_problems, settings.dry_run)
        if settings.dry_run:
            # Only the selection may change.
            if selection_replaced:
                bm.to_mesh(me)
                me.update()
            return result, wresult
        if not (result.changed or selection_replaced or (wresult is not None and wresult.changed)):
            return result, wresult  # nothing to write back
        new_normals = None
        if corner_layer is not None:
            if result.changed:
                new_normals = [corner_normals[loop[corner_layer]] for f in bm.faces for loop in f.loops]
            bm.loops.layers.int.remove(corner_layer)
        bm.to_mesh(me)
        if new_normals is not None:
            me.normals_split_custom_set(new_normals)
        me.update()
        return result, wresult
    finally:
        bm.free()


def _process_edit_mode(ob, settings, select_problems, wsettings=None):
    """Process a mesh in Edit Mode (from_edit_mesh / update_edit_mesh)."""
    me = ob.data
    bm = bmesh.from_edit_mesh(me)
    coord_layer = _shape_coord_layer(ob, bm)
    result = core.process(bm, settings, coord_layer=coord_layer)
    wresult = None
    if wsettings is not None and not settings.dry_run:
        wresult = weights.symmetrize_weights(bm, wsettings, ob.vertex_groups, coord_layer=coord_layer)
    core.apply_selection(bm, result, select_problems, settings.dry_run)
    bmesh.update_edit_mesh(me, loop_triangles=True, destructive=result.changed)
    return result, wresult


def _weights_object_mode(ob, wsettings, select_problems):
    """Weights only, Object Mode or Weight Paint Mode (from_mesh / to_mesh)."""
    me = ob.data
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        wresult = weights.symmetrize_weights(bm, wsettings, ob.vertex_groups)
        selected = select_problems and weights.select_unmatched(bm, wresult)
        if wresult.changed or selected:
            bm.to_mesh(me)
            me.update()
        return wresult
    finally:
        bm.free()


def _weights_edit_mode(ob, wsettings, select_problems):
    me = ob.data
    bm = bmesh.from_edit_mesh(me)
    wresult = weights.symmetrize_weights(bm, wsettings, ob.vertex_groups, coord_layer=_shape_coord_layer(ob, bm))
    if select_problems:
        weights.select_unmatched(bm, wresult)
    bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    return wresult


def _needs_object_mode(objs):
    """Edit Mode meshes with custom normals are processed in Object Mode so that the
    custom normals can be restored exactly."""
    for ob in objs:
        ob.update_from_editmode()
        if ob.data.has_custom_normals:
            return True
    return False


def _format_report(result, dry_run, n_objects):
    lines = []
    if dry_run:
        if result.fixed_regions:
            lines.append(rpt_("{count} region(s) differ from the mirror side and can be fixed").format(
                count=result.fixed_regions))
        else:
            lines.append(rpt_("Split pattern is already symmetric"))
    else:
        if result.changed:
            lines.append(rpt_("Fixed {regions} region(s), triangulated {faces} source face(s)").format(
                regions=result.fixed_regions, faces=result.triangulated_faces))
        else:
            lines.append(rpt_("Already symmetric, nothing to change"))
        if result.center_split_faces:
            lines.append(rpt_("{count} face(s) crossing the mirror plane were cut along the plane").format(
                count=result.center_split_faces))
    if result.center_kept_faces:
        lines.append(rpt_("{count} face(s) crossing the mirror plane were left untriangulated").format(
            count=result.center_kept_faces))
    if result.center_triangulated_faces:
        lines.append(rpt_(
            "{count} face(s) crossing the mirror plane were triangulated (result may be asymmetric)"
        ).format(count=result.center_triangulated_faces))
    if result.unmatched_verts:
        lines.append(rpt_("{count} vertex(es) have no mirror counterpart").format(
            count=len(result.unmatched_verts)))
    if result.problem_faces:
        lines.append(rpt_("{count} face(s) could not be matched with the mirror side and were left unchanged")
                     .format(count=len(result.problem_faces)))
    if result.center_asym_faces:
        lines.append(rpt_("{count} face(s) crossing the mirror plane are asymmetric and cannot be fixed")
                     .format(count=len(result.center_asym_faces)))
    if n_objects > 1:
        lines.insert(0, rpt_("{count} object(s)").format(count=n_objects))
    return "; ".join(lines)


def _names(names, limit=5):
    shown = ", ".join(names[:limit])
    return shown + (", \u2026" if len(names) > limit else "")


def _format_weight_report(wres, include_unmatched=True):
    lines = []
    if wres.no_groups:
        lines.append(rpt_("No vertex groups to symmetrize"))
        return lines
    if wres.mirrored_verts or wres.averaged_verts:
        lines.append(rpt_("Mirrored the weights of {count} vertex(es), averaged {center} center vertex(es)").format(
            count=wres.mirrored_verts, center=wres.averaged_verts))
    else:
        lines.append(rpt_("Weights are already symmetric"))
    if wres.created_groups:
        lines.append(rpt_("Created {count} missing mirrored vertex group(s): {names}").format(
            count=len(wres.created_groups), names=_names(wres.created_groups)))
    if wres.missing_groups:
        lines.append(rpt_("{count} vertex group(s) have no mirrored group and were skipped: {names}").format(
            count=len(wres.missing_groups), names=_names(wres.missing_groups)))
    if wres.locked_groups:
        lines.append(rpt_("{count} locked vertex group(s) were skipped: {names}").format(
            count=len(wres.locked_groups), names=_names(wres.locked_groups)))
    if include_unmatched and wres.unmatched_verts:
        lines.append(rpt_("{count} vertex(es) have no mirror counterpart").format(
            count=len(wres.unmatched_verts)))
    return lines


def _weight_warning(wres, include_unmatched=True):
    return bool((include_unmatched and wres.unmatched_verts) or wres.missing_groups
                or wres.locked_groups or wres.created_groups)


def _strip_weights(wres):
    out = weights.WeightResult(
        no_groups=wres.no_groups,
        mirrored_verts=wres.mirrored_verts,
        averaged_verts=wres.averaged_verts,
        created_groups=list(wres.created_groups),
        missing_groups=list(wres.missing_groups),
        locked_groups=list(wres.locked_groups),
    )
    out.unmatched_verts = [None] * len(wres.unmatched_verts)
    out.near_symmetric_verts = wres.near_symmetric_verts
    return out


def draw_options(layout, data, kind="MESH"):
    """Draw the options of ``data`` (operator or scene settings).

    ``kind``: "PANEL" (everything), "MESH" (symmetrize operator), "ANALYZE" or "WEIGHTS".
    """
    full = kind in {"PANEL", "MESH"}
    """Draw the options of ``data`` (operator or scene settings)."""
    layout.use_property_split = True
    layout.use_property_decorate = False
    col = layout.column()
    col.prop(data, "axis", expand=True)
    col.prop(data, "direction", expand=True)
    if full:
        col.separator()
        col.prop(data, "mode")
        sub = col.column()
        sub.active = data.mode == "TRIANGULATE"
        sub.prop(data, "quad_method")
        sub.prop(data, "ngon_method")
        sub.prop(data, "center_faces")
    col.separator()
    col.prop(data, "tolerance")
    col.prop(data, "selected_only")
    col.prop(data, "select_problems")
    if kind in {"PANEL", "MESH", "WEIGHTS"}:
        col.separator()
        col.label(text="Weights")
        if kind != "WEIGHTS":
            col.prop(data, "also_weights")
        sub = col.column()
        sub.active = kind != "MESH" or data.also_weights
        sub.prop(data, "weight_groups")
        sub.prop(data, "create_missing_groups")
        sub.prop(data, "near_distance")
        sub.prop(data, "weight_tolerance")


def fill_unset_from_settings(op, settings):
    """Copy the sidebar settings into every option the caller did not set."""
    if settings is None:
        return
    for name in PROPERTY_NAMES:
        if not hasattr(op, name):
            continue  # option not used by this operator
        if not op.properties.is_property_set(name):
            setattr(op, name, getattr(settings, name))


class _RePolygonMeshBase:
    @classmethod
    def poll(cls, context):
        if context.mode not in {"OBJECT", "EDIT_MESH"}:
            return False
        ob = context.active_object
        if ob is not None and ob.type == "MESH":
            return True
        return any(o.type == "MESH" for o in (context.selected_editable_objects or []))

    def invoke(self, context, event):
        # Menu entries and shortcuts take unset options from the sidebar settings.
        fill_unset_from_settings(self, getattr(context.scene, "repolygonmesh", None))
        return self.execute(context)

    def run(self, context, dry_run):
        objs = _target_objects(context)
        if not objs:
            self.report({"ERROR"}, rpt_("No mesh object to process"))
            return {"CANCELLED"}
        settings = _settings_from(self, dry_run)
        wsettings = _weight_settings_from(self) if (not dry_run and self.also_weights) else None
        total = core.Result()
        wtotal = weights.WeightResult(no_groups=True) if wsettings is not None else None
        in_edit = context.mode == "EDIT_MESH"
        toggle = in_edit and not dry_run and _needs_object_mode(objs)
        if toggle:
            bpy.ops.object.mode_set(mode="OBJECT")
        try:
            for ob in objs:
                if in_edit and not toggle:
                    res, wres = _process_edit_mode(ob, settings, self.select_problems, wsettings)
                else:
                    res, wres = _process_object_mode(ob, settings, self.select_problems, wsettings)
                # Element references are only valid while the BMesh lives.
                total.merge(_strip(res))
                if wres is not None:
                    wtotal.merge(_strip_weights(wres))
        finally:
            if toggle:
                bpy.ops.object.mode_set(mode="EDIT")
        global LAST_RESULT, LAST_WEIGHT_RESULT
        LAST_RESULT = total
        LAST_WEIGHT_RESULT = wtotal
        msg = _format_report(total, dry_run, len(objs))
        problems = total.problem_count > 0
        if wtotal is not None:
            # Unmatched vertices are the same as for the split pattern: reported once.
            msg += "; " + "; ".join(_format_weight_report(wtotal, include_unmatched=False))
            problems = problems or _weight_warning(wtotal, include_unmatched=False)
        if problems and self.select_problems:
            msg += "; " + rpt_("Problem elements have been selected")
        self.report({"WARNING"} if problems else {"INFO"}, msg)
        return {"FINISHED"}


def _strip(res):
    """Replace element lists with plain placeholders (counts stay correct)."""
    out = core.Result(
        fixed_regions=res.fixed_regions,
        triangulated_faces=res.triangulated_faces,
        center_split_faces=res.center_split_faces,
        center_triangulated_faces=res.center_triangulated_faces,
        center_kept_faces=res.center_kept_faces,
    )
    out.unmatched_verts = [None] * len(res.unmatched_verts)
    out.problem_faces = [None] * len(res.problem_faces)
    out.center_asym_faces = [None] * len(res.center_asym_faces)
    out.mismatched_faces = [None] * len(res.mismatched_faces)
    return out


class MESH_OT_repolygonmesh_symmetrize(_RePolygonMeshBase, bpy.types.Operator):
    """Make the triangle split pattern of the target side the mirror image of the source side"""

    bl_idname = "mesh.repolygonmesh_symmetrize"
    bl_label = "Symmetrize Split Pattern"
    bl_options = {"REGISTER", "UNDO"}

    __annotations__ = common_properties()

    def execute(self, context):
        return self.run(context, dry_run=False)

    def draw(self, context):
        draw_options(self.layout, self, kind="MESH")


class MESH_OT_repolygonmesh_analyze(_RePolygonMeshBase, bpy.types.Operator):
    """Report and select faces whose split pattern differs from the mirror side, without changing the mesh"""

    bl_idname = "mesh.repolygonmesh_analyze"
    bl_label = "Analyze Symmetry"
    bl_options = {"REGISTER", "UNDO"}

    __annotations__ = common_properties()

    def execute(self, context):
        return self.run(context, dry_run=True)

    def draw(self, context):
        draw_options(self.layout, self, kind="ANALYZE")


class OBJECT_OT_repolygonmesh_symmetrize_weights(bpy.types.Operator):
    """Mirror the vertex group weights of the source side to the target side (left/right group names are swapped)"""

    bl_idname = "object.repolygonmesh_symmetrize_weights"
    bl_label = "Symmetrize Weights"
    bl_options = {"REGISTER", "UNDO"}

    __annotations__ = weight_properties()

    @classmethod
    def poll(cls, context):
        if context.mode not in {"OBJECT", "EDIT_MESH", "PAINT_WEIGHT"}:
            return False
        ob = context.active_object
        if ob is not None and ob.type == "MESH":
            return True
        return context.mode == "OBJECT" and any(
            o.type == "MESH" for o in (context.selected_editable_objects or []))

    def invoke(self, context, event):
        fill_unset_from_settings(self, getattr(context.scene, "repolygonmesh", None))
        return self.execute(context)

    def draw(self, context):
        draw_options(self.layout, self, kind="WEIGHTS")

    def execute(self, context):
        objs = _target_objects(context)
        if not objs:
            self.report({"ERROR"}, rpt_("No mesh object to process"))
            return {"CANCELLED"}
        wsettings = _weight_settings_from(self)
        total = weights.WeightResult(no_groups=True)
        in_edit = context.mode == "EDIT_MESH"
        for ob in objs:
            if in_edit:
                wres = _weights_edit_mode(ob, wsettings, self.select_problems)
            else:
                wres = _weights_object_mode(ob, wsettings, self.select_problems)
            total.merge(_strip_weights(wres))
        global LAST_WEIGHT_RESULT
        LAST_WEIGHT_RESULT = total
        lines = _format_weight_report(total)
        if len(objs) > 1:
            lines.insert(0, rpt_("{count} object(s)").format(count=len(objs)))
        warn = _weight_warning(total) or total.no_groups
        if total.unmatched_verts and self.select_problems:
            lines.append(rpt_("Problem elements have been selected"))
        self.report({"WARNING"} if warn else {"INFO"}, "; ".join(lines))
        return {"FINISHED"}


classes = (
    MESH_OT_repolygonmesh_symmetrize,
    MESH_OT_repolygonmesh_analyze,
    OBJECT_OT_repolygonmesh_symmetrize_weights,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
