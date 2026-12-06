# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Property definitions shared by the scene settings and the operators."""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty

AXIS_ITEMS = (
    ("X", "X", "Mirror across the local YZ plane (X = 0)"),
    ("Y", "Y", "Mirror across the local XZ plane (Y = 0)"),
    ("Z", "Z", "Mirror across the local XY plane (Z = 0)"),
)

DIRECTION_ITEMS = (
    ("POS_TO_NEG", "+ → −", "Copy the split pattern of the + side to the − side"),
    ("NEG_TO_POS", "− → +", "Copy the split pattern of the − side to the + side"),
)

MODE_ITEMS = (
    ("TRIANGULATE", "Triangulate Symmetrically",
     "Triangulate the quads/n-gons of the source side with the chosen method, "
     "then mirror every split to the target side"),
    ("SYNC", "Sync Existing Splits",
     "Only make the existing splits of the target side match the source side, "
     "without triangulating source faces"),
)

QUAD_METHOD_ITEMS = (
    ("BEAUTY", "Beauty", "Split the quads in nice triangles, slower method"),
    ("FIXED", "Fixed", "Split the quads on the first and third vertices"),
    ("ALTERNATE", "Fixed Alternate", "Split the quads on the 2nd and 4th vertices"),
    ("SHORT_EDGE", "Shortest Diagonal", "Split the quads along their shortest diagonal"),
    ("LONG_EDGE", "Longest Diagonal", "Split the quads along their longest diagonal"),
)

NGON_METHOD_ITEMS = (
    ("BEAUTY", "Beauty", "Arrange the new triangles evenly (slow)"),
    ("EAR_CLIP", "Clip", "Split the polygons with an ear clipping algorithm"),
)

CENTER_ITEMS = (
    ("KEEP", "Keep", "Leave faces crossing the mirror plane untouched"),
    ("TRIANGULATE", "Triangulate", "Triangulate faces crossing the mirror plane anyway "
     "(the result cannot be symmetric)"),
)

WEIGHT_GROUP_ITEMS = (
    ("ALL", "All Groups", "Symmetrize every vertex group"),
    ("ACTIVE", "Active Group Only", "Symmetrize only the active vertex group and its left/right partner"),
)

AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}


def common_properties():
    """Return a fresh dict of property annotations (one instance per class)."""
    return {
        "axis": EnumProperty(
            name="Mirror Axis",
            description="Axis (in object local space) perpendicular to the mirror plane",
            items=AXIS_ITEMS,
            default="X",
        ),
        "direction": EnumProperty(
            name="Direction",
            description="Which side is the source (kept as is) and which side is changed",
            items=DIRECTION_ITEMS,
            default="POS_TO_NEG",
        ),
        "mode": EnumProperty(
            name="Mode",
            description="What to do with faces that are not triangulated yet",
            items=MODE_ITEMS,
            default="TRIANGULATE",
        ),
        "quad_method": EnumProperty(
            name="Quad Method",
            description="Method for splitting the quads of the source side into triangles",
            items=QUAD_METHOD_ITEMS,
            default="BEAUTY",
        ),
        "ngon_method": EnumProperty(
            name="N-gon Method",
            description="Method for splitting the n-gons of the source side into triangles",
            items=NGON_METHOD_ITEMS,
            default="BEAUTY",
        ),
        "center_faces": EnumProperty(
            name="Center Faces",
            description="What to do with quads/n-gons that cross the mirror plane and "
                        "cannot be split symmetrically",
            items=CENTER_ITEMS,
            default="KEEP",
        ),
        "tolerance": FloatProperty(
            name="Tolerance",
            description="Maximum distance between a mirrored vertex and its counterpart, "
                        "and distance from the mirror plane counted as “on the plane”",
            default=0.0001,
            min=0.0,
            soft_max=0.1,
            step=0.001,
            precision=6,
            subtype="DISTANCE",
        ),
        "selected_only": BoolProperty(
            name="Selected Only",
            description="Only process selected faces (and their mirror counterparts)",
            default=False,
        ),
        "select_problems": BoolProperty(
            name="Select Problems",
            description="Select the elements that could not be matched with the other side",
            default=True,
        ),
        "also_weights": BoolProperty(
            name="Also Symmetrize Weights",
            description="After fixing the split pattern, also mirror the vertex group weights "
                        "from the source side to the target side",
            default=False,
        ),
        "weight_groups": EnumProperty(
            name="Vertex Groups",
            description="Which vertex groups to symmetrize",
            items=WEIGHT_GROUP_ITEMS,
            default="ALL",
        ),
        "near_distance": FloatProperty(
            name="Near Distance",
            description="For a vertex without mirror counterpart, search this far around its mirrored "
                        "position for a near vertex; if that vertex already has the mirrored weights, the "
                        "vertex is not reported as a problem (values below the tolerance use the tolerance)",
            default=0.001,
            min=0.0,
            soft_max=0.1,
            step=0.01,
            precision=5,
            subtype="DISTANCE",
        ),
        "weight_tolerance": FloatProperty(
            name="Weight Tolerance",
            description="Maximum weight difference for a near vertex to count as already symmetric",
            default=0.001,
            min=0.0,
            max=1.0,
            step=0.01,
            precision=4,
        ),
        "create_missing_groups": BoolProperty(
            name="Create Missing Mirrored Groups",
            description="Create the left/right partner of a vertex group when it does not exist "
                        "but the source side has weights in the group",
            default=True,
        ),
    }


PROPERTY_NAMES = tuple(common_properties().keys())

WEIGHT_PROPERTY_NAMES = (
    "axis", "direction", "tolerance", "selected_only", "select_problems",
    "weight_groups", "create_missing_groups", "near_distance", "weight_tolerance",
)


def weight_properties():
    """Property annotations of the weight operator (subset of the common ones)."""
    props = common_properties()
    return {name: props[name] for name in WEIGHT_PROPERTY_NAMES}


class REPOLYGONMESH_PG_settings(bpy.types.PropertyGroup):
    """Settings shown in the sidebar panel."""

    __annotations__ = common_properties()


classes = (REPOLYGONMESH_PG_settings,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.repolygonmesh = PointerProperty(type=REPOLYGONMESH_PG_settings)


def unregister():
    del bpy.types.Scene.repolygonmesh
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
