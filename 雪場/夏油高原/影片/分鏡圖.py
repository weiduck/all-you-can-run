"""夏油高原介紹影片：用模型拍分鏡關鍵格（靜態圖，本機 EEVEE）。
用法：blender -b <模型.blend> --python-exit-code 1 -P 雪場/夏油高原/影片/分鏡圖.py -- <build/> <輸出資料夾> [寬]
不會存回 .blend。鏡位表 SHOTS 也是之後做動畫的起點。
"""
import bpy, os, sys, json, re, math
import numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
BUILD, OUT = argv[0], argv[1]
W = int(argv[2]) if len(argv) > 2 else 1280
os.makedirs(OUT, exist_ok=True)
F = json.load(open(os.path.join(BUILD, "圖徵.json"), encoding="utf-8"))
LIFT = {L["name"]: L for L in F["lifts"]}
COURSE = {c["name"]: c for c in F["courses"]}
scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = W, W * 9 // 16, 100
scene.render.image_settings.file_format = 'PNG'; scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = True
if hasattr(scene.eevee, "taa_render_samples"):
    scene.eevee.taa_render_samples = 32
ctrl = bpy.data.objects["標籤朝向"]; terrain = bpy.data.objects["地形"]
col = {c.name: c for c in bpy.data.collections}
LIFT_ZH = {L["zh"] for L in F["lifts"]}


def along(pts, t, up=0.0):
    """折線上依長度比例 t 取點。"""
    p = np.array(pts, dtype=float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    s = t * d[-1]; i = min(int(np.searchsorted(d, s, side="right")) - 1, len(p) - 2)
    q = p[i] + (p[i + 1] - p[i]) * ((s - d[i]) / max(d[i + 1] - d[i], 1e-6))
    return Vector((q[0], q[1], q[2] + up))


g1 = LIFT["第1ゴンドラ"]["cable"]; a6 = COURSE["A6"]["pts"]
side = Vector((along(g1, 0.6) - along(g1, 0.3)).xy).normalized(); side = Vector((side.y, -side.x, 0)) * 16.0
# 代號: (名稱, 相機位置, 看向, 鏡頭 mm, 隱藏的集合, 標籤留哪幾類, 地形材質)
SHOTS = {
    "S1": ("開場飛入", (5600, -700, 3100), (0, -60, 780), 55, ["標籤", "纜車_示意線", "滑道"], "", "地形_冬季"),
    "S2": ("全景與數字", (3500, -230, 2250), (-60, -90, 770), 40, ["纜車_示意線"], "course,info", "地形_冬季"),
    "S3": ("五條纜車", (3300, 760, 2150), (-60, -40, 770), 40, ["滑道"], "lift", "地形_冬季"),
    "S4": ("搭第1箱型纜車上山", along(g1, 0.30, 26) + side, along(g1, 0.60, 0), 26, ["標籤", "纜車_示意線", "滑道"], "", "地形_冬季"),
    "S5": ("B 區陡坡往下看", (-700, 130, 1150), (350, -30, 700), 28, ["標籤", "纜車_示意線"], "", "地形_冬季"),
    "S6": ("C 區", (1750, 1850, 1500), (180, 150, 770), 30, ["纜車_示意線"], "course", "地形_冬季"),
    "S7": ("最長一滑 A6 接 C4", along(a6, 0.28, 20), along(a6, 0.52, 3), 22, ["標籤", "纜車_示意線"], "", "地形_冬季"),
    "S8": ("基地", (1230, -560, 800), (760, -120, 655), 30, ["標籤", "纜車_示意線", "滑道"], "", "地形_冬季"),
    "S9": ("怎麼做的與結尾", (3500, -230, 2250), (-60, -90, 770), 40, ["樹", "標籤"], "", "地形_夏季空照"),
}
cd = bpy.data.cameras.new("分鏡相機"); cd.clip_start = 2.0; cd.clip_end = 40000.0
cam = bpy.data.objects.new("分鏡相機", cd); scene.collection.objects.link(cam); scene.camera = cam
rec = {}
for key, (name, loc, look, lens, hide, keep, mat) in SHOTS.items():
    loc, look = Vector(loc), Vector(look)
    cam.location = loc; cd.lens = lens
    cam.rotation_euler = (look - loc).to_track_quat('-Z', 'Y').to_euler()
    ctrl.rotation_euler = cam.rotation_euler
    for c in col.values():
        c.hide_render = c.name in hide
    for ob in col["標籤"].objects:
        tag = ob.name.split("_", 1)[1] if "_" in ob.name else ""
        kind = "course" if re.fullmatch(r"[ABC]\d", tag) else ("lift" if tag in LIFT_ZH else "info")
        ob.hide_render = bool(tag) and kind not in keep.split(",")
    terrain.data.materials[0] = bpy.data.materials[mat]
    scene.render.filepath = os.path.join(OUT, key + ".png")
    bpy.ops.render.render(write_still=True)
    rec[key] = dict(name=name, loc=[round(v, 1) for v in loc], look=[round(v, 1) for v in look], lens=lens)
    print("已出", key, name)
json.dump(rec, open(os.path.join(OUT, "鏡位.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
