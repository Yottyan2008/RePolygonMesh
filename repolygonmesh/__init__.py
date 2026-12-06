# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""RePolygonMesh - make the triangle split pattern of a symmetric mesh symmetric.

Blender Extension (Blender 5.2 LTS and later).  See ``blender_manifest.toml``.
"""

if "bpy" in locals():
    import importlib

    for _mod in (core, properties, operators, ui, translations):  # noqa: F821
        importlib.reload(_mod)
else:
    from . import core, operators, properties, translations, ui  # noqa: F401

import bpy  # noqa: E402,F401  (kept for the reload check above)

_modules = (properties, operators, ui)


def register():
    translations.register(__package__)
    for mod in _modules:
        mod.register()


def unregister():
    for mod in reversed(_modules):
        mod.unregister()
    translations.unregister(__package__)
