# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Packaging: build the extension zip, validate it with Blender's own extension
tool and install it with ``bpy.ops.extensions.package_install_files``."""

import os
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

import bpy
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_zip  # noqa: E402


def _blender_ext_cli():
    scripts = Path(bpy.utils.system_resource("SCRIPTS"))
    cli = scripts / "addons_core" / "bl_pkg" / "cli" / "blender_ext.py"
    if not cli.is_file():
        pytest.fail(f"{cli} not found in the bpy package")
    return str(cli)


@pytest.fixture(scope="module")
def built_zip(tmp_path_factory):
    return build_zip.build(tmp_path_factory.mktemp("dist"))


def test_zip_layout(built_zip):
    with zipfile.ZipFile(built_zip) as zf:
        names = set(zf.namelist())
    assert built_zip.name == "repolygonmesh-1.0.0.zip"
    assert {"blender_manifest.toml", "__init__.py", "core.py", "operators.py", "properties.py",
            "translations.py", "ui.py"} <= names
    assert not [n for n in names if "__pycache__" in n or n.endswith(".pyc")]


def test_license_shipped_in_zip(built_zip):
    """The GPL text is distributed with the extension and matches the repository's LICENSE."""
    root_license = (ROOT / "LICENSE").read_bytes()
    assert b"GNU GENERAL PUBLIC LICENSE" in root_license and b"Version 3" in root_license
    assert (ROOT / "repolygonmesh" / "LICENSE").read_bytes() == root_license
    with zipfile.ZipFile(built_zip) as zf:
        assert zf.read("LICENSE") == root_license


def test_manifest_and_zip_validate_with_blender_tool(built_zip):
    cli = _blender_ext_cli()
    for target in (str(ROOT / "repolygonmesh"), str(built_zip)):
        proc = subprocess.run([sys.executable, cli, "validate", target], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stdout + proc.stderr


def test_blender_tool_build_matches(tmp_path, built_zip):
    """``blender --command extension build`` (same code) produces the same file list."""
    cli = _blender_ext_cli()
    proc = subprocess.run([sys.executable, cli, "build", "--source-dir", str(ROOT / "repolygonmesh"),
                           "--output-dir", str(tmp_path)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    with zipfile.ZipFile(tmp_path / "repolygonmesh-1.0.0.zip") as a, zipfile.ZipFile(built_zip) as b:
        assert sorted(a.namelist()) == sorted(b.namelist())


def test_install_zip_as_extension(tmp_path, built_zip):
    """Install into a throw-away user directory in a separate process and run the operator."""
    script = tmp_path / "install_check.py"
    script.write_text(textwrap.dedent(f"""
        import sys, random
        import bpy, bmesh
        ret = bpy.ops.extensions.package_install_files(
            filepath={str(built_zip)!r}, repo="user_default", enable_on_install=True)
        assert ret == {{"FINISHED"}}, ret
        assert "bl_ext.user_default.repolygonmesh" in bpy.context.preferences.addons, \\
            list(bpy.context.preferences.addons.keys())
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1.0)
        rng = random.Random(0)
        for f in list(bm.faces):
            bmesh.ops.triangulate(bm, faces=[f], quad_method=rng.choice(("FIXED", "ALTERNATE")))
        me = bpy.data.meshes.new("m")
        bm.to_mesh(me)
        ob = bpy.data.objects.new("m", me)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        assert bpy.ops.mesh.repolygonmesh_symmetrize(mode="SYNC") == {{"FINISHED"}}
        mirror = {{}}
        cos = {{tuple(round(c, 5) for c in v.co): v.index for v in me.vertices}}
        for v in me.vertices:
            mirror[v.index] = cos[(round(-v.co.x, 5) + 0.0, round(v.co.y, 5), round(v.co.z, 5))]
        edges = {{tuple(sorted(e.vertices)) for e in me.edges}}
        for a, b in edges:
            assert tuple(sorted((mirror[a], mirror[b]))) in edges
        bpy.ops.preferences.addon_disable(module="bl_ext.user_default.repolygonmesh")
        assert not hasattr(bpy.types, "VIEW3D_PT_repolygonmesh")
        print("INSTALL_OK")
    """))
    env = dict(os.environ)
    env["BLENDER_USER_RESOURCES"] = str(tmp_path / "user")
    proc = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, env=env,
                          cwd=str(tmp_path), timeout=300)
    assert "INSTALL_OK" in proc.stdout, proc.stdout + proc.stderr
