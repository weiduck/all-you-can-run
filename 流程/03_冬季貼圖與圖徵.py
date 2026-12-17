# 從空照圖（或公開的地表分類圖）分出「開闊地／森林」，做冬季貼圖、樹的位置、滑道與纜車的最終資料，並和官方數字比對
# 用法：python3 -I 流程/03_冬季貼圖與圖徵.py <雪場名稱>
# 讀寫都在 雪場/<雪場名稱>/build/；官方數字、判讀門檻讀 設定.json；OSM 對不上官方的地方寫在 特例.py
# （特例.py 可以有：features＝改圖徵、courses＝整理滑道、areas＝整塊雪面）。
import sys, os
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, math
import resort
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

R = resort.arg()
CFG = R.cfg
BUILD = R.build
m = json.load(open(os.path.join(BUILD, "meta.json")))
f = json.load(open(os.path.join(BUILD, "osm_圖徵.json")))
H = np.load(os.path.join(BUILD, "height.npy"))
XMIN, XMAX, YMIN, YMAX, STEP, PXM = m["XMIN"], m["XMAX"], m["YMIN"], m["YMAX"], m["STEP"], m["PXM"]
LC = CFG.get("開闊地判讀", {}).get("方法") == "地表分類"     # 空照不能公開的雪場：不讀空照，改讀公開的地表分類圖（流程/地表分類.py）
if LC:
    th, tw = m["tex_h"], m["tex_w"]
else:
    photo = np.asarray(Image.open(os.path.join(BUILD, "空照圖.png")), dtype=np.float32) / 255
    th, tw = photo.shape[:2]

def zat(x, y):
    fx = np.clip((np.asarray(x, float) - XMIN) / STEP, 0, H.shape[1] - 1.001)
    fy = np.clip((np.asarray(y, float) - YMIN) / STEP, 0, H.shape[0] - 1.001)
    x0 = np.floor(fx).astype(int); y0 = np.floor(fy).astype(int); tx = fx - x0; ty = fy - y0
    return (H[y0, x0] * (1 - tx) + H[y0, x0 + 1] * tx) * (1 - ty) + (H[y0 + 1, x0] * (1 - tx) + H[y0 + 1, x0 + 1] * tx) * ty

def P(q):
    return ((q[0] - XMIN) / PXM, (YMAX - q[1]) / PXM)

def densify(pts, step=5.0):
    out = [np.array(pts[0][:2], float)]
    for a, b in zip(pts, pts[1:]):
        a = np.array(a[:2], float); b = np.array(b[:2], float)
        n = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
        for i in range(1, n + 1):
            out.append(a + (b - a) * i / n)
    out = np.array(out)
    return np.column_stack([out, zat(out[:, 0], out[:, 1])])

def len3(p):
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())

def len2(p):
    return float(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1).sum())

# ---------- 官方數字（設定.json 的「官方規格」） ----------
OFF = CFG.get("官方規格", {})
# 官方沒公布的欄位可以不寫（或寫 null）：長度、斜度沒寫就只列模型量到的數字
OFFICIAL_COURSE = {k: (v.get("長_m"), v.get("平均斜度"), v.get("最大斜度"), v.get("難度")) for k, v in OFF.get("滑道", {}).items()}   # 名稱: (長度 m, 平均斜度°, 最大斜度°, 難度)
OFFICIAL_LIFT = OFF.get("纜車", {})                      # OSM 名稱（OSM 沒名字的寫 way id）: {官方名稱, 中文, 長_m, 種類, 塔高假設_m}，都可以缺
TOWER_DEFAULT = {"gondola": 14.0, "chair_lift": 9.0, "cable_car": 25.0}     # 設定裡沒寫的纜車，塔高用這個（假設）
DIFF_NORM = {"novice": "easy", "expert": "advanced", "freeride": "advanced", "extreme": "advanced"}   # OSM 其他難度寫法歸到三級

# ---------- 滑道 ----------
SP_ = R.special()
if SP_ and hasattr(SP_, "features"):
    # 這座雪場自己改圖徵：補 OSM 沒有的纜車、把建築換成當年的樣子、挑道路……（已經拆掉的雪場用）
    # 回傳改好的 f；纜車照 OSM 的格式給 {id, name, pts[[x,y,z]…], kind, occupancy}，中間的點＝支柱
    f = SP_.features(f, CFG, {"zat": zat, "ll2xy": lambda lat, lon: ((lon - m["LON0"]) * m["MLON"], (lat - m["LAT0"]) * m["MLAT"])}) or f
if SP_ and hasattr(SP_, "courses"):
    courses = SP_.courses(f["pistes"], f["stations"], CFG)       # 這座雪場自己的整理方式（雪場/<名稱>/特例.py）
else:
    courses = []                                                 # 沒有特例：OSM 的滑道一條算一條，難度照 OSM
    for p in f["pistes"]:
        courses.append({"name": p["name"] or "未命名滑道", "pts": p["pts"], "diff": p.get("difficulty") or "easy", "note": "OSM way %d" % p["id"]})
rows = []
for c in courses:
    d = densify(c["pts"])
    if d[0, 2] < d[-1, 2]:
        d = d[::-1]                       # 一律從高往低
    off = None if c.get("sub") else OFFICIAL_COURSE.get(c["name"])     # sub＝同一片雪面的支線／連絡道，不算進官方那一條
    c["diff"] = (off[3] if off and off[3] else c.get("diff")) or "easy"
    c["diff"] = DIFF_NORM.get(c["diff"], c["diff"])
    c["official_len"] = off[0] if off else None
    c["official_avg"] = off[1] if off else None
    c["official_max"] = off[2] if off else None
    c["model_len"] = round(len3(d), 1)
    c["drop"] = round(float(d[0, 2] - d[-1, 2]), 1)
    c["model_avg"] = round(math.degrees(math.atan2(d[0, 2] - d[-1, 2], len2(d))), 1)
    # 最大斜度：沿線每 50 m 一段的最陡處
    seg = 10
    mx = 0.0
    for i in range(0, len(d) - seg):
        dz = d[i, 2] - d[i + seg, 2]; dl = len2(d[i:i + seg + 1])
        mx = max(mx, math.degrees(math.atan2(dz, dl)))
    c["model_max50"] = round(mx, 1)
    c["top_z"] = round(float(d[0, 2]), 1); c["bottom_z"] = round(float(d[-1, 2]), 1)
    c["pts"] = [[round(float(v), 2) for v in q] for q in d]
    rows.append(c)
print("滑道        官方長  模型長   差%   落差  官方平均/最大  模型平均/每50m最陡")
for c in sorted(rows, key=lambda c: c["name"]):
    ol = c["official_len"]
    print("%-6s %8s %7.0f %6s %6.0f   %s        %.1f / %.1f" % (
        c["name"], ol if ol else "—", c["model_len"], ("%+.0f" % ((c["model_len"] / ol - 1) * 100)) if ol else "—",
        c["drop"], ("%s/%s°" % tuple("—" if v is None else "%d" % v for v in (c["official_avg"], c["official_max"]))) if ol else "—   ", c["model_avg"], c["model_max50"]))
otot = sum(v[0] for v in OFFICIAL_COURSE.values() if v[0])           # 官方沒有公布任何一條的長度就不比
if otot:
    tot = sum(c["model_len"] for c in rows if c["official_len"])
    print("%d 條合計 模型 %.0f m，官方 %d m（%+.1f%%）" % (len([v for v in OFFICIAL_COURSE.values() if v[0]]), tot, otot, (tot / otot - 1) * 100))
LONG = OFF.get("最長滑走")
if LONG:
    run = sum(c["model_len"] for c in rows if c["name"] in LONG["滑道"])
    print("%s 模型 %.0f m（官方最長滑走距離 %s m）" % ("＋".join(LONG["滑道"]), run, format(LONG["官方_m"], ",")))

# ---------- 纜車 ----------
lifts = []
print("\n纜車          官方斜長  模型斜長  差%   水平長  落差  支柱數")
for l in f["lifts"]:
    # 設定裡沒有這條、或只寫了一部分：名稱照 OSM、沒有官方長度、種類看 OSM 的座位數、塔高用預設（假設）
    v = OFFICIAL_LIFT.get(l["name"]) or OFFICIAL_LIFT.get(str(l["id"])) or {}
    nm = v.get("官方名稱") or l["name"] or "纜車%d" % l["id"]
    occ = str(l.get("occupancy"))
    kind = "gondola" if l.get("kind") == "gondola" else "ropeway" if l.get("kind") == "cable_car" else ("six" if occ in ("6", "8") else "quad" if occ == "4" else "triple" if occ == "3" else "single" if occ == "1" else "pair")
    o = (nm, v.get("中文") or nm, v.get("長_m"), v.get("種類") or kind, v.get("塔高假設_m") or TOWER_DEFAULT.get(l.get("kind"), 9.0))
    pts = np.array(l["pts"], float)
    if pts[0, 2] > pts[-1, 2]:
        pts = pts[::-1]                   # 一律山麓→山頂
    hgt = np.full(len(pts), o[4]); hgt[0] = hgt[-1] = float(CFG.get("車站鋼索高_m", 4.5))      # 車站鋼索高：沒寫＝4.5 m（假設）
    cab = pts.copy(); cab[:, 2] += hgt
    MINC = CFG.get("纜線最小離地_m")      # 有寫：兩根支柱之間的纜線離地不到這個數，就在最低的地方補一根支柱（假設；OSM 少畫支柱或地形凸起時用）
    added = 0
    SKIP = float(CFG.get("車站旁不補支柱_m", 0))      # 車站鋼索比「纜線最小離地_m」低的雪場要寫：離兩端車站這麼近的地方不檢查，不然支柱會補進站房裡
    while MINC and added < 40:
        worst = None
        for a in range(len(cab) - 1):
            t = np.linspace(0, 1, max(2, int(np.linalg.norm(cab[a + 1, :2] - cab[a, :2]) / 5)) + 1)[1:-1, None]
            q = cab[a][None] * (1 - t) + cab[a + 1][None] * t
            g = zat(q[:, 0], q[:, 1])
            if SKIP:
                near = (np.hypot(q[:, 0] - cab[0, 0], q[:, 1] - cab[0, 1]) < SKIP) | (np.hypot(q[:, 0] - cab[-1, 0], q[:, 1] - cab[-1, 1]) < SKIP)
                if near.all():
                    continue
                g = np.where(near, -1e9, g)      # 車站旁的點當成離地很高，不會被挑到
            k = int(np.argmin(q[:, 2] - g))
            if q[k, 2] - g[k] < MINC and (worst is None or q[k, 2] - g[k] < worst[0]):
                worst = (q[k, 2] - g[k], a, q[k, 0], q[k, 1], float(g[k]))
        if worst is None:
            break
        _, a, x, y, g = worst
        pts = np.insert(pts, a + 1, [x, y, g], axis=0); cab = np.insert(cab, a + 1, [x, y, g + o[4]], axis=0); added += 1
    if added:
        print("　%s：纜線離地不夠，補了 %d 根支柱（假設）" % (o[0], added))
    L = len3(cab)
    lifts.append({"osm_name": l["name"], "name": o[0], "zh": o[1], "official_len": o[2], "kind": o[3], "tower_h": o[4],
                  "model_len": round(L, 1), "pts": [[round(float(v), 2) for v in q] for q in pts],
                  "cable": [[round(float(v), 2) for v in q] for q in cab],
                  "base_z": round(float(pts[0, 2]), 1), "top_z": round(float(pts[-1, 2]), 1)})
    if o[2]:
        print("%-10s %8d %9.0f %+5.1f %8.0f %6.0f %5d" % (o[0], o[2], L, (L / o[2] - 1) * 100, len2(pts), pts[-1, 2] - pts[0, 2], len(pts) - 2))
    else:
        print("%-10s %8s %9.0f %5s %8.0f %6.0f %5d" % (o[0], "—", L, "—", len2(pts), pts[-1, 2] - pts[0, 2], len(pts) - 2))

# ---------- 開闊地遮罩 ----------
if not LC:
    V = photo.max(-1); S = (V - photo.min(-1)) / np.maximum(V, 1e-3)
    Vb = ndi.gaussian_filter(V, 4); Sb = ndi.gaussian_filter(S, 4)
def raster(draw_fn):
    im = Image.new("L", (tw, th), 0); draw_fn(ImageDraw.Draw(im)); return np.asarray(im) > 0
OPEN = CFG.get("開闊地判讀", {})
TH_OPEN = OPEN.get("亮度門檻", 0.52)                 # 雪場邊界內：比這個亮就算開闊地
TH_BASE = OPEN.get("基地區亮度門檻", 0.56)           # 基地區（邊界外）：門檻高一點
BASE_X = OPEN.get("基地區_X大於_m")                  # 基地區用 X 座標圈；沒寫＝沒有另外圈基地區
BASE_XLT = OPEN.get("基地區_X小於_m")                # 基地在西邊的雪場用這個
if f["boundary"]:
    bnd = raster(lambda d: d.polygon([P(q) for q in f["boundary"]["pts"]], fill=255))
    bnd = ndi.binary_dilation(bnd, iterations=30)
else:
    bnd = np.ones((th, tw), bool)                    # OSM 沒有雪場邊界：整個模型範圍都判讀
xs = XMIN + (np.arange(tw) + 0.5) * PXM
basezone = np.broadcast_to(xs[None, :] > BASE_X, (th, tw)) if BASE_X is not None else np.zeros((th, tw), bool)
if BASE_XLT is not None:
    basezone = basezone | np.broadcast_to(xs[None, :] < BASE_XLT, (th, tw))
for x0, y0, x1, y1 in OPEN.get("基地區_範圍", []):        # 基地不在哪一邊、是中間一塊的雪場：直接給方框（模型座標 x0, y0, x1, y1）
    basezone = basezone.copy()
    basezone[max(0, int((YMAX - y1) / PXM)):max(0, int((YMAX - y0) / PXM)), max(0, int((x0 - XMIN) / PXM)):max(0, int((x1 - XMIN) / PXM))] = True
def lines(d, items, w):
    for it in items:
        d.line([P(q) for q in it["pts"]], fill=255, width=w)
if LC:
    # 「地表分類」：ESA WorldCover 2021（10 m 一格，CC BY 4.0）。不是樹林的都當開闊地；10 m 的階梯邊先磨圓
    import 地表分類
    cls = 地表分類.load(R, m, tw, th)
    open_ = ndi.gaussian_filter((cls != 地表分類.TREE).astype(np.float32), 5.0 / PXM) > 0.5
    open_ = ndi.binary_opening(open_, iterations=3)
    open_ = ndi.binary_closing(open_, iterations=3)
elif OPEN.get("方法", "亮度") == "亮度":
    # 夏天拍的空照：草地比樹林亮
    open_ = (Vb > TH_OPEN) & bnd | (Vb > TH_BASE) & basezone
    open_ = ndi.binary_opening(open_, iterations=3)
    open_ = ndi.binary_closing(open_, iterations=3)
else:
    # 「低彩度」：秋天拍的空照，樹是橘黃色（彩度高）、草地偏灰褐（彩度低、紋理平），亮度分不出來
    g1 = ndi.gaussian_filter(V, 1.0)
    tex = np.sqrt(np.maximum(ndi.gaussian_filter(g1 * g1, 6) - ndi.gaussian_filter(g1, 6) ** 2, 0))
    cand = (Sb < OPEN.get("彩度上限", 0.23)) & (Vb > OPEN.get("亮度下限", 0.40)) & (tex < OPEN.get("紋理上限", 0.09))
    cand = ndi.binary_opening(cand, iterations=3)
    cand = ndi.binary_closing(cand, iterations=3)
    for x0, y0, x1, y1 in OPEN.get("不判讀區", []):          # 空照圖年份不同、顏色對不上的區塊：一律當樹林
        cand[max(0, int((YMAX - y1) / PXM)):max(0, int((YMAX - y0) / PXM)), max(0, int((x0 - XMIN) / PXM)):max(0, int((x1 - XMIN) / PXM))] = False
    inside = cand & bnd
    near_m = OPEN.get("只留連到滑道的_距離_m")              # 邊界內只留碰得到滑道／纜車的開闊地（濾掉樹林裡零星的黃葉）
    if near_m:
        cor = raster(lambda d: (lines(d, rows, int(2 * near_m)), lines(d, lifts, 30)))
        lab, n = ndi.label(inside)
        hit = np.unique(lab[cor & inside])
        inside = np.isin(lab, hit[hit > 0])
    hard_m = OPEN.get("只留離滑道_m")                        # 空照圖不可靠的雪場：離滑道中心線超過這個距離的一律當樹林
    if hard_m:
        thin = raster(lambda d: lines(d, rows, 2))
        inside &= ndi.distance_transform_edt(~thin) <= hard_m / PXM
    outside = cand & ~bnd & ~basezone
    out_min = OPEN.get("邊界外最小面積_m2")                  # 邊界外（農地、空地）：夠大塊才算開闊地；沒寫＝邊界外一律當樹林
    if out_min:
        lab, n = ndi.label(outside)
        sz = ndi.sum(outside, lab, np.arange(1, n + 1))
        outside = np.isin(lab, 1 + np.nonzero(sz >= out_min / PXM ** 2)[0])
    else:
        outside[:] = False
    open_ = inside | outside | cand & basezone
lab, n = ndi.label(open_)
sz = ndi.sum(open_, lab, np.arange(1, n + 1))
open_ = np.isin(lab, 1 + np.nonzero(sz >= 400)[0])                 # 小於 400 m² 的零星亮點當森林
# 滑道中心線一定是開闊地：預設 14 m 寬（樹下的窄連絡道）；空照圖判不出來的雪場（陰影、秋天）可以在設定寫每條的寬度（假設值）
PW = OPEN.get("滑道寬_m", {})
def piste_width(c):
    return int(PW.get(c["name"] + ("_支線" if c.get("sub") else ""), PW.get("支線" if c.get("sub") else "預設", 14)))
piste_line = raster(lambda d: lines(d, [c for c in rows if piste_width(c) == 14], 14))
for w in sorted({piste_width(c) for c in rows} - {14}):             # 比較寬的：先畫細線再往外長，邊緣才圓順
    thin = raster(lambda d: lines(d, [c for c in rows if piste_width(c) == w], 2))
    piste_line |= ndi.distance_transform_edt(~thin) <= w / 2.0 / PXM
open_ |= piste_line                                                  # 滑道中心線一定是開闊地（樹下的窄連絡道）
if SP_ and hasattr(SP_, "areas"):                                    # OSM 把整片雪面畫成一圈（面）的：圈起來的範圍整塊當開闊地
    polys = SP_.areas(f["pistes"], CFG)
    if polys:
        open_ |= raster(lambda d: [d.polygon([P(q) for q in pg], fill=255) for pg in polys])
        print("雪面範圍（OSM 畫成面的）%d 塊" % len(polys))
lift_line = raster(lambda d: lines(d, lifts, 16))
road_items = [r for r in f["roads"] if r["highway"] in ("secondary", "tertiary", "residential")]
road = raster(lambda d: lines(d, road_items, 8))
bld = raster(lambda d: [d.polygon([P(q) for q in b["pts"]], fill=255) for b in f["buildings"]])
if LC:
    paved = np.zeros((th, tw), bool)                                 # 地表分類圖分不出停車場鋪面
else:
    paved = (Sb < 0.07) & (Vb > 0.60) & basezone & ~bld
    paved = ndi.binary_opening(paved, iterations=3)
Image.fromarray((open_ * 255).astype(np.uint8)).save(os.path.join(BUILD, "遮罩_開闊地.png"))
print("\n開闊地 %.2f km²，鋪面 %.3f km²，範圍 %.2f km²" % (open_.sum() * PXM ** 2 / 1e6, paved.sum() * PXM ** 2 / 1e6, tw * th * PXM ** 2 / 1e6))

# ---------- 冬季貼圖 ----------
rng = np.random.default_rng(7)
soft = ndi.gaussian_filter(open_.astype(np.float32), 2.5)[..., None]
snow = np.array([247, 249, 253], np.float32); floor = np.array([150, 165, 188], np.float32)
tex = floor * (1 - soft) + snow * soft
pv = ndi.gaussian_filter(paved.astype(np.float32), 1.5)[..., None]
tex = tex * (1 - pv) + np.array([201, 205, 212], np.float32) * pv       # 停車場：壓實的雪
rd = ndi.gaussian_filter(road.astype(np.float32), 1.2)[..., None]
tex = tex * (1 - rd) + np.array([118, 124, 136], np.float32) * rd        # 車道：除過雪的路面
tex += rng.normal(0, 1.6, (th, tw, 1)).astype(np.float32)
Image.fromarray(np.clip(tex, 0, 255).astype(np.uint8)).save(os.path.join(BUILD, "冬季貼圖.png"))

# ---------- 樹 ----------
SP = 9.0
notree = ndi.binary_dilation(open_, iterations=3) | ndi.binary_dilation(bld, iterations=6) | lift_line | ndi.binary_dilation(road, iterations=2) | paved
gx = np.arange(XMIN + 8, XMAX - 8, SP); gy = np.arange(YMIN + 8, YMAX - 8, SP)
TX, TY = np.meshgrid(gx, gy)
TX = TX + rng.uniform(-3.6, 3.6, TX.shape); TY = TY + rng.uniform(-3.6, 3.6, TY.shape)
j = np.clip(((TX - XMIN) / PXM).astype(int), 0, tw - 1); i = np.clip(((YMAX - TY) / PXM).astype(int), 0, th - 1)
keep = ~notree[i, j]
tx = TX[keep]; ty = TY[keep]; tz = zat(tx, ty)
TREE_Z = CFG.get("樹", {}).get("變矮起點標高_m", 1e9)                    # 沒寫＝樹不隨標高變矮
fac = np.clip(1.0 - (tz - TREE_Z) / 200 * 0.45, 0.55, 1.0)                # 越高樹越矮（假設）
hh = rng.uniform(10, 17, tx.shape) * fac
rr = hh * rng.uniform(0.24, 0.32, tx.shape)
trees = np.column_stack([tx, ty, tz, hh, rr, rng.uniform(0, 1, tx.shape)]).astype(np.float32)
np.save(os.path.join(BUILD, "trees.npy"), trees)
print("樹 %d 棵" % len(trees))

out = {"courses": rows, "lifts": lifts,
       "buildings": [{"id": b["id"], "name": b["name"], "pts": b["pts"]} for b in f["buildings"]],
       "roads": [{"highway": r["highway"], "name": r["name"], "pts": r["pts"]} for r in road_items],
       "peaks": f["peaks"], "boundary": f["boundary"]["pts"] if f["boundary"] else None}
json.dump(out, open(os.path.join(BUILD, "圖徵.json"), "w"), ensure_ascii=False)
json.dump({"courses": [{k: c[k] for k in c if k != "pts"} for c in rows],
           "lifts": [{k: l[k] for k in l if k not in ("pts", "cable")} for l in lifts]},
          open(os.path.join(BUILD, "規格比對.json"), "w"), ensure_ascii=False, indent=1)

# 檢查圖
chk = Image.fromarray(np.clip(tex, 0, 255).astype(np.uint8)).convert("RGB")
d = ImageDraw.Draw(chk)
for k in range(0, len(trees), 1):
    x, y = P(trees[k]); d.point((x, y), fill=(40, 70, 60))
chk.resize((tw // 2, th // 2), Image.LANCZOS).save(os.path.join(BUILD, "檢查_冬季貼圖.png"))
print("完成")
