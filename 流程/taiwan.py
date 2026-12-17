# -*- coding: utf-8 -*-
"""台灣的地形和空照（01_下載地形.py 在「地形來源」是「台灣內政部」時呼叫 download(R)）。

1. 高程：內政部 20 m 網格數值地形模型（政府資料開放平臺 資料集 35430，分幅 .grd，TWD97 二度分帶座標）
   → 轉成和日本國土地理院高程瓦片一樣的文字瓦片（256×256、逗號分隔、沒資料寫 e），放 data/dem/dem10/。
   原始資料只有 20 m 一格，瓦片是用三次內插補出來的，細節不會比 20 m 更細。
2. 空照：國土測繪中心 WMTS 正射影像，放 data/photo/photo17/。
3. 參考圖層（選用）：放 data/ref/<圖層>/，只拿來判讀，不當成品素材。
注意：國土測繪中心的圖只能即時連用，不能存下來再公開（它的常見問題有寫）。下載的瓦片只在本機對位；
要公開的成品（貼圖、樹、網頁）不要從空照算：設定寫 "開闊地判讀": {"方法": "地表分類"}，改讀 流程/地表分類.py 的公開資料。
之後 02 以後的流程不用改。

設定.json 要寫：
 "地形來源": "台灣內政部",
 "台灣圖資": {"DTM壓縮檔": [網址…], "高程瓦片層級": 15, "正射影像圖層": "PHOTO2", "正射影像層級": 17, "參考圖層": [[圖層名, 層級]]}
DTM 壓縮檔一個縣市約 60 MB：下載到 data/dem/來源/，把蓋到範圍的圖幅解出來之後就刪掉壓縮檔。
"""
import io, math, os, sys, time, urllib.parse, urllib.request, zipfile
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
import numpy as np
from scipy import ndimage as ndi

UA = {"User-Agent": "terrain-model-script/1.0"}
NLSC = "https://wmts.nlsc.gov.tw/wmts/{layer}/default/GoogleMapsCompatible/{z}/{y}/{x}"     # 注意：先 y 再 x


def tm2(lat, lon):
    """經緯度（度）→ TWD97 二度分帶（中央經線 121°E、尺度 0.9999、東偏 250,000 m、GRS80）。可以吃陣列。"""
    a = 6378137.0; f = 1 / 298.257222101; k0 = 0.9999; lon0 = math.radians(121.0); fe = 250000.0
    e2 = f * (2 - f); ep2 = e2 / (1 - e2)
    phi = np.radians(np.asarray(lat, float)); lam = np.radians(np.asarray(lon, float))
    Nn = a / np.sqrt(1 - e2 * np.sin(phi) ** 2)
    T = np.tan(phi) ** 2; C = ep2 * np.cos(phi) ** 2; A = (lam - lon0) * np.cos(phi)
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * np.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * np.sin(4 * phi) - (35 * e2 ** 3 / 3072) * np.sin(6 * phi))
    x = fe + k0 * Nn * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120)
    y = k0 * (M + Nn * np.tan(phi) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720))
    return x, y


def tile_xy(lat, lon, z):
    n = 2 ** z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def pix2ll(px, py, z):
    n = 256.0 * 2 ** z
    lon = px / n * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * py / n))))
    return lat, lon


def fetch(url, path, timeout=60):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True
    try:
        req = urllib.request.Request(urllib.parse.quote(url, safe=":/?=&%"), headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        with open(path, "wb") as fh:
            fh.write(data)
        return True
    except Exception as ex:
        print("  失敗", url, ex)
        return False


def _zip_name(info):
    try:
        return info.filename.encode("cp437").decode("big5")          # 壓縮檔裡的檔名是 Big5
    except Exception:
        return info.filename


def sheets(R, tw, need):
    """把蓋到 need（TWD97 的 xmin, ymin, xmax, ymax）的圖幅解到 data/dem/來源/分幅/，回傳 .grd 路徑。"""
    src = os.path.join(R.data, "dem", "來源"); out = os.path.join(src, "分幅")
    os.makedirs(out, exist_ok=True)
    have = sorted(os.path.join(out, n) for n in os.listdir(out) if n.endswith(".grd"))
    if have:
        print("DTM 圖幅已經解好 %d 張，不重抓" % len(have))
        return have
    for k, url in enumerate(tw["DTM壓縮檔"]):
        zp = os.path.join(src, "dtm_%d.zip" % k)
        if not fetch(url, zp, timeout=600):
            sys.exit("DTM 壓縮檔抓不到：%s" % url)
        z = zipfile.ZipFile(zp)
        for info in z.infolist():
            nm = _zip_name(info)
            if not nm.lower().endswith(".hdr"):
                continue
            t = z.read(info).decode("big5", "replace").splitlines()
            try:
                xmin, ymin, xmax, ymax = (float(t[i]) for i in (11, 12, 13, 14))
            except Exception:
                continue
            if xmax < need[0] or xmin > need[2] or ymax < need[1] or ymin > need[3]:
                continue
            base = os.path.basename(nm)[:-4]
            grd = [i for i in z.infolist() if _zip_name(i).lower().endswith(base.lower() + ".grd")]
            if not grd:
                continue
            for i, ext in ((info, ".hdr"), (grd[0], ".grd")):
                with open(os.path.join(out, "%d_%s%s" % (k, base, ext)), "wb") as fh:
                    fh.write(z.read(i))
            print("  解出", base, "（壓縮檔 %d）" % k)
        z.close()
        os.remove(zp)                                               # 壓縮檔很大，解完就刪
    return sorted(os.path.join(out, n) for n in os.listdir(out) if n.endswith(".grd"))


def download(R):
    tw = R.cfg.get("台灣圖資") or sys.exit("設定.json 沒有寫「台灣圖資」。")
    S, N, W, E = R.bbox()
    ZD = int(tw.get("高程瓦片層級", 15))
    # ---------- 1. 高程 ----------
    x0, y0 = tile_xy(N, W, ZD); x1, y1 = tile_xy(S, E, ZD)
    txs = range(int(x0), int(x1) + 1); tys = range(int(y0), int(y1) + 1)
    d = os.path.join(R.data, "dem", "dem10"); os.makedirs(d, exist_ok=True)
    if all(os.path.exists(os.path.join(d, "%d_%d_%d.txt" % (ZD, x, y))) for x in txs for y in tys):
        print("高程瓦片已經有了，不重做")
    else:
        la, lo = pix2ll(np.array([txs[0] * 256.0, (txs[-1] + 1) * 256.0]), np.array([(tys[-1] + 1) * 256.0, tys[0] * 256.0]), ZD)
        ex, ey = tm2(np.array([la[0], la[0], la[1], la[1]]), np.array([lo[0], lo[1], lo[0], lo[1]]))
        need = (ex.min() - 100, ey.min() - 100, ex.max() + 100, ey.max() + 100)
        pts = np.vstack([np.loadtxt(p) for p in sheets(R, tw, need)])
        pts = pts[(pts[:, 2] > -500) & (pts[:, 2] < 4500)]                      # 把無資料的代碼（很大的負數）濾掉
        CELL = 20.0
        assert np.allclose(pts[:, :2] % CELL, 0), "DTM 不是落在 20 m 整數格上"
        E0, N0 = pts[:, 0].min(), pts[:, 1].min()
        ii = np.round((pts[:, 0] - E0) / CELL).astype(int); jj = np.round((pts[:, 1] - N0) / CELL).astype(int)
        sm = np.zeros((jj.max() + 1, ii.max() + 1)); cnt = np.zeros_like(sm)
        np.add.at(sm, (jj, ii), pts[:, 2]); np.add.at(cnt, (jj, ii), 1)        # 兩個縣市的同一張圖幅會重複：取平均
        grid = np.where(cnt > 0, sm / np.maximum(cnt, 1), np.nan)
        valid = cnt > 0
        print("DTM %d 點，格網 %s，高度 %.1f–%.1f m，空格 %d" % (len(pts), grid.shape, np.nanmin(grid), np.nanmax(grid), int((~valid).sum())))
        idx = ndi.distance_transform_edt(~valid, return_distances=False, return_indices=True)   # 空格先用最近的值補，才能做三次內插
        filled = grid[tuple(idx)]
        for tx in txs:
            for ty in tys:
                PX, PY = np.meshgrid(tx * 256 + np.arange(256) + 0.5, ty * 256 + np.arange(256) + 0.5)
                lat, lon = pix2ll(PX, PY, ZD)
                e, n = tm2(lat, lon)
                fi = (e - E0) / CELL; fj = (n - N0) / CELL
                h = ndi.map_coordinates(filled, [fj, fi], order=3, mode="nearest")
                ok = ndi.map_coordinates(valid.astype(float), [fj, fi], order=1, mode="constant", cval=0.0) > 0.999
                with open(os.path.join(d, "%d_%d_%d.txt" % (ZD, tx, ty)), "w", encoding="ascii") as fh:
                    for r in range(256):
                        fh.write(",".join(("%.2f" % h[r, c]) if ok[r, c] else "e" for c in range(256)) + "\n")
        print("dem10 z", ZD, "x", txs[0], txs[-1], "y", tys[0], tys[-1], "已轉好 %d 張" % (len(txs) * len(tys)))
    # ---------- 2. 空照、參考圖層 ----------
    jobs = [("photo17", "photo", tw.get("正射影像圖層", "PHOTO2"), int(tw.get("正射影像層級", 17)))]
    jobs += [(ly, "ref", ly, int(z)) for ly, z in tw.get("參考圖層", [])]
    for name, sub, layer, z in jobs:
        x0, y0 = tile_xy(N, W, z); x1, y1 = tile_xy(S, E, z)
        dd = os.path.join(R.data, sub, name); os.makedirs(dd, exist_ok=True)
        ok = bad = 0
        for x in range(int(x0), int(x1) + 1):
            for y in range(int(y0), int(y1) + 1):
                p = os.path.join(dd, "%d_%d_%d.jpg" % (z, x, y))
                new = not os.path.exists(p)
                if fetch(NLSC.format(layer=layer, z=z, x=x, y=y), p):
                    ok += 1
                else:
                    bad += 1
                if new:
                    time.sleep(0.05)
        print(name, layer, "z", z, "成功", ok, "失敗", bad)
        if bad and sub == "photo":
            sys.exit("空照圖有缺，晚點再跑一次。")
