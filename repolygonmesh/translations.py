# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Japanese translation of the user interface and report messages.

Blender picks the translation automatically from
*Preferences > Interface > Translation* (language ``ja_JP``).
"""

import bpy

# (English message id, Japanese translation)
_JA = (
    # Panel / operators
    ("Symmetric Split", "対称分割"),
    ("Symmetrize Split Pattern", "分割パターンを対称化"),
    ("Analyze Symmetry", "対称性を解析"),
    ("Make the triangle split pattern of the target side the mirror image of the source side",
     "ターゲット側の三角形分割パターンを、ソース側の鏡像と一致させます"),
    ("Report and select faces whose split pattern differs from the mirror side, without changing the mesh",
     "メッシュを変更せずに、ミラー側と分割パターンが異なる面を報告・選択します"),
    # Properties
    ("Mirror Axis", "ミラー軸"),
    ("Axis (in object local space) perpendicular to the mirror plane",
     "ミラー平面に垂直な軸（オブジェクトのローカル座標）"),
    ("Mirror across the local YZ plane (X = 0)", "ローカル YZ 平面（X = 0）で反転"),
    ("Mirror across the local XZ plane (Y = 0)", "ローカル XZ 平面（Y = 0）で反転"),
    ("Mirror across the local XY plane (Z = 0)", "ローカル XY 平面（Z = 0）で反転"),
    ("Direction", "方向"),
    ("Which side is the source (kept as is) and which side is changed",
     "どちらの側をソース（そのまま維持）にし、どちらの側を変更するか"),
    ("Copy the split pattern of the + side to the − side", "+ 側の分割パターンを − 側にコピー"),
    ("Copy the split pattern of the − side to the + side", "− 側の分割パターンを + 側にコピー"),
    ("Mode", "モード"),
    ("What to do with faces that are not triangulated yet", "まだ三角形化されていない面の扱い"),
    ("Triangulate Symmetrically", "対称に三角形化"),
    ("Triangulate the quads/n-gons of the source side with the chosen method, "
     "then mirror every split to the target side",
     "ソース側の四角形・多角形を指定した方法で三角形化し、その分割をすべてターゲット側へミラーします"),
    ("Sync Existing Splits", "既存の分割のみ同期"),
    ("Only make the existing splits of the target side match the source side, "
     "without triangulating source faces",
     "ソース側の面は三角形化せず、ターゲット側の既存の分割だけをソース側に合わせます"),
    ("Quad Method", "四角形の分割方法"),
    ("Method for splitting the quads of the source side into triangles",
     "ソース側の四角形を三角形に分割する方法"),
    ("N-gon Method", "多角形の分割方法"),
    ("Method for splitting the n-gons of the source side into triangles",
     "ソース側の多角形（N-gon）を三角形に分割する方法"),
    ("Beauty", "ビューティー"),
    ("Fixed", "固定"),
    ("Fixed Alternate", "固定（代替）"),
    ("Shortest Diagonal", "最短対角線"),
    ("Longest Diagonal", "最長対角線"),
    ("Clip", "クリップ"),
    ("Split the quads in nice triangles, slower method", "四角形をきれいな三角形に分割します（低速）"),
    ("Split the quads on the first and third vertices", "四角形を 1 番目と 3 番目の頂点で分割します"),
    ("Split the quads on the 2nd and 4th vertices", "四角形を 2 番目と 4 番目の頂点で分割します"),
    ("Split the quads along their shortest diagonal", "四角形を最短の対角線で分割します"),
    ("Split the quads along their longest diagonal", "四角形を最長の対角線で分割します"),
    ("Arrange the new triangles evenly (slow)", "新しい三角形を均等に配置します（低速）"),
    ("Split the polygons with an ear clipping algorithm", "耳刈り取り法で多角形を分割します"),
    ("Center Faces", "中央の面"),
    ("What to do with quads/n-gons that cross the mirror plane and cannot be split symmetrically",
     "ミラー平面をまたいでいて対称に分割できない四角形・多角形の扱い"),
    ("Keep", "そのまま"),
    ("Triangulate", "三角形化"),
    ("Leave faces crossing the mirror plane untouched", "ミラー平面をまたぐ面は変更しません"),
    ("Triangulate faces crossing the mirror plane anyway (the result cannot be symmetric)",
     "ミラー平面をまたぐ面も三角形化します（結果は対称になりません）"),
    ("Tolerance", "許容誤差"),
    ("Maximum distance between a mirrored vertex and its counterpart, "
     "and distance from the mirror plane counted as “on the plane”",
     "反転した頂点と対応頂点との最大距離、および「平面上」と見なすミラー平面からの距離"),
    ("Selected Only", "選択のみ"),
    ("Only process selected faces (and their mirror counterparts)",
     "選択した面（とそのミラー側の対応面）だけを処理します"),
    ("Select Problems", "問題箇所を選択"),
    ("Select the elements that could not be matched with the other side",
     "反対側と対応付けできなかった要素を選択します"),
    # Weights
    ("Weights", "ウェイト"),
    ("Symmetrize Weights", "ウェイトを対称化"),
    ("Mirror the vertex group weights of the source side to the target side "
     "(left/right group names are swapped)",
     "ソース側の頂点グループのウェイトをターゲット側へミラーします（左右のグループ名は入れ替えます）"),
    ("Also Symmetrize Weights", "ウェイトも対称化"),
    ("After fixing the split pattern, also mirror the vertex group weights "
     "from the source side to the target side",
     "分割パターンの修正後、頂点グループのウェイトもソース側からターゲット側へミラーします"),
    ("Vertex Groups", "頂点グループ"),
    ("Which vertex groups to symmetrize", "対称化する頂点グループ"),
    ("All Groups", "すべてのグループ"),
    ("Symmetrize every vertex group", "すべての頂点グループを対称化します"),
    ("Active Group Only", "アクティブグループのみ"),
    ("Symmetrize only the active vertex group and its left/right partner",
     "アクティブな頂点グループとその左右の対になるグループだけを対称化します"),
    ("Create Missing Mirrored Groups", "不足するミラーグループを作成"),
    ("Create the left/right partner of a vertex group when it does not exist "
     "but the source side has weights in the group",
     "左右の対になる頂点グループが存在せず、ソース側にそのグループのウェイトがある場合に、対のグループを作成します"),
    ("Near Distance", "近傍距離"),
    ("For a vertex without mirror counterpart, search this far around its mirrored "
     "position for a near vertex; if that vertex already has the mirrored weights, the "
     "vertex is not reported as a problem (values below the tolerance use the tolerance)",
     "ミラー側の対応頂点がない頂点について、反転した位置からこの距離以内にある近傍頂点を探します。"
     "近傍頂点がすでにミラーしたウェイトを持っていれば、問題として報告しません（許容誤差より小さい値は許容誤差として扱います）"),
    ("Weight Tolerance", "ウェイト許容差"),
    ("Maximum weight difference for a near vertex to count as already symmetric",
     "近傍頂点をすでに対称とみなすウェイトの最大差"),
    ("No vertex groups to symmetrize", "対称化する頂点グループがありません"),
    ("Mirrored the weights of {count} vertex(es), averaged {center} center vertex(es)",
     "{count} 個の頂点のウェイトをミラーし、中央の {center} 個の頂点を平均化しました"),
    ("Weights are already symmetric", "ウェイトはすでに対称です"),
    ("Created {count} missing mirrored vertex group(s): {names}",
     "不足していたミラー側の頂点グループを {count} 個作成しました: {names}"),
    ("{count} vertex group(s) have no mirrored group and were skipped: {names}",
     "{count} 個の頂点グループに対になるグループがないためスキップしました: {names}"),
    ("{count} locked vertex group(s) were skipped: {names}",
     "ロックされた {count} 個の頂点グループをスキップしました: {names}"),
    # Reports
    ("No mesh object to process", "処理するメッシュオブジェクトがありません"),
    ("{count} region(s) differ from the mirror side and can be fixed",
     "{count} 個の領域がミラー側と異なります（修正可能）"),
    ("Split pattern is already symmetric", "分割パターンはすでに対称です"),
    ("Fixed {regions} region(s), triangulated {faces} source face(s)",
     "{regions} 個の領域を修正し、ソース側の {faces} 面を三角形化しました"),
    ("Already symmetric, nothing to change", "すでに対称です。変更はありません"),
    ("{count} face(s) crossing the mirror plane were cut along the plane",
     "ミラー平面をまたぐ {count} 面を平面に沿って分割しました"),
    ("{count} face(s) crossing the mirror plane were left untriangulated",
     "ミラー平面をまたぐ {count} 面は三角形化せずに残しました"),
    ("{count} face(s) crossing the mirror plane were triangulated (result may be asymmetric)",
     "ミラー平面をまたぐ {count} 面を三角形化しました（非対称になる場合があります）"),
    ("{count} vertex(es) have no mirror counterpart", "{count} 個の頂点にミラー側の対応頂点がありません"),
    ("{count} face(s) could not be matched with the mirror side and were left unchanged",
     "{count} 面はミラー側と対応付けできなかったため変更していません"),
    ("{count} face(s) crossing the mirror plane are asymmetric and cannot be fixed",
     "ミラー平面をまたぐ {count} 面が非対称ですが、修正できません"),
    ("{count} object(s)", "{count} 個のオブジェクト"),
    ("Problem elements have been selected", "問題のある要素を選択しました"),
)

# Operator labels are looked up in the "Operator" context, everything else in
# the default context.  Registering both keeps menus, buttons and tooltips
# translated regardless of where a string is shown.
_CONTEXTS = ("*", "Operator")


def _build():
    ja = {}
    for msgid, msgstr in _JA:
        for ctx in _CONTEXTS:
            ja[(ctx, msgid)] = msgstr
    return {"ja_JP": ja}


translations_dict = _build()

MESSAGE_IDS = tuple(m for m, _ in _JA)


def register(package):
    bpy.app.translations.register(package, translations_dict)


def unregister(package):
    bpy.app.translations.unregister(package)
