"""用整理好的中間檔在 Blender 建出一整座雪場。
用法：blender -b -P 流程/04_建模.py -- <雪場名稱> [輸出.blend]
不寫輸出檔名＝存成 雪場/<雪場名稱>/ 底下設定檔寫的模型檔，建模紀錄寫進 build/；
有寫輸出檔名（試做用）＝建模紀錄寫在那個檔旁邊，不動原本的。
車站、建築、標籤、相機的尺寸和位置都讀 雪場/<雪場名稱>/設定.json 的「建模」。
座標：X 往東、Y 往北、Z＝真實標高（公尺），1 Blender 單位＝1 公尺，沒有垂直誇大。
"""
import bpy, bmesh, json, math, os, sys
import numpy as np
from mathutils import Vector, Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resort

argv = sys.argv[sys.argv.index("--") + 1:]
R = resort.load(argv[0] if argv else None)
CFG = R.cfg
B = CFG.get("建模", {})
BUILD = R.build
OUT = os.path.abspath(argv[1]) if len(argv) > 1 else R.blend
LOG = os.path.join(BUILD, "建模紀錄.json") if len(argv) < 2 else os.path.splitext(OUT)[0] + "_建模紀錄.json"
meta = json.load(open(os.path.join(BUILD, "meta.json"), encoding="utf-8"))
F = json.load(open(os.path.join(BUILD, "圖徵.json"), encoding="utf-8"))
H = np.load(os.path.join(BUILD, "height.npy"))
TREES = np.load(os.path.join(BUILD, "trees.npy"))
XMIN, YMIN, YMAX, STEP, PXM = meta["XMIN"], meta["YMIN"], meta["YMAX"], meta["STEP"], meta["PXM"]
NY, NX = H.shape
TEXW, TEXH = meta["tex_w"] * PXM, meta["tex_h"] * PXM
ZBASE = math.floor(float(H.min()) / 10) * 10 - 60          # 底座底面標高

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def zat(x, y):
    fx = np.clip((np.asarray(x, float) - XMIN) / STEP, 0, NX - 1.001)
    fy = np.clip((np.asarray(y, float) - YMIN) / STEP, 0, NY - 1.001)
    x0 = np.floor(fx).astype(int); y0 = np.floor(fy).astype(int); tx = fx - x0; ty = fy - y0
    return (H[y0, x0] * (1 - tx) + H[y0, x0 + 1] * tx) * (1 - ty) + (H[y0 + 1, x0] * (1 - tx) + H[y0 + 1, x0 + 1] * tx) * ty


# ---------------- 集合 ----------------
COL = {}
for n in ("地形", "樹", "滑道", "纜車", "纜車_示意線", "建築", "標籤", "燈光相機"):
    c = bpy.data.collections.new(n); scene.collection.children.link(c); COL[n] = c


# ---------------- 材質 ----------------
def principled(name, color=(0.8, 0.8, 0.8), rough=0.6, emit=None, emit_strength=0.0, metallic=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    m.diffuse_color = (*color, 1)
    return m


def emission(name, color):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = (*color, 1); e.inputs["Strength"].default_value = 1.0
    o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o.inputs["Surface"])
    m.diffuse_color = (*color, 1)
    return m


def textured(name, path, rough=0.55):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path); t.extension = 'EXTEND'
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    try:
        b.inputs["Specular IOR Level"].default_value = 0.25
    except KeyError:
        pass
    m.use_fake_user = True
    return m


M_WINTER = textured("地形_冬季", os.path.join(BUILD, "冬季貼圖.png"), 0.5)
M_PHOTO = textured("地形_夏季空照", os.path.join(BUILD, "空照圖.png"), 0.85)
M_SIDE = principled("底座側面", (0.16, 0.17, 0.19), 0.8)
M_TREE = bpy.data.materials.new("樹"); M_TREE.use_nodes = True
_b = M_TREE.node_tree.nodes.get("Principled BSDF")
_a = M_TREE.node_tree.nodes.new("ShaderNodeAttribute"); _a.attribute_name = "Col"
M_TREE.node_tree.links.new(_a.outputs["Color"], _b.inputs["Base Color"]); _b.inputs["Roughness"].default_value = 0.85
DIFF = {"easy": (0.05, 0.62, 0.20), "intermediate": (0.07, 0.36, 0.90), "advanced": (0.03, 0.03, 0.035)}
DIFF_ZH = {"easy": "初級", "intermediate": "中級", "advanced": "上級"}
M_DIFF = {k: principled("滑道_" + DIFF_ZH[k], v, 0.6, emit=v, emit_strength=0.35) for k, v in DIFF.items()}
M_LBL = {k: emission("標籤底_" + DIFF_ZH[k], v) for k, v in DIFF.items()}
LIFT_RED = (0.86, 0.10, 0.08)
M_LIFTLINE = principled("纜車示意線", LIFT_RED, 0.5, emit=LIFT_RED, emit_strength=0.5)
M_LBL_LIFT = emission("標籤底_纜車", LIFT_RED)
M_LBL_INFO = emission("標籤底_資訊", (0.12, 0.14, 0.20))
M_TEXT = emission("標籤字", (1, 1, 1))
M_POLE = principled("標籤桿", (0.1, 0.1, 0.12), 0.6)
M_STEEL = principled("纜車鋼構", (0.32, 0.35, 0.40), 0.45, metallic=0.6)
M_CABLE = principled("鋼索", (0.08, 0.08, 0.09), 0.5, metallic=0.4)
M_CABIN = principled("車廂", (0.95, 0.75, 0.10), 0.4)
M_CHAIR = principled("吊椅", (0.15, 0.25, 0.55), 0.5)
M_WALL = principled("建築牆", (0.80, 0.80, 0.78), 0.7)
M_ROOF_W = principled("屋頂_白", (0.93, 0.94, 0.96), 0.5)
M_ROOF_R = principled("屋頂_紅", (0.70, 0.16, 0.12), 0.6)


def add_mesh(name, verts, faces, mats, coll, smooth=False, face_mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m)
    if face_mat is not None:
        me.polygons.foreach_set("material_index", list(face_mat))
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    ob = bpy.data.objects.new(name, me); COL[coll].objects.link(ob)
    return ob


# ---------------- 1. 地形 ----------------
gx = XMIN + np.arange(NX) * STEP
gy = YMIN + np.arange(NY) * STEP
GX, GY = np.meshgrid(gx, gy)
co = np.column_stack([GX.ravel(), GY.ravel(), H.ravel()])
ii, jj = np.meshgrid(np.arange(NX - 1), np.arange(NY - 1))
v0 = (jj * NX + ii).ravel()
quads = np.column_stack([v0, v0 + 1, v0 + 1 + NX, v0 + NX])
terrain = add_mesh("地形", co.tolist(), quads.tolist(), [M_WINTER], "地形", smooth=True)
me = terrain.data
uv = me.uv_layers.new(name="UVMap")
li = np.zeros(len(me.loops), dtype=np.int32); me.loops.foreach_get("vertex_index", li)
uvv = np.column_stack([(co[:, 0] - XMIN) / TEXW, 1.0 - (YMAX - co[:, 1]) / TEXH])[li]
uv.data.foreach_set("uv", uvv.ravel())
print("地形 頂點", len(me.vertices), "面", len(me.polygons))

# 底座（側牆＋底面）
ring = [(i, 0) for i in range(NX)] + [(NX - 1, j) for j in range(1, NY)] + [(i, NY - 1) for i in range(NX - 2, -1, -1)] + [(0, j) for j in range(NY - 2, 0, -1)]
top = [(gx[i], gy[j], float(H[j, i])) for i, j in ring]
bot = [(x, y, ZBASE) for x, y, _ in top]
n = len(ring)
sv = top + bot
sf = [(k, k + n, (k + 1) % n + n, (k + 1) % n) for k in range(n)]
c4 = [(gx[0], gy[0], ZBASE), (gx[0], gy[-1], ZBASE), (gx[-1], gy[-1], ZBASE), (gx[-1], gy[0], ZBASE)]
sv += c4; sf.append((2 * n, 2 * n + 1, 2 * n + 2, 2 * n + 3))
add_mesh("底座", sv, sf, [M_SIDE], "地形")

# ---------------- 2. 樹（一個網格，六角錐） ----------------
NT = len(TREES); SIDES = 6
rng = np.random.default_rng(3)
th0 = rng.uniform(0, 2 * math.pi, NT)
ang = th0[:, None] + np.arange(SIDES)[None, :] * (2 * math.pi / SIDES)
tx, ty, tz, thh, trr, tv = [TREES[:, k].astype(np.float64) for k in range(6)]
rx = tx[:, None] + trr[:, None] * np.cos(ang); ry = ty[:, None] + trr[:, None] * np.sin(ang)
rz = np.repeat((tz - 0.7 * trr)[:, None], SIDES, axis=1)
tv_ = np.empty((NT, SIDES + 1, 3)); tv_[:, :SIDES, 0] = rx; tv_[:, :SIDES, 1] = ry; tv_[:, :SIDES, 2] = rz
tv_[:, SIDES, 0] = tx; tv_[:, SIDES, 1] = ty; tv_[:, SIDES, 2] = tz + thh
base = (np.arange(NT) * (SIDES + 1))[:, None]
k = np.arange(SIDES)[None, :]
tf = np.stack([base + k, base + (k + 1) % SIDES, base + SIDES + 0 * k], axis=2).reshape(-1, 3)
trees = add_mesh("樹", tv_.reshape(-1, 3).tolist(), tf.tolist(), [M_TREE], "樹")
ca = trees.data.color_attributes.new(name="Col", type='FLOAT_COLOR', domain='POINT')
dark = np.array([0.035, 0.07, 0.08]); mid = np.array([0.11, 0.15, 0.17]); snowc = np.array([0.50, 0.57, 0.63])
cb = dark[None, :] * (1 - tv[:, None]) + mid[None, :] * tv[:, None]
colr = np.ones((NT, SIDES + 1, 4)); colr[:, :SIDES, :3] = cb[:, None, :]; colr[:, SIDES, :3] = snowc[None, :]
ca.data.foreach_set("color", colr.ravel())
print("樹", NT, "棵，頂點", len(trees.data.vertices))

# ---------------- 3. 滑道色帶 ----------------
RIB_W, RIB_UP = 9.0, 1.6
for ci, c in enumerate(F["courses"]):
    SUB = bool(c.get("sub"))                 # 支線、連絡道：色帶窄一半、低一點，不掛標籤
    rw, rup = (RIB_W * 0.5, RIB_UP - 0.4) if SUB else (RIB_W, RIB_UP)
    p = np.array(c["pts"])[:, :2]
    # 稍微平滑中心線，避免色帶在折點打結
    for _ in range(2):
        p[1:-1] = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
    t = np.gradient(p, axis=0); t /= np.maximum(np.linalg.norm(t, axis=1)[:, None], 1e-9)
    nrm = np.column_stack([-t[:, 1], t[:, 0]])
    rows = []
    for s in (-0.5, 0.0, 0.5):
        q = p + nrm * rw * s
        rows.append(np.column_stack([q, zat(q[:, 0], q[:, 1]) + rup]))
    n = len(p)
    v = np.vstack(rows)
    f = []
    for a in range(n - 1):
        f.append((a, a + 1, n + a + 1, n + a)); f.append((n + a, n + a + 1, 2 * n + a + 1, 2 * n + a))
    ob = add_mesh(("滑道支線_%s_%d" % (c["name"], ci)) if SUB else "滑道_" + c["name"], v.tolist(), f, [M_DIFF[c["diff"]]], "滑道", smooth=True)
    ob["官方長度_m"] = c["official_len"] or 0
    ob["模型長度_m"] = c["model_len"]
    ob["難度"] = DIFF_ZH[c["diff"]]

# ---------------- 4. 纜車 ----------------
SPEC = {  # 種類: 兩索間距, 車廂間距, 車廂(長,寬,高), 吊桿長, 材質  ——全部是假設值
    "gondola": dict(gauge=6.0, spacing=60.0, box=(2.4, 2.0, 2.2), hang=3.4, mat=M_CABIN),
    "quad": dict(gauge=5.0, spacing=18.0, box=(0.8, 2.4, 1.1), hang=2.6, mat=M_CHAIR),
    "pair": dict(gauge=4.0, spacing=14.0, box=(0.8, 1.3, 1.1), hang=2.6, mat=M_CHAIR),
    "triple": dict(gauge=4.5, spacing=16.0, box=(0.8, 1.9, 1.1), hang=2.6, mat=M_CHAIR),
    "six": dict(gauge=6.0, spacing=24.0, box=(0.8, 3.4, 1.1), hang=2.6, mat=M_CHAIR),
    "single": dict(gauge=3.5, spacing=12.0, box=(0.8, 0.7, 1.1), hang=2.6, mat=M_CHAIR),
    "ropeway": dict(gauge=8.0, spacing=None, box=(5.0, 2.8, 2.6), hang=4.2, mat=M_CABIN)}   # 往復式大車廂：整條線只有兩台，spacing 不用
ROOF = {"白": M_ROOF_W, "紅": M_ROOF_R}
def _st(d):
    return None if d is None else (d["長"], d["寬"], d["高"], ROOF[d.get("屋頂", "白")])
# 纜車: (山麓站, 山頂站)；None＝那一端已有 OSM 建築；(長, 寬, 高, 屋頂)。尺寸是假設值，寫在設定.json
STATION = {k: tuple(_st(d) for d in v) for k, v in B.get("纜車站", {}).items()}
STATION_DEFAULT = {"gondola": (30, 18, 9, M_ROOF_W), "quad": (14, 9, 6, M_ROOF_W), "pair": (10, 7, 5, M_ROOF_W),
                   "triple": (12, 8, 6, M_ROOF_W), "six": (18, 11, 7, M_ROOF_W),
                   "single": (8, 6, 5, M_ROOF_W), "ropeway": (34, 20, 12, M_ROOF_W)}   # 設定沒寫的纜車兩端都蓋一個（假設）


def box_bm(bm, center, size, rot_z=0.0, mat=0):
    r = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center)) @ Matrix.Rotation(rot_z, 4, 'Z') @ Matrix.Diagonal((*size, 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=r["verts"])
    for fa in {fa for v in r["verts"] for fa in v.link_faces}:
        fa.material_index = mat
    return r["verts"]


def bm_to_obj(bm, name, mats, coll):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me); COL[coll].objects.link(ob)
    return ob


def poly_curve(name, lines, radius, mat, coll):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = radius; cu.bevel_resolution = 2
    cu.use_fill_caps = True
    for ln in lines:
        sp = cu.splines.new('POLY'); sp.points.add(len(ln) - 1)
        for pt, q in zip(sp.points, ln):
            pt.co = (q[0], q[1], q[2], 1.0)
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu); COL[coll].objects.link(ob)
    return ob


OWN = set(B.get("纜車細部自己做", []))     # 這幾條纜車的支柱、車站、吊椅不用通用的，由 特例.py 的 blender_extra 自己做（鋼索和示意線照舊）
clear_report = []
for L in F["lifts"]:
    sp = SPEC[L["kind"]]
    g = np.array(L["pts"]); cab = np.array(L["cable"])
    d2 = cab[-1, :2] - cab[0, :2]; d2 /= np.linalg.norm(d2)
    side = np.array([-d2[1], d2[0]])
    yaw = math.atan2(d2[1], d2[0])
    lines = []
    for s in (-0.5, 0.5):
        q = cab.copy(); q[:, :2] += side * sp["gauge"] * s; lines.append(q)
    poly_curve("鋼索_" + L["name"], lines, 0.25, M_CABLE, "纜車")
    ob = poly_curve("示意線_" + L["name"], [cab + np.array([0, 0, 1.0])], 3.0, M_LIFTLINE, "纜車_示意線")
    ob["官方斜長_m"] = L["official_len"] or 0; ob["模型斜長_m"] = L["model_len"]
    # 支柱
    bm = bmesh.new()
    for a in range(1, len(g) - 1):
        if L["name"] in OWN:
            break
        gz, top = g[a, 2], cab[a, 2]
        r = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.7, radius2=0.45, depth=top - gz + 2.5)
        bmesh.ops.transform(bm, matrix=Matrix.Translation((g[a, 0], g[a, 1], (top + gz - 1.5) / 2)), verts=r["verts"])
        box_bm(bm, (g[a, 0], g[a, 1], top + 0.5), (0.6, sp["gauge"] + 1.6, 0.6), yaw)
    if len(bm.verts):
        bm_to_obj(bm, "支柱_" + L["name"], [M_STEEL], "纜車")
    else:
        bm.free()
    # 車站
    bm = bmesh.new()
    for end, st in zip((0, -1), STATION.get(L["name"], (STATION_DEFAULT[L["kind"]],) * 2)):
        if st is None or L["name"] in OWN:
            continue
        ln, wd, ht, roof = st
        sgn = -1 if end == 0 else 1
        cxy = g[end, :2] + d2 * sgn * ln * 0.30
        corners = [cxy + d2 * a * ln / 2 + side * b * wd / 2 for a in (-1, 1) for b in (-1, 1)]
        zs = zat([q[0] for q in corners], [q[1] for q in corners])
        z0, z1 = float(min(zs)) - 1.0, float(g[end, 2]) + ht
        box_bm(bm, (cxy[0], cxy[1], (z0 + z1) / 2), (ln, wd, z1 - z0), yaw, 0)
        box_bm(bm, (cxy[0], cxy[1], z1 + 0.4), (ln + 1.6, wd + 1.6, 0.8), yaw, 1 if roof is M_ROOF_R else 2)
    if len(bm.verts):
        bm_to_obj(bm, "車站_" + L["name"], [M_WALL, M_ROOF_R, M_ROOF_W], "纜車")
    else:
        bm.free()
    # 車廂／吊椅
    bm = bmesh.new()
    seg = np.linalg.norm(np.diff(cab, axis=0), axis=1); cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]
    ncab = 0
    if sp["spacing"] is None:            # 往復式：兩台車廂，一邊一台，停在 30% 和 65% 的地方（位置是假設）
        runs = ((-0.5, total * 0.3, total), (0.5, total * 0.65, total))
    else:
        runs = tuple((s, sp["spacing"] * (0.5 + phase), sp["spacing"]) for s, phase in ((-0.5, 0.0), (0.5, 0.5)))
    for s, dist, gap in runs:
        while dist < total - gap * 0.3 and L["name"] not in OWN:
            a = int(np.searchsorted(cum, dist) - 1); a = min(max(a, 0), len(seg) - 1)
            t = (dist - cum[a]) / seg[a]
            q = cab[a] * (1 - t) + cab[a + 1] * t
            xy = q[:2] + side * sp["gauge"] * s
            bx = sp["box"]
            box_bm(bm, (xy[0], xy[1], q[2] - sp["hang"]), bx, yaw, 0)
            box_bm(bm, (xy[0], xy[1], q[2] - (sp["hang"] - bx[2] / 2) / 2), (0.15, 0.15, sp["hang"] - bx[2] / 2), yaw, 1)
            ncab += 1; dist += gap
    if len(bm.verts):
        bm_to_obj(bm, ("車廂_" if L["kind"] in ("gondola", "ropeway") else "吊椅_") + L["name"], [sp["mat"], M_STEEL], "纜車")
    else:
        bm.free()
    # 鋼索離地最小淨高（沿線每 5 m 檢查）
    mn = 1e9
    for a in range(len(cab) - 1):
        nn = max(2, int(seg[a] / 5))
        tt = np.linspace(0, 1, nn)[:, None]
        q = cab[a] * (1 - tt) + cab[a + 1] * tt
        mn = min(mn, float((q[:, 2] - zat(q[:, 0], q[:, 1])).min()))
    clear_report.append((L["name"], round(mn, 1), ncab))
    print("纜車", L["name"], "鋼索最小離地 %.1f m" % mn, "車廂/吊椅", ncab)

# ---------------- 5. 建築 ----------------
# OSM way id: (名稱, 高度假設 m, 屋頂)；設定沒寫的建築一律 6 m、白屋頂
BLD = {int(k): (v["名稱"], v["高_m"], ROOF[v.get("屋頂", "白")]) for k, v in B.get("建築", {}).items()}
DOMES = B.get("圓頂", [])        # 蓋在某棟建築屋頂上的半球：位置、半徑自己從空照圖量，高度是假設
for b in F["buildings"]:
    name, ht, roof = BLD.get(b["id"], ("建築_%d" % b["id"], 6.0, M_ROOF_W))
    p = [q[:2] for q in b["pts"]]
    if p[0] == p[-1]:
        p = p[:-1]
    area = sum(p[a][0] * p[(a + 1) % len(p)][1] - p[(a + 1) % len(p)][0] * p[a][1] for a in range(len(p)))
    if area < 0:
        p = p[::-1]
    zs = zat([q[0] for q in p], [q[1] for q in p])
    z0, z1 = float(min(zs)) - 2.0, float(np.median(zs)) + ht
    n = len(p)
    v = [(q[0], q[1], z0) for q in p] + [(q[0], q[1], z1) for q in p]
    f = [(a, (a + 1) % n, (a + 1) % n + n, a + n) for a in range(n)] + [tuple(range(n, 2 * n))]
    ob = add_mesh("建築_" + name, v, f, [M_WALL, roof], "建築", face_mat=[0] * n + [1])
    ob["高度假設_m"] = ht
    ob["OSM_way"] = b["id"]
    for dm in DOMES:
        if dm["建築"] != b["id"]:
            continue
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=dm["半徑_m"])
        bmesh.ops.delete(bm, geom=[vv for vv in bm.verts if vv.co.z < -0.01], context='VERTS')
        bmesh.ops.transform(bm, matrix=Matrix.Translation((dm["中心"][0], dm["中心"][1], z1)) @ Matrix.Diagonal((1, 1, dm.get("扁率", 0.55), 1)), verts=bm.verts)
        for fa in bm.faces:
            fa.smooth = True
        bm_to_obj(bm, dm["名稱"], [M_ROOF_W], "建築")

# ---------------- 6. 標籤 ----------------
FONT = None
for fp in ("/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"):
    if os.path.exists(fp):
        FONT = bpy.data.fonts.load(fp); break
ctrl = bpy.data.objects.new("標籤朝向", None); COL["標籤"].objects.link(ctrl)
ctrl.empty_display_size = 30
ctrl["說明"] = "所有標籤都複製這個空物件的旋轉；把它的旋轉設成相機的旋轉，標籤就正對相機"


def label(text, ground, lift, size, bgmat, tag):
    x, y, z = ground
    root = bpy.data.objects.new("標籤_" + tag, None); COL["標籤"].objects.link(root)
    root.location = (x, y, z + lift); root.empty_display_size = 4
    con = root.constraints.new('COPY_ROTATION'); con.target = ctrl
    cu = bpy.data.curves.new("字_" + tag, 'FONT'); cu.body = text.replace("\u30fb", "\u00b7"); cu.size = size      # 標籤字型沒有日文中點「・」，換成「·」
    if FONT:
        cu.font = FONT
    cu.align_x = 'CENTER'; cu.align_y = 'CENTER'; cu.extrude = 0.0
    cu.materials.append(M_TEXT)
    t = bpy.data.objects.new("字_" + tag, cu); COL["標籤"].objects.link(t); t.parent = root; t.location = (0, 0, 1.0)
    bpy.context.view_layer.update()
    w = max(t.dimensions.x, size * 0.8) + size * 0.7; h = size * 1.45
    bg = add_mesh("底_" + tag, [(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [(0, 1, 2, 3)], [bgmat], "標籤")
    bg.parent = root
    bg.visible_shadow = False; t.visible_shadow = False        # 標籤牌不在雪面上留影子
    # 桿子（不跟著轉）
    bm = bmesh.new()
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.9, radius2=0.9, depth=lift)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((x, y, z + lift / 2)), verts=r["verts"])
    bm_to_obj(bm, "桿_" + tag, [M_POLE], "標籤")
    return root


# 滑道標籤放在滑道的幾成處；設定有寫就只標寫到的滑道，沒寫就每條都標在中間
LS = float(B.get("標籤倍率", 1.0))        # 模型比較大、相機比較遠的雪場把標籤整個放大
LABEL_AT = B.get("滑道標籤位置")
COURSE_UP = B.get("滑道標籤桿高", {})     # 標籤桿高 m（沒寫＝55）
if LABEL_AT is None:
    LABEL_AT = {c["name"]: 0.5 for c in F["courses"]}
for c in F["courses"]:
    if c.get("sub") or c["name"] not in LABEL_AT:
        continue
    q = c["pts"][int(len(c["pts"]) * LABEL_AT[c["name"]])]
    label(c["name"], q, COURSE_UP.get(c["name"], 55.0) * LS, 40.0 * LS, M_LBL[c["diff"]], c["name"])
LIFT_AT = B.get("纜車標籤位置", {})       # 標籤放在纜線的幾成處（沒寫＝中間）
LIFT_UP = B.get("纜車標籤桿高", {})       # 標籤桿高 m（沒寫＝95）
for L in F["lifts"]:
    at = LIFT_AT.get(L["name"], 0.5)
    if at is None:                        # 設定寫 null＝這條纜車不掛標籤（太短、擠在一起的）
        continue
    cab = np.array(L["cable"]); q = cab[0] * (1 - at) + cab[-1] * at
    gz = float(zat(q[0], q[1]))
    txt = "%s  %s m" % (L["zh"], format(L["official_len"], ",")) if L["official_len"] else "%s  約 %s m" % (L["zh"], format(round(L["model_len"]), ","))
    label(txt, (q[0], q[1], gz), LIFT_UP.get(L["name"], 95.0) * LS, 27.0 * LS, M_LBL_LIFT, L["zh"])
for pk in F["peaks"]:
    if not pk.get("name"):
        continue
    label("▲ %s %s m" % (pk["name"], format(round(float(pk.get("ele") or pk["xyz"][2])), ",")), pk["xyz"], 60.0 * LS, 27.0 * LS, M_LBL_INFO, pk["name"])
for ex in B.get("額外標籤", []):          # 自己加的說明標籤：掛在某條纜車的山頂站旁，或直接給座標
    if "纜車山頂" in ex:
        g1 = [L for L in F["lifts"] if L["name"] == ex["纜車山頂"]][0]
        dx, dy = ex.get("偏移", [0, 0])
        at = (g1["pts"][-1][0] + dx, g1["pts"][-1][1] + dy, g1["pts"][-1][2])
    else:
        px, py = ex["位置"]
        at = (px, py, float(zat(px, py)) + ex.get("加高", 0))
    label(ex["文字"], at, ex.get("桿高", 80.0) * LS, 27.0 * LS, M_LBL_INFO, ex["名稱"])

# ---------------- 6b. 這座雪場自己加的東西 ----------------
# 雪場/<名稱>/特例.py 有 blender_extra(ctx) 就呼叫：ctx 是這支腳本的全部變數（bpy、bmesh、zat、box_bm、bm_to_obj、poly_curve、label、材質、COL、F、B…）
SP_ = R.special()
if SP_ and hasattr(SP_, "blender_extra"):
    SP_.blender_extra(dict(globals()))

# ---------------- 7. 燈光、世界、相機 ----------------
sun_d = bpy.data.lights.new("太陽", 'SUN'); sun_d.energy = 2.3; sun_d.angle = math.radians(3.0); sun_d.color = (1.0, 0.95, 0.88)
sun = bpy.data.objects.new("太陽", sun_d); COL["燈光相機"].objects.link(sun)
az, el = math.radians(float(B.get("太陽方位角", 150.0))), math.radians(float(B.get("太陽仰角", 33.0)))       # 沒寫＝方位角 150°（東南偏南）、仰角 33°
tosun = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
sun.rotation_euler = (-tosun).to_track_quat('-Z', 'Y').to_euler()
world = bpy.data.worlds.new("天空"); world.use_nodes = True; scene.world = world
bgn = world.node_tree.nodes.get("Background")
bgn.inputs["Color"].default_value = (0.62, 0.76, 1.0, 1); bgn.inputs["Strength"].default_value = 0.32


def camera(name, loc, look, lens=35.0, ortho=None):
    cd = bpy.data.cameras.new(name); cd.clip_start = 5.0; cd.clip_end = 30000.0; cd.lens = lens
    if ortho:
        cd.type = 'ORTHO'; cd.ortho_scale = ortho
    ob = bpy.data.objects.new(name, cd); COL["燈光相機"].objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob


cx = XMIN + (NX - 1) * STEP / 2; cy = YMIN + (NY - 1) * STEP / 2
CAMS = B.get("相機")
if not CAMS:      # 設定沒寫相機：先給一台從東側上空看的全景和一台正上方，位置之後自己調
    span = (NX - 1) * STEP
    CAMS = [{"名稱": "相機_全景", "位置": [cx + span * 1.2, cy - span * 0.1, float(H.max()) + span * 0.45],
             "看向": [cx, cy, float(H.mean())], "鏡頭": 44.0, "主相機": True},
            {"名稱": "相機_正上方", "正上方": True}]
cam_main = None
for cm in CAMS:
    if cm.get("正上方"):
        cam_top = camera(cm["名稱"], (cx, cy, 6000.0), (cx, cy, 0.0), ortho=cm.get("正交寬_m") or (NX - 1) * STEP * 1.04)   # 南北比較長、上下會被裁掉的雪場自己寫 正交寬_m
        cam_top.rotation_euler = (0, 0, 0)
        continue
    ob = camera(cm["名稱"], tuple(cm["位置"]), tuple(cm["看向"]), cm.get("鏡頭", 35.0))
    if cm.get("主相機") or cam_main is None:
        cam_main = ob
scene.camera = cam_main
ctrl.rotation_euler = cam_main.rotation_euler

for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
    try:
        scene.render.engine = eng; break
    except TypeError:
        pass
scene.render.resolution_x, scene.render.resolution_y = 2400, 1500
scene.view_settings.view_transform = 'Standard'
scene["資料來源"] = B.get("資料來源", "高程、空照：%s；纜車／滑道／建築：OpenStreetMap" % CFG.get("地形來源", ""))
scene["原點"] = "北緯 %.5f 東經 %.5f；X 東、Y 北、Z 真實標高（m）" % (meta["LAT0"], meta["LON0"])

json.dump({"鋼索最小離地_m": clear_report, "底座底面標高": ZBASE, "樹": NT,
           "地形頂點": len(terrain.data.vertices)}, open(LOG, "w"), ensure_ascii=False, indent=1)
bpy.ops.file.pack_all()          # 貼圖打包進 .blend，檔案搬走也不會掉圖
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("已存", OUT)
