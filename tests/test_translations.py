# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every user visible string must have a Japanese translation."""

import re
import string
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent / "repolygonmesh"


def _ja():
    from repolygonmesh import translations
    return translations.translations_dict["ja_JP"]


def _ui_strings():
    from repolygonmesh.properties import PROPERTY_NAMES
    out = set()
    rnas = [
        bpy.ops.mesh.repolygonmesh_symmetrize.get_rna_type(),
        bpy.ops.mesh.repolygonmesh_analyze.get_rna_type(),
        bpy.ops.object.repolygonmesh_symmetrize_weights.get_rna_type(),
        bpy.context.scene.repolygonmesh.bl_rna,
    ]
    for rna in rnas[:3]:
        out.add(("Operator", rna.name))
        out.add(("*", rna.description))
    for rna in rnas:
        for ident in PROPERTY_NAMES:
            if ident not in rna.properties:
                continue
            prop = rna.properties[ident]
            out.add(("*", prop.name))
            out.add(("*", prop.description))
            if prop.type == "ENUM":
                for item in prop.enum_items:
                    out.add(("*", item.name))
                    out.add(("*", item.description))
    # Labels drawn with an explicit text.
    for path in (ROOT / "operators.py", ROOT / "ui.py"):
        for m in re.findall(r'label\(text="((?:[^"\\]|\\.)*)"', path.read_text(encoding="utf-8")):
            out.add(("*", m))
    out.add(("*", bpy.types.VIEW3D_PT_repolygonmesh.bl_label))
    # Names that are language neutral.
    neutral = {"X", "Y", "Z", "+ → −", "− → +"}
    return {(c, m) for c, m in out if m and m not in neutral}


def _report_strings():
    src = (ROOT / "operators.py").read_text(encoding="utf-8")
    found = re.findall(r'rpt_\(\s*"((?:[^"\\]|\\.)*)"', src)
    assert found
    return {("*", m) for m in found}


def test_ui_strings_translated(clean_scene):
    ja = _ja()
    missing = [k for k in _ui_strings() if k not in ja]
    assert not missing, missing


def test_report_strings_translated(clean_scene):
    ja = _ja()
    missing = [k for k in _report_strings() if k not in ja]
    assert not missing, missing


def test_placeholders_match(clean_scene):
    fmt = string.Formatter()
    for (_ctx, msgid), msgstr in _ja().items():
        a = sorted(f for _, f, _, _ in fmt.parse(msgid) if f)
        b = sorted(f for _, f, _, _ in fmt.parse(msgstr) if f)
        assert a == b, msgid
        assert msgstr.strip() and msgstr != msgid


def test_translation_registered_by_addon(clean_scene, monkeypatch):
    """``register()`` hands the dictionary to ``bpy.app.translations`` under the
    package name.  (The PyPI ``bpy`` build has no i18n support, so the actual
    Japanese UI can only be checked inside Blender.)"""
    import repolygonmesh
    from repolygonmesh import translations

    calls = []
    real_register = translations.register
    monkeypatch.setattr(translations, "register", lambda pkg: (calls.append(pkg), real_register(pkg)))
    repolygonmesh.unregister()
    repolygonmesh.register()
    assert calls == ["repolygonmesh"]
    assert "ja_JP" in translations.translations_dict
