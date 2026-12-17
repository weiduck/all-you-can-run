# 把下載的瓦片和 OSM 資料整理成 Blender 讀的中間檔
# 用法：python3 -I 流程/02_整理資料.py <雪場名稱>
# 讀 雪場/<雪場名稱>/data/，寫到 雪場/<雪場名稱>/build/。
# （-I：讀的是網路下載的檔，不讓 Python 從資料夾載入模組；numpy、PIL 和共用模組的位置在下面手動加）
import sys, os
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, math, glob
import resort
import numpy as np
from PIL import Image, ImageDraw, ImageFont

R = resort.arg()
DATA, BUILD = R.data, R.build
os.makedirs(BUILD, exist_ok=True)
S, N, W, E = R.bbox()
LAT0, LON0 = (S + N) / 2, (W + E) / 2
p = math.radians(LAT0)
MLAT = 111132.92 - 559.82 * math.cos(2 * p) + 1.175 * math.cos(4 * p)     # 每度緯度幾公尺
MLON = 111412.84 * math.cos(p) - 93.5 * math.cos(3 * p) + 0.118 * math.cos(5 * p)
XMIN, XMAX = (W - LON0) * MLON, (E - LON0) * MLON
YMIN, YMAX = (S - LAT0) * MLAT, (N - LAT0) * MLAT
STEP = 5.0          # 地形網格間距（公尺）
PXM = 1.0           # 空照貼圖每像素幾公尺

def ll2xy(lat, lon):
    return (lon - LON0) * MLON, (lat - LAT0) * MLAT

def xy2ll(x, y):
    return LAT0 + y / MLAT, LON0 + x / MLON

def ll2pix(lat, lon, z):
    n = 256 * 2 ** z
    px = (lon + 180) / 360 * n
    py = (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * n
    return px, py

def tiles(folder, ext):
    out = {}
    for f in glob.glob(os.path.join(folder, "*." + ext)):
        z, x, y = os.path.basename(f).split(".")[0].split("_")
        out[(int(x), int(y))] = f
    xs = sorted({k[0] for k in out}); ys = sorted({k[1] for k in out})
    return out, xs, ys, int(z)

def bilinear(arr, fx, fy):
    h, w = arr.shape[:2]
    fx = np.clip(fx, 0, w - 1.001); fy = np.clip(fy, 0, h - 1.001)
    x0 = np.floor(fx).astype(int); y0 = np.floor(fy).astype(int)
    tx = fx - x0; ty = fy - y0
    if arr.ndim == 3:
        tx = tx[..., None]; ty = ty[..., None]
    a = arr[y0, x0]; b = arr[y0, x0 + 1]; c = arr[y0 + 1, x0]; d = arr[y0 + 1, x0 + 1]
    return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty

# ---------- 1. 高程 ----------
tl, xs, ys, z = tiles(os.path.join(DATA, "dem", "dem10"), "txt")
dem = np.full((len(ys) * 256, len(xs) * 256), np.nan, dtype=np.float64)
for (tx, ty), f in tl.items():
    rows = []
    with open(f, encoding="ascii", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append([float(v) if v != "e" else np.nan for v in line.split(",")])
    a = np.array(rows)
    assert a.shape == (256, 256), (f, a.shape)
    dem[(ty - ys[0]) * 256:(ty - ys[0] + 1) * 256, (tx - xs[0]) * 256:(tx - xs[0] + 1) * 256] = a
print("高程拼圖", dem.shape, "無資料格數", int(np.isnan(dem).sum()), "範圍 %.1f–%.1f m" % (np.nanmin(dem), np.nanmax(dem)))
nx = int(round((XMAX - XMIN) / STEP)) + 1
ny = int(round((YMAX - YMIN) / STEP)) + 1
gx = XMIN + np.arange(nx) * STEP
gy = YMIN + np.arange(ny) * STEP
GX, GY = np.meshgrid(gx, gy)
LAT, LON = xy2ll(GX, GY)
px, py = ll2pix(LAT, LON, z)
H = bilinear(dem, px - xs[0] * 256 - 0.5, py - ys[0] * 256 - 0.5).astype(np.float32)   # H[j,i]：j 往北、i 往東
assert not np.isnan(H).any()
np.save(os.path.join(BUILD, "height.npy"), H)
print("地形網格", H.shape, "高度 %.1f–%.1f m" % (H.min(), H.max()))

def zat(x, y):
    fx = (np.asarray(x, dtype=float) - XMIN) / STEP; fy = (np.asarray(y, dtype=float) - YMIN) / STEP
    return bilinear(H, fx, fy)

# ---------- 2. 空照圖 ----------
tl, xs2, ys2, z2 = tiles(os.path.join(DATA, "photo", "photo17"), "jpg")
mos = np.zeros((len(ys2) * 256, len(xs2) * 256, 3), dtype=np.float32)
for (tx, ty), f in tl.items():
    im = np.asarray(Image.open(f).convert("RGB"), dtype=np.float32)
    mos[(ty - ys2[0]) * 256:(ty - ys2[0] + 1) * 256, (tx - xs2[0]) * 256:(tx - xs2[0] + 1) * 256] = im
tw = int(round((XMAX - XMIN) / PXM)); th = int(round((YMAX - YMIN) / PXM))
tx_ = XMIN + (np.arange(tw) + 0.5) * PXM
ty_ = YMAX - (np.arange(th) + 0.5) * PXM          # 影像第 0 列在北邊
TX, TY = np.meshgrid(tx_, ty_)
LAT, LON = xy2ll(TX, TY)
px, py = ll2pix(LAT, LON, z2)
photo = bilinear(mos, px - xs2[0] * 256 - 0.5, py - ys2[0] * 256 - 0.5)
photo = np.clip(photo, 0, 255).astype(np.uint8)
Image.fromarray(photo).save(os.path.join(BUILD, "空照圖.png"))
print("空照貼圖", photo.shape)

# ---------- 3. OSM 圖徵 ----------
osm = json.load(open(os.path.join(DATA, "osm", "overpass.json"), encoding="utf-8"))
feats = {"lifts": [], "pistes": [], "buildings": [], "roads": [], "pylons": [], "stations": [], "peaks": [], "boundary": None}
BND_ID = R.cfg.get("OSM雪場邊界")          # 範圍裡不只一座雪場時，寫這座的邊界 way id；沒寫＝照舊（用最後讀到的那個）
ONLY = R.cfg.get("OSM只留這座雪場")        # {"容許_m", "排除": [way id], "保留": [way id]}；沒寫＝範圍裡的纜車滑道全收
LIFT_KINDS = tuple(R.cfg.get("OSM纜車種類", ["gondola", "chair_lift"]))   # 要收哪幾種 aerialway；有往復式大車廂（cable_car）的雪場自己加
def line(e):
    pts = [ll2xy(g["lat"], g["lon"]) for g in e["geometry"]]
    zs = zat([q[0] for q in pts], [q[1] for q in pts])
    return [[round(q[0], 2), round(q[1], 2), round(float(zz), 2)] for q, zz in zip(pts, zs)]
for e in osm["elements"]:
    t = e.get("tags", {})
    if e["type"] == "node":
        x, y = ll2xy(e["lat"], e["lon"])
        inside = XMIN < x < XMAX and YMIN < y < YMAX
        rec = {"id": e["id"], "name": t.get("name"), "xyz": [round(x, 2), round(y, 2), round(float(zat(x, y)), 2) if inside else None]}
        if t.get("aerialway") == "pylon":
            feats["pylons"].append(rec)
        elif t.get("aerialway") == "station":
            feats["stations"].append(rec)
        elif t.get("natural") == "peak" and inside:
            rec["ele"] = t.get("ele"); feats["peaks"].append(rec)
        continue
    if e["type"] != "way":
        continue
    rec = {"id": e["id"], "name": t.get("name"), "pts": line(e), "nodes": e.get("nodes")}
    if t.get("aerialway") in LIFT_KINDS:
        rec["kind"] = t["aerialway"]; rec["occupancy"] = t.get("aerialway:occupancy"); feats["lifts"].append(rec)
    elif "piste:type" in t:
        rec["difficulty"] = t.get("piste:difficulty"); feats["pistes"].append(rec)
    elif "building" in t:
        feats["buildings"].append(rec)
    elif "highway" in t:
        rec["highway"] = t["highway"]; feats["roads"].append(rec)
    elif t.get("landuse") == "winter_sports":
        if BND_ID is None or e["id"] == BND_ID:
            feats["boundary"] = rec
# 範圍裡混著隔壁雪場：只留大半落在這座雪場邊界內（含容許距離）的纜車、滑道、車站、支柱
if ONLY and feats["boundary"]:
    poly = np.array([q[:2] for q in feats["boundary"]["pts"]], float)
    if not np.allclose(poly[0], poly[-1]):
        poly = np.vstack([poly, poly[:1]])
    TOL = float(ONLY.get("容許_m", 60))
    DROP = set(ONLY.get("排除", [])); KEEP = set(ONLY.get("保留", []))
    def near(pts):
        q = np.array([v[:2] for v in pts], float)
        a_, b_ = poly[:-1], poly[1:]
        X = q[:, 0][:, None]; Y = q[:, 1][:, None]
        cross = (a_[:, 1] > Y) != (b_[:, 1] > Y)
        xi = (b_[:, 0] - a_[:, 0]) * (Y - a_[:, 1]) / np.where(b_[:, 1] != a_[:, 1], b_[:, 1] - a_[:, 1], 1e-12) + a_[:, 0]
        inside = (cross & (X < xi)).sum(1) % 2 == 1
        ab = b_ - a_
        tt = np.clip(((q[:, None, :] - a_) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-9), 0, 1)
        dist = np.linalg.norm(q[:, None, :] - (a_ + tt[..., None] * ab), axis=-1).min(1)
        return inside | (dist <= TOL)
    def mine(r):
        if r["id"] in DROP:
            return False
        return r["id"] in KEEP or near(r["pts"]).mean() >= 0.5
    for k in ("lifts", "pistes"):
        gone = [r for r in feats[k] if not mine(r)]
        feats[k] = [r for r in feats[k] if mine(r)]
        print("只留這座雪場：%s 留 %d、拿掉 %d %s" % (k, len(feats[k]), len(gone), [(r["id"], r["name"]) for r in gone]))
    for k in ("stations", "pylons"):
        feats[k] = [r for r in feats[k] if r["xyz"][2] is not None and near([r["xyz"]])[0]]
meta = {"LAT0": LAT0, "LON0": LON0, "MLAT": MLAT, "MLON": MLON, "XMIN": XMIN, "XMAX": XMAX, "YMIN": YMIN, "YMAX": YMAX,
        "STEP": STEP, "nx": nx, "ny": ny, "PXM": PXM, "tex_w": tw, "tex_h": th, "bbox": [S, N, W, E],
        "zmin": float(H.min()), "zmax": float(H.max())}
json.dump(meta, open(os.path.join(BUILD, "meta.json"), "w"), ensure_ascii=False, indent=1)
json.dump(feats, open(os.path.join(BUILD, "osm_圖徵.json"), "w"), ensure_ascii=False)
for k, v in feats.items():
    print(k, len(v) if isinstance(v, list) else ("有" if v else "無"))

# ---------- 4. 檢查用疊圖 ----------
SC = 0.5
SHOW_ID = bool(R.cfg.get("檢查圖標way編號"))      # 整理滑道時把 OSM way id 也標在檢查圖上
im = Image.fromarray(photo).resize((int(tw * SC), int(th * SC)), Image.LANCZOS)
dr = ImageDraw.Draw(im)
try:
    font = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", 16)
except Exception:
    font = ImageFont.load_default()
def P(q):
    return ((q[0] - XMIN) / PXM * SC, (YMAX - q[1]) / PXM * SC)
col = {"easy": (60, 255, 60), "intermediate": (60, 160, 255), "advanced": (20, 20, 20), None: (255, 255, 0)}
for r in feats["roads"]:
    dr.line([P(q) for q in r["pts"]], fill=(255, 150, 0), width=1)
for r in feats["pistes"]:
    dr.line([P(q) for q in r["pts"]], fill=col.get(r["difficulty"], (255, 255, 0)), width=3)
    m = r["pts"][len(r["pts"]) // 2]
    dr.text(P(m), ("%s" % (r["name"])) if not SHOW_ID else "%s %d" % (r["name"] or "", r["id"]), fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
for r in feats["lifts"]:
    dr.line([P(q) for q in r["pts"]], fill=(255, 0, 0), width=2)
    dr.text(P(r["pts"][-1]), r["name"] or "", fill=(255, 220, 220), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
for r in feats["buildings"]:
    dr.polygon([P(q) for q in r["pts"]], outline=(255, 0, 255))
if feats["boundary"]:
    dr.line([P(q) for q in feats["boundary"]["pts"]], fill=(255, 255, 0), width=1)
for r in feats["pylons"]:
    x, y = P(r["xyz"]); dr.ellipse([x - 2, y - 2, x + 2, y + 2], outline=(255, 255, 255))
im.save(os.path.join(BUILD, "檢查_疊圖.png"))
print("完成")
