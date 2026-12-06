# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Left/right name flipping for vertex groups.

``bpy.utils.flip_name`` (Blender's own rule, also used by "Mirror Vertex Group")
already covers the Blender conventions (``.L``/``_R``/``-L``, ``L.``/``R_``
prefixes, ``Left``/``Right``) and the Unreal Engine 4/5 FBX skeleton suffixes
(``upperarm_l``, ``index_01_r``, ``ik_hand_l`` ...).  Two common cases are not
handled by it and are added here:

* a side token *inside* the name, delimited on both sides
  (``foot_l_ik``, MetaHuman face ``FACIAL_L_Eye``, Character Creator
  ``CC_Base_L_Thigh``);
* a namespace prefix before the side (Mixamo ``mixamorig:LeftHand``).

The fallback is deliberately conservative: it only flips when exactly one
delimited side token is found.  Pairing additionally requires the flipped name
to exist as a vertex group, so unrelated names are never paired by accident.
"""

import re

import bpy

_SWAP = {
    "L": "R", "R": "L", "l": "r", "r": "l",
    "Left": "Right", "Right": "Left", "left": "right", "right": "left",
    "LEFT": "RIGHT", "RIGHT": "LEFT",
}

# A side token with a separator before *and* after it.
_INFIX = re.compile(r"(?<=[._\-\s])(LEFT|RIGHT|Left|Right|left|right|L|R|l|r)(?=[._\-\s])")


def flip_side_name(name: str) -> str:
    """Return the name of the opposite side, or ``name`` itself if it has no side."""
    flipped = bpy.utils.flip_name(name)
    if flipped != name:
        return flipped
    if ":" in name:
        namespace, _sep, rest = name.rpartition(":")
        if rest:
            flipped_rest = flip_side_name(rest)
            if flipped_rest != rest:
                return namespace + ":" + flipped_rest
    matches = list(_INFIX.finditer(name))
    if len(matches) == 1:
        m = matches[0]
        return name[:m.start()] + _SWAP[m.group(0)] + name[m.end():]
    return name
