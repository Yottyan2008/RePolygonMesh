# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""pytest configuration: load ``bpy`` (the Blender Python module) and enable the
add-on the same way Blender does (``addon_utils.enable`` -> ``register()``)."""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.dirname(os.path.abspath(__file__))
for p in (ROOT, TESTS):
    if p not in sys.path:
        sys.path.insert(0, p)

bpy = pytest.importorskip("bpy")

import addon_utils  # noqa: E402  (provided by bpy)

ADDON = "repolygonmesh"


@pytest.fixture(scope="session")
def addon():
    mod = addon_utils.enable(ADDON, default_set=True, handle_error=_raise)
    assert mod is not None, "add-on failed to enable"
    yield mod
    addon_utils.disable(ADDON, default_set=True, handle_error=_raise)


def _raise(ex):
    raise ex


@pytest.fixture
def clean_scene(addon):
    """Empty scene in Object Mode before each test."""
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for ma in list(bpy.data.materials):
        bpy.data.materials.remove(ma)
    yield addon
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
