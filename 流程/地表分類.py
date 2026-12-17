# 地表分類（哪裡是樹林、哪裡是草坡）：ESA WorldCover 2021 v200，10 m 一格，全球都有，CC BY 4.0 可以公開。
# 給「空照不能公開」的雪場用（合歡山：國土測繪中心的正射影像只能即時連用，不能存下來再發布）。
# 用法：python3 -I 流程/地表分類.py <雪場名稱>      下載這座雪場範圍的那一小塊 → 雪場/<名稱>/data/landcover/
# 03 在設定寫 "開闊地判讀": {"方法": "地表分類"} 時會呼叫這裡的 load()。
# 出處要寫：© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium
import sys, os
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, math, struct, zlib, urllib.request
import numpy as np
from PIL import Image

URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_%s_Map.tif"
CREDIT = "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium"
CLASSES = {10: "樹林", 20: "灌叢", 30: "草地", 40: "農地", 50: "建成地", 60: "裸地", 70: "雪冰", 80: "水", 90: "溼地", 95: "紅樹林", 100: "苔蘚地衣"}
TREE = 10


def _range(url, a, b):
    rq = urllib.request.Request(url, headers={"Range": "bytes=%d-%d" % (a, b - 1), "User-Agent": "all-you-can-run/1.0"})
    with urllib.request.urlopen(rq, timeout=120) as r:
        return r.read()


def _window(url, lat_s, lat_n, lon_w, lon_e):
    """只抓蓋到範圍的那幾塊瓦片（檔案是 COG：一般 TIFF、每塊 1024×1024、deflate 壓縮、8 位元）。回傳 (陣列, 西, 北, 每格度數)。"""
    h = _range(url, 0, 65536)
    if h[:2] != b"II" or struct.unpack("<H", h[2:4])[0] != 42:
        raise SystemExit("檔案格式不是預期的 TIFF（小端、一般版）")
    off = struct.unpack("<I", h[4:8])[0]
    n = struct.unpack("<H", h[off:off + 2])[0]
    tags = {}
    for k in range(n):
        e = h[off + 2 + k * 12:off + 14 + k * 12]
        tag, typ, cnt = struct.unpack("<HHI", e[:8])
        tags[tag] = (typ, cnt, e[8:12])
    def short(t):
        typ, cnt, v = tags[t]
        return struct.unpack("<H" if typ == 3 else "<I", v[:2 if typ == 3 else 4])[0]
    def arr(t, fmt, size):
        typ, cnt, v = tags[t]
        p = struct.unpack("<I", v)[0]
        raw = h[p:p + cnt * size] if p + cnt * size <= len(h) else _range(url, p, p + cnt * size)
        return struct.unpack("<%d%s" % (cnt, fmt), raw)
    W, Hh, TW, TH = short(256), short(257), short(322), short(323)
    if short(259) != 8 or short(258) != 8 or (317 in tags and short(317) != 1):
        raise SystemExit("壓縮方式不是預期的 deflate／8 位元")
    sx, sy, _ = arr(33550, "d", 8)
    tp = arr(33922, "d", 8)
    west, north = tp[3], tp[4]
    offs = arr(324, "I", 4); cnts = arr(325, "I", 4)
    c0 = int(math.floor((lon_w - west) / sx)); c1 = int(math.ceil((lon_e - west) / sx))
    r0 = int(math.floor((north - lat_n) / sy)); r1 = int(math.ceil((north - lat_s) / sy))
    c0, r0 = max(0, c0), max(0, r0); c1, r1 = min(W, c1), min(Hh, r1)
    out = np.zeros((r1 - r0, c1 - c0), np.uint8)
    across = (W + TW - 1) // TW
    for tr in range(r0 // TH, (r1 - 1) // TH + 1):
        for tc in range(c0 // TW, (c1 - 1) // TW + 1):
            i = tr * across + tc
            raw = zlib.decompress(_range(url, offs[i], offs[i] + cnts[i]))
            t = np.frombuffer(raw, np.uint8).reshape(TH, TW)
            ya, yb = max(r0, tr * TH), min(r1, (tr + 1) * TH)
            xa, xb = max(c0, tc * TW), min(c1, (tc + 1) * TW)
            out[ya - r0:yb - r0, xa - c0:xb - c0] = t[ya - tr * TH:yb - tr * TH, xa - tc * TW:xb - tc * TW]
    return out, west + c0 * sx, north - r0 * sy, sx


def path(R):
    return os.path.join(R.dir, "data", "landcover")


def download(R):
    b = R.cfg["範圍"]
    pad = 0.002                                           # 四邊多抓一點（約 200 m），邊緣才不會缺
    s, n_, w, e = b["南"] - pad, b["北"] + pad, b["西"] - pad, b["東"] + pad
    tile = "%s%02d%s%03d" % ("N" if s >= 0 else "S", abs(int(math.floor(s / 3.0)) * 3), "E" if w >= 0 else "W", abs(int(math.floor(w / 3.0)) * 3))
    url = URL % tile
    a, west, north, step = _window(url, s, n_, w, e)
    os.makedirs(path(R), exist_ok=True)
    Image.fromarray(a).save(os.path.join(path(R), "worldcover_2021.png"))
    json.dump({"來源": url, "出處": CREDIT, "授權": "CC BY 4.0", "西": west, "北": north, "每格_度": step,
               "寬": int(a.shape[1]), "高": int(a.shape[0]), "分類": {str(k): v for k, v in CLASSES.items()}},
              open(os.path.join(path(R), "worldcover_2021.json"), "w"), ensure_ascii=False, indent=1)
    v, c = np.unique(a, return_counts=True)
    print("地表分類 %d×%d 格：%s" % (a.shape[1], a.shape[0], "、".join("%s %.0f%%" % (CLASSES.get(int(k), str(k)), 100.0 * n / a.size) for k, n in zip(v, c))))


def load(R, m, tw, th):
    """回傳和貼圖同大小（tw×th，一格 PXM 公尺）的分類圖：每一格是 WorldCover 的類別代號。"""
    j = json.load(open(os.path.join(path(R), "worldcover_2021.json")))
    a = np.asarray(Image.open(os.path.join(path(R), "worldcover_2021.png")))
    x = m["XMIN"] + (np.arange(tw) + 0.5) * m["PXM"]; y = m["YMAX"] - (np.arange(th) + 0.5) * m["PXM"]
    lon = m["LON0"] + x / m["MLON"]; lat = m["LAT0"] + y / m["MLAT"]
    ci = np.clip(((lon - j["西"]) / j["每格_度"]).astype(int), 0, a.shape[1] - 1)
    ri = np.clip(((j["北"] - lat) / j["每格_度"]).astype(int), 0, a.shape[0] - 1)
    return a[ri[:, None], ci[None, :]]


if __name__ == "__main__":
    import resort
    download(resort.arg())
