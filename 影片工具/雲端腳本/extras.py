# -*- coding: utf-8 -*-
"""介紹影片：算圖時才加上去的東西（不改原本的 .blend）。
目前有：
1. setup_cabins：會沿鋼索移動的車廂和吊椅（原本模型裡的是停著的整塊網格，這裡把它藏起來、換成一台一台的）。
   尺寸、間距、速度全部是假設值，不是量來的。種類：gondola、six、quad、triple、pair、single，
   和往復式的 ropeway（2026-12-16 為蔵王温泉加的：兩台大車廂對開）。
2. setup_fx：S2 滑道依初級、中級、上級淡入；S3 滑道顏色淡出、纜車的示意線一條（或一組）接一條從山腳畫到山頂。
   時間表在 camera.json 的 fx（來源是 雪場/<名稱>/影片/鏡頭.py 的 FX）。
"""
import bpy, bmesh, os, json, math
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
# 種類: 兩索間距, 車廂間距, 車廂(長,寬,高), 吊桿長（跟 流程/04_建模.py 一致）, 速度 m/s（速度是假設值）
SPEC = {"gondola": dict(gauge=6.0, spacing=60.0, box=(2.4, 2.0, 2.2), hang=3.4, speed=5.0),
        "quad": dict(gauge=5.0, spacing=18.0, box=(0.8, 2.4, 1.1), hang=2.6, speed=2.3),
        "pair": dict(gauge=4.0, spacing=14.0, box=(0.8, 1.3, 1.1), hang=2.6, speed=2.0),
        "triple": dict(gauge=4.5, spacing=16.0, box=(0.8, 1.9, 1.1), hang=2.6, speed=2.3),
        "six": dict(gauge=6.0, spacing=24.0, box=(0.8, 3.4, 1.1), hang=2.6, speed=5.0),
        "single": dict(gauge=3.5, spacing=12.0, box=(0.8, 0.7, 1.1), hang=2.6, speed=1.8),
        # 往復式纜車（ropeway）：整條線只有兩台大車廂，各走一條索，一台上山時另一台下山（spacing 用不到）
        "ropeway": dict(gauge=8.0, spacing=None, box=(5.0, 2.8, 2.6), hang=4.2, speed=7.0)}
SHUTTLE_START = 0.30    # 往復式：片子開始時，上山那台在全線的幾成處（跟 04_建模.py 停著的位置差不多）
NEAR_SHOTS = ("S4", "S5", "S7", "S8")
UP_SIDE = 0.5           # 上山走哪一條索：中心線往「上山方向的左手邊」半個索距


def _box(bm, center, size, mat):
    r = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)) @ Matrix.Diagonal((*size, 1.0)), verts=r["verts"])
    for fa in {fa for v in r["verts"] for fa in v.link_faces}:
        fa.material_index = mat


def _mat(name, color, rough):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Base Color"].default_value = (*color, 1.0); b.inputs["Roughness"].default_value = rough
    return m


def _template(kind):
    """一台車廂／吊椅的網格。原點在鋼索上，X 是前進方向，往下掛。"""
    sp = SPEC[kind]; L, W, Hh = sp["box"]; hang = sp["hang"]; bm = bmesh.new()
    if kind in ("gondola", "ropeway"):
        zc = -hang
        _box(bm, (0, 0, zc), (L, W, Hh), 0)                                   # 車身
        _box(bm, (0, 0, zc + Hh * 0.14), (L + 0.06, W + 0.06, Hh * 0.40), 2)   # 一圈深色車窗
        _box(bm, (0, 0, zc + Hh / 2 + 0.07), (L + 0.2, W + 0.2, 0.14), 1)      # 車頂
        _box(bm, (0, 0, zc - Hh / 2 - 0.05), (L - 0.3, W - 0.3, 0.10), 1)      # 車底
        top = zc + Hh / 2 + 0.14
        _box(bm, (0, 0, top / 2), (0.16, 0.16, -top), 1)                        # 吊桿
        _box(bm, (0, 0, 0.0), (0.9, 0.28, 0.28), 1)                            # 抱索器
        mats = [bpy.data.materials["車廂"], bpy.data.materials["纜車鋼構"], _mat("車廂窗", (0.04, 0.07, 0.11), 0.25)]
    else:
        zc = -hang
        _box(bm, (0.05, 0, zc), (0.55, W, 0.10), 0)                            # 座面
        _box(bm, (-0.25, 0, zc + 0.40), (0.10, W, 0.75), 0)                    # 椅背
        _box(bm, (0.45, 0, zc - 0.45), (0.06, W, 0.06), 1)                     # 腳踏桿
        for y in (-W / 2 + 0.05, W / 2 - 0.05):
            _box(bm, (0.25, y, zc - 0.20), (0.05, 0.05, 0.50), 1)
        _box(bm, (-0.25, 0, zc / 2 + 0.38), (0.10, 0.10, -zc - 0.75), 1)       # 吊桿
        _box(bm, (0, 0, 0.0), (0.6, 0.22, 0.22), 1)                            # 抱索器
        mats = [bpy.data.materials["吊椅"], bpy.data.materials["纜車鋼構"]]
    me = bpy.data.meshes.new("片_" + kind); bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    return me


def setup_cabins(scene, shot_key, hero=None, near=None, t0=0.0):
    """把停著的車廂換成會動的。回傳 place(frame)：把每一台擺到那一格該在的位置。
    hero＝這一段跟拍的車廂（shots.py 給的；九段片是 camera.json 的 s4_cabin，只有 S4 有）：那條線整條跟著鏡頭的速度走（縮時感），
    第 0 台就是被跟拍的那台。near＝近景（鋼索改細），沒給就照 NEAR_SHOTS。t0＝車廂從第幾秒的位置開始動。"""
    lifts = json.load(open(os.path.join(HERE, "lifts.json"), encoding="utf-8"))
    coll = bpy.data.collections["纜車"]
    for ob in list(coll.objects):
        if ob.name.startswith(("車廂_", "吊椅_")):
            ob.hide_render = True; ob.hide_viewport = True
    if (shot_key in NEAR_SHOTS) if near is None else near:                               # 近景：鋼索改細（原本為了遠景看得到，畫成直徑 0.5 m）
        for ob in coll.objects:
            if ob.name.startswith("鋼索_") and ob.type == 'CURVE':
                ob.data.bevel_depth = 0.07
    fps = scene.render.fps; meshes = {}; rigs = []
    for L in lifts:
        sp = SPEC[L["kind"]]; cab = np.array(L["cable"], float)
        seg = np.linalg.norm(np.diff(cab, axis=0), axis=1); cum = np.r_[0, np.cumsum(seg)]; total = float(cum[-1])
        d2 = cab[-1, :2] - cab[0, :2]; d2 /= np.linalg.norm(d2); side = np.array([-d2[1], d2[0]]); yaw = math.atan2(d2[1], d2[0])
        shuttle = L["kind"] == "ropeway"
        n = 2 if shuttle else max(2, int(round(2 * total / sp["spacing"])))
        me = meshes.setdefault(L["kind"], _template(L["kind"]))
        obs = []
        for i in range(n):
            ob = bpy.data.objects.new("片_%s_%03d" % (L["name"], i), me); coll.objects.link(ob); obs.append(ob)
        rigs.append(dict(name=L["name"], sp=sp, cab=cab, cum=cum, total=total, side=side, yaw=yaw, obs=obs, n=n, stop=bool(L.get("stop")), shuttle=shuttle))

    def place(frame):
        t = (frame - 1) / fps + t0
        for R in rigs:
            sp = R["sp"]; total = R["total"]; n = R["n"]
            off = 0.0 if R["stop"] else sp["speed"] * t          # lifts.json 標了 stop 的（本季休止）吊椅掛著不動
            hu = None
            if hero and R["name"] == hero["lift"]:
                hu = hero["u"][min(len(hero["u"]) - 1, max(0, frame - 1))]; off = hu * total
            if R["shuttle"]:                                     # 往復式：第 0 台往上、第 1 台往下，位置剛好互補；到站就停
                sa = hu * total if hu is not None else min(total, max(0.0, SHUTTLE_START * total + off))
                s = np.array([sa, total - sa]); up = np.array([True, False])
            else:
                d = (np.arange(n) * (2 * total / n) + off) % (2 * total)
                up = d < total; s = np.where(up, d, 2 * total - d)
            x = np.interp(s, R["cum"], R["cab"][:, 0]); y = np.interp(s, R["cum"], R["cab"][:, 1]); z = np.interp(s, R["cum"], R["cab"][:, 2])
            f = np.where(up, UP_SIDE, -UP_SIDE) * sp["gauge"]
            x = x + R["side"][0] * f; y = y + R["side"][1] * f
            for i, ob in enumerate(R["obs"]):
                ob.location = (float(x[i]), float(y[i]), float(z[i]))
                ob.rotation_euler = (0.0, 0.0, R["yaw"] + (0.0 if up[i] else math.pi))
    return place, sum(R["n"] for R in rigs)


def _sm(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def setup_fx(scene, shot_key, fx):
    """回傳 tick(frame) 或 None。S2、S3 才有動畫；其他段滑道照原樣（不透明）。"""
    if shot_key not in ("S2", "S3") or not fx:
        return None
    fps = scene.render.fps
    # 滑道材質：透明度改讀「物件顏色」的 A，才能一條一條分開淡入
    for mn in ("滑道_初級", "滑道_中級", "滑道_上級"):
        m = bpy.data.materials[mn]; nt = m.node_tree
        if nt.nodes.get("片_淡入"):
            continue
        out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
        bsdf = nt.nodes["Principled BSDF"]
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mix = nt.nodes.new("ShaderNodeMixShader"); mix.name = "片_淡入"
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        nt.links.new(oi.outputs["Alpha"], mix.inputs["Fac"])
        nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(bsdf.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
        for k, v in (("surface_render_method", "DITHERED"), ("use_transparent_shadow", True)):
            try:
                setattr(m, k, v)
            except Exception as ex:
                print("略過", mn, k, ex)
    courses = [ob for ob in bpy.data.collections["滑道"].objects if ob.type == "MESH"]

    def set_alpha(ob, a):
        ob.color = (1.0, 1.0, 1.0, a); ob.hide_render = a <= 0.002

    if shot_key == "S2":
        c = fx["s2"]; start = {}
        for mn, t0 in c["t0"].items():
            grp = sorted((ob for ob in courses if ob.data.materials and ob.data.materials[0].name == mn), key=lambda ob: ob.name)
            for i, ob in enumerate(grp):
                start[ob.name] = t0 + i * c["stagger"]

        def tick(frame):
            t = (frame - 1) / fps
            for ob in courses:
                set_alpha(ob, _sm((t - start.get(ob.name, 0.0)) / c["fade"]))
        return tick

    c = fx["s3"]; a0, a1 = c["course_out"]
    lines = []
    for i, grp in enumerate(c["order"]):                     # order 的每一項：一條纜車的名字，或一組名字（同一組一起畫，組內每條晚 stagger 秒）
        for j, nm in enumerate([grp] if isinstance(grp, str) else grp):
            ob = bpy.data.objects["示意線_" + nm]; sp = ob.data.splines[0]
            pts = sp.bezier_points if len(sp.bezier_points) else sp.points
            lines.append((ob, c["t0"] + i * c["gap"] + j * c.get("stagger", 0.0), pts[0].co[2] <= pts[-1].co[2]))      # 第三項：曲線是不是從山腳畫起

    def tick(frame):
        t = (frame - 1) / fps
        for ob in courses:
            set_alpha(ob, 1.0 - _sm((t - a0) / (a1 - a0)))
        for ob, t0, upward in lines:
            k = _sm((t - t0) / c["draw"]); ob.hide_render = k <= 0.002
            if upward:
                ob.data.bevel_factor_start = 0.0; ob.data.bevel_factor_end = max(k, 0.002)
            else:
                ob.data.bevel_factor_end = 1.0; ob.data.bevel_factor_start = min(1.0 - k, 0.998)
    return tick
