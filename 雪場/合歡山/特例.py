# -*- coding: utf-8 -*-
"""合歡山滑雪場的特例處理。

這座雪場已經停用：纜車拆了、原版松雪樓 1999 年拆掉重蓋，OpenStreetMap 上沒有纜車也沒有滑道，
所以纜車、滑道、當年的建築全部在這裡補。哪些是量到的、哪些是推定和假設，都寫在每一段的註解和 README.md。

流程/03_冬季貼圖與圖徵.py 會呼叫 features()、courses()、areas()；
流程/04_建模.py 會呼叫 blender_extra()（纜車支柱、吊椅、機房、松雪樓、圓亭）。
網頁/打包.py 會呼叫 game_buildings()（遊戲裡的松雪樓、圓亭、機房、山麓小屋：同一組位置和尺寸，簡化成方塊）。
座標：模型座標，公尺，x 往東、y 往北。
"""
import math
import numpy as np

# ---------------- 纜車（位置是量的，樣式是推定） ----------------
LIFT_NAME = "滑雪纜車"
LIFT_LOW = (263.0, 56.0)        # 山麓端：國土測繪中心舊版 1/10,000 像片基本圖上「滑雪纜車線」的下端
LIFT_TOP = (6.5, -200.5)        # 山頂端：2024 正射影像上機房遺跡（紅磚殘牆）的中心
TOWERS_AT = (48, 114, 180, 239, 293, 340)   # 支柱離山麓端的水平距離 m：前五根照舊圖線上的記號，最後一根往下挪到機房外（推定）
GAUGE = 3.5                     # 兩條鋼索的間距 m（假設）
CHAIR_GAP = 12.0                # 吊椅間距 m（假設）
HANG = 2.5                      # 鋼索到椅面 m（假設）

# ---------------- 當年的建築 ----------------
SXL_O = (247.0, 84.0)           # 原版松雪樓主棟中心：放在現在松雪樓的基地上（假設是原地重建），位置是推定
SXL_AZ = 150.0                  # 長邊的方位角（度，往南南東）：照現在的基地方向和老照片的透視推定
PAVILION = (300.0, 62.0)        # 圓形玻璃亭：照國家檔案老照片（拍攝年份沒查到）的方向、遠近、高低推定在松雪樓下方路邊
# 留下來的 OSM 建築（現在還在、當年也有的）；其他的（現在的松雪樓、武嶺、新蓋的）拿掉
BLD_KEEP = {237332535: "滑雪訓練中心", 237332540: "合歡山莊", 413338220: "合歡山莊附屬"}
for _i in (237332530, 237332531, 237332542, 237332543, 237332544, 237332546, 237332547, 237332548,
           237332554, 237332578, 237332580, 1351091957, 1351091958):
    BLD_KEEP[_i] = None         # 寒訓中心一帶（當年是不是這幾棟＝假設）
# 留下來的道路：台14甲和通往松雪樓、訓練中心、合歡山莊、寒訓中心的路（路線用現在的，假設當年一樣）
ROAD_KEEP = {325390960: "secondary", 512264680: "secondary", 65642300: "residential", 874921841: "residential",
             221210183: "residential", 580434283: "residential", 1026557734: "residential", 1351091960: "residential",
             1351091959: "residential"}


def _lift_axis():
    a = np.array(LIFT_LOW, float); b = np.array(LIFT_TOP, float)
    d = b - a; n = float(np.linalg.norm(d))
    return a, b, d / n, n


def _sxl_axes():
    az = math.radians(SXL_AZ)
    a2 = np.array([math.sin(az), math.cos(az)])       # 長邊方向（往南南東）
    b2 = np.array([-a2[1], a2[0]])                    # 短邊方向（往東北東＝下坡、正面）
    return np.array(SXL_O, float), a2, b2


def features(f, cfg, tools):
    """把現況的 OSM 圖徵改成當年的樣子：補纜車、挑建築、挑道路。"""
    zat = tools["zat"]
    a, b, u, n = _lift_axis()
    pts = [a] + [a + u * s for s in TOWERS_AT] + [b]
    f["lifts"] = [{"id": -1, "name": LIFT_NAME, "kind": "chair_lift", "occupancy": "1",
                   "pts": [[float(x), float(y), float(zat(x, y))] for x, y in pts]}]
    f["buildings"] = [dict(bd, name=BLD_KEEP[bd["id"]] or bd.get("name")) for bd in f["buildings"] if bd["id"] in BLD_KEEP]
    roads = []
    for r in f["roads"]:
        if r["id"] in ROAD_KEEP:
            r = dict(r); r["highway"] = ROAD_KEEP[r["id"]]; roads.append(r)
    f["roads"] = roads
    for pk in f["peaks"]:
        if pk.get("name") == "合歡山東峰":
            pk["ele"] = 3421          # 百岳常用的標高 3,421 m（OSM 寫 3,419）
    return f


def courses(pistes, stations, cfg):
    """滑道：OSM 沒有。兩條都是照地形、舊圖和老照片畫的推定路線，名字是我取的。"""
    return [
        {"name": "主滑雪道", "diff": "intermediate",
         "pts": [[14, -188], [70, -160], [135, -108], [195, -52], [240, 0], [262, 34], [272, 46]],
         "note": "纜車東南側的草坡，從山頂站滑回松雪樓；位置推定（舊圖上纜車西北側下半段是冷杉林），1965 年林務局規劃寫滑雪道長 420 m"},
        {"name": "樓前雪坡", "diff": "easy",
         "pts": [[280, 44], [312, 16], [345, -14], [380, -42], [402, -58]],
         "note": "松雪樓下方到滑雪訓練中心的緩坡；國家檔案的比賽老照片（拍攝年份沒查到）就是在這片坡上拍的，路線推定"},
    ]


def areas(pistes, cfg):
    """一定不長樹的範圍：松雪樓基地、圓亭、纜車兩端。"""
    O, a2, b2 = _sxl_axes()
    def q(s, b):
        p = O + a2 * s + b2 * b; return (float(p[0]), float(p[1]))
    lodge = [q(-34, -9), q(-34, 15), q(16, 15), q(16, -9)]
    a, b, u, n = _lift_axis(); v = np.array([-u[1], u[0]])
    def sq(c, r):
        c = np.array(c, float); return [tuple(c + u * i * r + v * j * r) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return [lodge, sq(LIFT_TOP, 11), sq(LIFT_LOW, 9), sq(PAVILION, 7)]


# =====================================================================================
# Blender：纜車細部和當年的建築（流程/04_建模.py 在標籤做完之後呼叫；c＝那支腳本的全部變數）
# =====================================================================================
def blender_extra(c):
    bmesh, Matrix = c["bmesh"], c["Matrix"]
    zat, box_bm, bm_to_obj, poly_curve, principled = c["zat"], c["box_bm"], c["bm_to_obj"], c["poly_curve"], c["principled"]
    M_STEEL, M_SNOW = c["M_STEEL"], c["M_ROOF_W"]
    BRICK = principled("紅磚", (0.50, 0.17, 0.11), 0.85)
    CONC = principled("混凝土", (0.56, 0.56, 0.54), 0.8)
    WHITE = principled("白牆", (0.90, 0.90, 0.86), 0.7)
    GLASS = principled("窗", (0.05, 0.08, 0.12), 0.2)
    REDF = principled("圓亭紅框", (0.72, 0.13, 0.09), 0.5)
    MACH = principled("機械", (0.16, 0.30, 0.24), 0.5, metallic=0.3)
    SEAT = principled("吊椅座", (0.42, 0.27, 0.13), 0.7)

    def cyl(bm, center, radius, depth, mat, seg=20):
        r = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=radius, radius2=radius, depth=depth)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(center), verts=r["verts"])
        for fa in {fa for vv in r["verts"] for fa in vv.link_faces}:
            fa.material_index = mat

    def face(bm, pts, mat):
        fa = bm.faces.new([bm.verts.new(p) for p in pts]); fa.material_index = mat

    def ground_min(pts):
        return float(np.min(zat([p[0] for p in pts], [p[1] for p in pts])))

    L = [l for l in c["F"]["lifts"] if l["name"] == LIFT_NAME][0]
    g = np.array(L["pts"]); cab = np.array(L["cable"])
    u = cab[-1, :2] - cab[0, :2]; u /= np.linalg.norm(u)          # 山麓 → 山頂
    v = np.array([-u[1], u[0]])
    yaw = math.atan2(u[1], u[0])

    # ---------- 支柱：方形桁架柱＋T 形橫擔（橫擔和托索輪照老照片；柱身是桁架還是鋼管看不到＝假設） ----------
    bm = bmesh.new(); struts = []
    for k in range(1, len(g) - 1):
        x, y, gz = g[k]; top = cab[k, 2]
        hb, ht, z0, z1 = 0.95, 0.30, gz - 0.3, top + 0.75
        def corner(i, t):
            sx, sy = ((1, 1), (-1, 1), (-1, -1), (1, -1))[i]
            hw = hb + (ht - hb) * t
            p = np.array([x, y]) + u * sx * hw + v * sy * hw
            return (p[0], p[1], z0 + (z1 - z0) * t)
        n = max(3, int(round((z1 - z0) / 1.6)))
        for i in range(4):
            struts.append([corner(i, 0), corner(i, 1)])
            for j in range(n):
                t0, t1 = j / n, (j + 1) / n
                struts.append([corner(i, t1), corner((i + 1) % 4, t1)])
                struts.append([corner(i, t0), corner((i + 1) % 4, t1)] if j % 2 == 0 else [corner((i + 1) % 4, t0), corner(i, t1)])
        box_bm(bm, (x, y, top + 0.55), (0.35, GAUGE + 1.3, 0.35), yaw, 0)            # 橫擔
        for s in (-0.5, 0.5):
            p = np.array([x, y]) + v * GAUGE * s
            box_bm(bm, (p[0], p[1], top - 0.18), (1.7, 0.14, 0.26), yaw, 0)          # 托索輪組
            box_bm(bm, (p[0], p[1], top + 0.18), (0.14, 0.14, 0.5), yaw, 0)
        box_bm(bm, (x, y, gz - 0.25), (2.6, 2.6, 1.0), yaw, 1)                       # 混凝土基座
    bm_to_obj(bm, "支柱橫擔_" + LIFT_NAME, [M_STEEL, CONC], "纜車")
    poly_curve("支柱桁架_" + LIFT_NAME, struts, 0.06, M_STEEL, "纜車")

    # ---------- 單人吊椅（單人＝照老照片上小小的吊具推定；間距、樣式是假設） ----------
    seg = np.linalg.norm(np.diff(cab, axis=0), axis=1); cum = np.concatenate([[0], np.cumsum(seg)]); total = cum[-1]
    bm = bmesh.new(); nchair = 0
    for s, phase, fwd in ((-0.5, 0.0, 1), (0.5, 0.5, -1)):          # 上山那一側臉朝山上，下山那一側臉朝山下
        dist = 9.0 + CHAIR_GAP * phase
        while dist < total - 9.0:
            a = min(max(int(np.searchsorted(cum, dist) - 1), 0), len(seg) - 1)
            t = (dist - cum[a]) / seg[a]; q = cab[a] * (1 - t) + cab[a + 1] * t
            p = q[:2] + v * GAUGE * s; zc = q[2]
            box_bm(bm, (p[0], p[1], zc - HANG / 2), (0.07, 0.07, HANG), yaw, 0)
            box_bm(bm, (p[0], p[1], zc - HANG), (0.50, 0.50, 0.07), yaw, 1)
            bp = p - u * fwd * 0.25
            box_bm(bm, (bp[0], bp[1], zc - HANG + 0.28), (0.06, 0.50, 0.50), yaw, 1)
            fp = p + u * fwd * 0.38
            box_bm(bm, (fp[0], fp[1], zc - HANG - 0.42), (0.05, 0.45, 0.05), yaw, 0)
            nchair += 1; dist += CHAIR_GAP
    ob = bm_to_obj(bm, "吊椅_" + LIFT_NAME, [M_STEEL, SEAT], "纜車")
    ob["吊椅數_假設"] = nchair

    # ---------- 山頂站：紅磚機房（位置、大小、方向量自 2024 正射影像的遺跡；高度和屋頂照遺跡照片估） ----------
    T = g[-1, :2]; zc = float(cab[-1, 2]); zf = float(g[-1, 2]) - 0.5        # 地板比中心的地面低一點（遺跡是挖進坡裡的）
    LEN, WID, EAVE, RIDGE, PORCH = 12.0, 9.5, 4.6, 6.8, 4.0
    def W(a_, b_, z=None):
        p = T + u * a_ + v * b_
        return (p[0], p[1]) if z is None else (p[0], p[1], z)
    bm = bmesh.new()
    zmin = ground_min([W(a_, b_) for a_ in (-LEN / 2, LEN / 2) for b_ in (-WID / 2, WID / 2)]) - 1.0
    box_bm(bm, W(0, 0, (zmin + zf) / 2), (LEN, WID, zf - zmin), yaw, 1)                       # 基座
    a0, a1 = -LEN / 2 + PORCH, LEN / 2                                                        # 有牆的那一段（靠山上）
    box_bm(bm, W(a1 - 0.15, 0, zf + EAVE / 2), (0.3, WID, EAVE), yaw, 0)                      # 山上那面山牆
    for sb in (-1, 1):
        box_bm(bm, W((a0 + a1) / 2, sb * (WID / 2 - 0.15), zf + EAVE / 2), (a1 - a0, 0.3, EAVE), yaw, 0)     # 兩側磚牆
        box_bm(bm, W(a0, sb * (WID / 2 - 0.8), zf + EAVE / 2), (0.3, 1.6, EAVE), yaw, 0)                    # 開口兩邊的磚墩
        for a_ in (-LEN / 2, a0, (a0 + a1) / 2, a1):
            box_bm(bm, W(a_, sb * WID / 2, zf + EAVE / 2), (0.45, 0.45, EAVE), yaw, 1)                      # 混凝土柱
        box_bm(bm, W(0, sb * WID / 2, zf + EAVE - 0.22), (LEN, 0.45, 0.45), yaw, 1)                         # 圈梁
    for a_ in (-LEN / 2, a0, a1):
        box_bm(bm, W(a_, 0, zf + EAVE - 0.22), (0.45, WID, 0.45), yaw, 1)
    box_bm(bm, W(-LEN / 2 + PORCH / 2, 0, zf + EAVE + 0.12), (PORCH, WID + 0.6, 0.25), yaw, 1)             # 山下那一段：開放的門廊，平頂
    box_bm(bm, W(-LEN / 2 + PORCH / 2, 0, zf + EAVE + 0.33), (PORCH, WID + 0.6, 0.18), yaw, 2)
    for a_ in (a0, a1):                                                                                    # 兩面山牆的三角形
        face(bm, [W(a_, -WID / 2, zf + EAVE), W(a_, WID / 2, zf + EAVE), W(a_, 0, zf + RIDGE)], 0)
    ov = 0.5; dz = (RIDGE - EAVE) / (WID / 2) * ov
    for sb in (-1, 1):                                                                                     # 斜屋頂（積雪）
        face(bm, [W(a0 - 0.3, sb * (WID / 2 + ov), zf + EAVE - dz + 0.12), W(a1 + 0.4, sb * (WID / 2 + ov), zf + EAVE - dz + 0.12),
                  W(a1 + 0.4, 0, zf + RIDGE + 0.12), W(a0 - 0.3, 0, zf + RIDGE + 0.12)], 2)
    cyl(bm, W(0, 0, zc), GAUGE / 2, 0.22, 3, 28)                                                           # 驅動輪（水平大輪）
    cyl(bm, W(0, 0, (zc + zf) / 2), 0.16, zc - zf, 3, 10)
    box_bm(bm, W(2.7, 0, zf + 0.85), (2.6, 1.7, 1.7), yaw, 4)                                              # 馬達、減速機（示意）
    box_bm(bm, W(0.6, 0, zf + 0.5), (1.6, 1.2, 1.0), yaw, 4)
    ob = bm_to_obj(bm, "纜車山頂站_紅磚機房", [BRICK, CONC, M_SNOW, M_STEEL, MACH], "纜車")
    ob["說明"] = "位置、平面大小（約 12×9.5 m）、方向量自 2024 正射影像的遺跡；高度、屋頂、機械是照遺跡照片估的"

    # ---------- 山麓站：迴轉輪、鋼架、配重、小屋（位置是舊圖線的下端；樣子沒有照片＝假設） ----------
    S = g[0, :2]; zs = float(g[0, 2]); zc0 = float(cab[0, 2])
    def W0(a_, b_, z):
        p = S + u * a_ + v * b_; return (p[0], p[1], z)
    bm = bmesh.new()
    cyl(bm, W0(0, 0, zc0), GAUGE / 2, 0.22, 0, 28)
    top = zc0 + 0.75
    for sa in (-1.3, 1.3):
        for sb in (-2.5, 2.5):
            box_bm(bm, W0(sa, sb, (zs - 0.5 + top) / 2), (0.25, 0.25, top - zs + 0.5), yaw, 0)
        box_bm(bm, W0(sa, 0, top), (0.25, 5.25, 0.25), yaw, 0)
    for sb in (-2.5, 0, 2.5):
        box_bm(bm, W0(0, sb, top), (2.85, 0.25, 0.25), yaw, 0)
    box_bm(bm, W0(0, 0, (zc0 + top) / 2), (0.3, 0.3, top - zc0), yaw, 0)
    box_bm(bm, W0(-4.6, 0, zs + 1.0), (1.5, 1.5, 2.6), yaw, 1)                                 # 配重塊
    box_bm(bm, W0(-2.4, 0, zc0 + 0.1), (4.4, 0.12, 0.12), yaw, 0)
    box_bm(bm, W0(-1.0, 6.2, zs + 1.0), (3.2, 2.6, 3.0), yaw, 2)                               # 管理小屋
    box_bm(bm, W0(-1.0, 6.2, zs + 2.65), (3.7, 3.1, 0.3), yaw, 3)
    bm_to_obj(bm, "纜車山麓站_迴轉輪", [M_STEEL, CONC, WHITE, M_SNOW], "纜車")

    # ---------- 原版松雪樓（1966–1999）：白色平頂三層主棟＋兩層側棟，樣子照國家檔案老照片（拍攝年份沒查到）；尺寸全是估的 ----------
    O, a2, b2 = _sxl_axes()
    yaw2 = math.atan2(a2[1], a2[0]); zt = float(zat(O[0], O[1])); FL = 3.3
    def Q(s, b, z):
        p = O + a2 * s + b2 * b; return (p[0], p[1], z)
    bm = bmesh.new()

    def block(s0, s1, b0, b1, h, floors, band=False, base=None):
        zb = (ground_min([Q(s, b, 0) for s in (s0, s1) for b in (b0, b1)]) - 1.0) if base is None else base
        sm, bmid = (s0 + s1) / 2, (b0 + b1) / 2
        box_bm(bm, Q(sm, bmid, (zb + zt + h) / 2), (s1 - s0, b1 - b0, zt + h - zb), yaw2, 0)
        box_bm(bm, Q(sm, bmid, zt + h + 0.15), (s1 - s0 + 0.5, b1 - b0 + 0.5, 0.3), yaw2, 1)           # 平屋頂（積雪）
        for k in range(floors):
            zw = zt + 1.0 + k * FL + 0.75
            for bb in (b0 - 0.04, b1 + 0.04):                                                          # 長邊的窗
                if band:
                    box_bm(bm, Q(sm, bb, zw), (s1 - s0 - 2.0, 0.14, 1.5), yaw2, 2)
                else:
                    for s in np.arange(s0 + 1.7, s1 - 1.0, 3.0):
                        box_bm(bm, Q(s, bb, zw), (1.7, 0.14, 1.4), yaw2, 2)
            for ss in (s0 - 0.04, s1 + 0.04):                                                          # 短邊的窗
                for b in np.arange(b0 + 1.9, b1 - 1.0, 3.2):
                    box_bm(bm, Q(ss, b, zw), (0.14, 1.7, 1.4), yaw2, 2)

    block(-12, 4, -5.5, 5.5, 10.5, 3)                          # 主棟（三層）
    block(4, 12, -4.5, 5.0, 9.8, 3)                            # 南端那一塊（三層，老照片最左邊的白色方塊）
    block(-30, -12, -4.5, 5.0, 7.0, 2, band=True)              # 北側兩層側棟（橫帶窗）
    block(-6, -1, -2.0, 2.0, 13.0, 0, base=zt + 10.5)          # 屋頂突出物
    box_bm(bm, Q(4.6, 6.0, zt + 6.8), (1.0, 1.0, 13.6), yaw2, 3)                 # 煙囪
    ob = bm_to_obj(bm, "建築_松雪樓_原版1966", [WHITE, M_SNOW, GLASS, CONC], "建築")
    ob["說明"] = "1966 完工、1999 拆除重建。位置放在現在松雪樓的基地；棟數、層數、平頂照老照片；長寬高全是估的"

    # ---------- 圓形玻璃亭：紅框、玻璃、平頂（顏色照彩色老照片（拍攝年份沒查到）；位置推定、尺寸估） ----------
    px, py = PAVILION; zp = float(zat(px, py))
    bm = bmesh.new()
    zb = ground_min([(px + dx, py + dy) for dx in (-3, 3) for dy in (-3, 3)]) - 0.8
    cyl(bm, (px, py, (zb + zp + 3.0) / 2), 2.6, zp + 3.0 - zb, 0, 24)              # 下層（紅色）
    cyl(bm, (px, py, zp + 3.12), 3.2, 0.25, 2, 24)                                  # 樓板
    cyl(bm, (px, py, zp + 3.25 + 1.3), 2.55, 2.6, 1, 24)                            # 上層玻璃
    for k in range(12):
        an = 2 * math.pi * k / 12
        box_bm(bm, (px + 2.6 * math.cos(an), py + 2.6 * math.sin(an), zp + 3.25 + 1.3), (0.14, 0.14, 2.6), an, 0)
    cyl(bm, (px, py, zp + 5.85 + 0.2), 3.5, 0.4, 3, 24)                             # 平頂（出挑、積雪）
    ob = bm_to_obj(bm, "建築_圓形玻璃亭", [REDF, GLASS, WHITE, M_SNOW], "建築")
    ob["說明"] = "老照片上松雪樓旁的圓亭。位置照老照片的方向、遠近、高低推定在松雪樓下方路邊；直徑和高度是估的"
    print("合歡山：支柱 %d 根、吊椅 %d 張（假設）、機房、山麓站、原版松雪樓、圓亭 已加" % (len(g) - 2, nchair))


def game_buildings(zat):
    """網頁用的簡化建築（網頁/打包.py 呼叫）。

    位置和尺寸跟 blender_extra() 是同一組數字（一樣是推定和假設），遊戲裡只留方塊外框、平頂和一圈深色窗帶；
    機房的斜屋頂、門廊、松雪樓的煙囪、山麓站的鋼架和迴轉輪沒有做進遊戲。
    zat(x, y)＝模型地面高。回傳的 top、bands 是絕對高程。
    """
    def rect(o, a, b, s0, s1, t0, t1):
        return [[float(v) for v in (o + a * s + b * t)] for s, t in ((s0, t0), (s1, t0), (s1, t1), (s0, t1))]

    def ring(cx, cy, r, n=16):
        return [[cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)] for k in range(n)]

    out = []
    # 原版松雪樓：三個方塊＋屋頂突出物（跟 blender_extra 的 block() 同一組數字）
    O, a2, b2 = _sxl_axes(); zt = zat(O[0], O[1]); FL = 3.3; white = "#e9e6da"
    win = lambda floors: [[zt + 1.0 + k * FL + 0.05, zt + 1.0 + k * FL + 1.45] for k in range(floors)]
    out.append(dict(name="松雪樓", pts=rect(O, a2, b2, -12, 4, -5.5, 5.5), top=zt + 10.5, col=white, bands=win(3)))
    out.append(dict(name="松雪樓", pts=rect(O, a2, b2, 4, 12, -4.5, 5.0), top=zt + 9.8, col=white, bands=win(3)))
    out.append(dict(name="松雪樓", pts=rect(O, a2, b2, -30, -12, -4.5, 5.0), top=zt + 7.0, col=white, bands=win(2)))
    out.append(dict(name="松雪樓", pts=rect(O, a2, b2, -6, -1, -2.0, 2.0), top=zt + 13.0, col=white))
    # 圓形玻璃亭：紅色圓筒，上層一圈玻璃
    px, py = PAVILION; zp = zat(px, py)
    out.append(dict(name="圓亭", pts=ring(px, py, 2.6), top=zp + 6.1, col="#b82117", bands=[[zp + 3.3, zp + 5.8]]))
    # 山頂站紅磚機房：只做有牆的那一段（靠山上 8 m × 9.5 m），山下那 4 m 的開放門廊留空，鋼索從那裡進去
    a, b, u, n = _lift_axis(); v = np.array([-u[1], u[0]])
    zf = zat(b[0], b[1]) - 0.5
    out.append(dict(name="纜車機房", pts=rect(b, u, v, -2.0, 6.0, -4.75, 4.75), top=zf + 5.7, col="#a84a32"))
    # 山麓站旁的管理小屋、配重塊（樣子沒有照片＝假設）
    zs = zat(a[0], a[1])
    out.append(dict(name="纜車管理小屋", pts=rect(a, u, v, -2.6, 0.6, 4.9, 7.5), top=zs + 2.8, col=white))
    out.append(dict(name="纜車配重", pts=rect(a, u, v, -5.35, -3.85, -0.75, 0.75), top=zs + 2.3, col="#8f8f8a"))
    return out
