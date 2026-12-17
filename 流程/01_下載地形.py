# 下載一座雪場的原始資料：高程瓦片、空照圖瓦片，和 OpenStreetMap 的滑道／纜車／建築
# 日本＝國土地理院（GSI）；台灣＝內政部 20 m 數值地形＋國土測繪中心正射影像（設定.json「地形來源」寫「台灣內政部」，細節在 流程/taiwan.py）
# 用法：python3 流程/01_下載地形.py <雪場名稱>
# 範圍寫在 雪場/<雪場名稱>/設定.json 的「範圍」「OSM範圍」；下載到 雪場/<雪場名稱>/data/。已經有的檔不會重抓。
# 日本、台灣以外的雪場要另外寫下載方式。
import json, math, os, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resort
R = resort.arg()
SOURCE = R.cfg.get("地形來源", "日本國土地理院")
if SOURCE not in ("日本國土地理院", "台灣內政部"):
    sys.exit("這支腳本只會抓日本國土地理院和台灣內政部的圖資；「%s」的地形來源是「%s」，要另外寫下載方式。" % (R.name, SOURCE))
OUT = R.data
S, N, W, E = R.bbox()                                # 模型範圍（度）

def tile(lat, lon, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y

def fetch(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True
    req = urllib.request.Request(url, headers={"User-Agent": "terrain-model-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
        return True
    except Exception as ex:
        print("  失敗", url, ex)
        return False

jobs = [
    # dem5a／dem5b（5 m 雷射高程）2026-12-15 試過，這一帶整片 404，沒有資料，所以只用 10 m 的 dem
    ("dem10", 14, "https://cyberjapandata.gsi.go.jp/xyz/dem/{z}/{x}/{y}.txt", "txt", "dem"),
    ("photo", 16, "https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg", "jpg", "photo"),
    ("photo17", 17, "https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg", "jpg", "photo"),
    ("std", 16, "https://cyberjapandata.gsi.go.jp/xyz/std/{z}/{x}/{y}.png", "png", "ref"),
]
if SOURCE == "台灣內政部":          # 台灣：內政部 20 m 數值地形＋國土測繪中心正射影像，轉成同樣的瓦片格式（流程/taiwan.py）
    import taiwan
    taiwan.download(R)
    jobs = []
for name, z, tpl, ext, sub in jobs:
    x0, y0 = tile(N, W, z)
    x1, y1 = tile(S, E, z)
    d = os.path.join(OUT, sub, name)
    os.makedirs(d, exist_ok=True)
    ok = bad = 0
    for x in range(int(x0), int(x1) + 1):
        for y in range(int(y0), int(y1) + 1):
            p = os.path.join(d, f"{z}_{x}_{y}.{ext}")
            if fetch(tpl.format(z=z, x=x, y=y), p):
                ok += 1
            else:
                bad += 1
            time.sleep(0.05)
    print(name, "z", z, "x", int(x0), int(x1), "y", int(y0), int(y1), "成功", ok, "失敗", bad)

# ---------- OpenStreetMap（Overpass） ----------
def box(key, default):
    b = R.cfg.get(key) or default
    return "(%s,%s,%s,%s)" % (b["南"], b["西"], b["北"], b["東"])
model = R.cfg["範圍"]
wide = box("OSM範圍", model)                         # 滑道、纜車、山頂：範圍抓大一點，免得被模型邊界切掉
bld = box("OSM建築範圍", model)
road = box("OSM道路範圍", model)
QUERY = ('[out:json][timeout:60];(way["aerialway"]%s;way["piste:type"]%s;relation["piste:type"]%s;'
         'way["building"]%s;way["highway"]%s;way["landuse"="winter_sports"]%s;'
         'node["aerialway"]%s;node["natural"="peak"]%s;);out body geom;') % (wide, wide, wide, bld, road, wide, wide, wide)
SERVERS = ["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]   # 2026-12-16：後兩台回的是網頁不是資料，加了第二台備用
os.makedirs(os.path.join(OUT, "osm"), exist_ok=True)
osm_path = os.path.join(OUT, "osm", "overpass.json")
if os.path.exists(osm_path) and os.path.getsize(osm_path) > 0:
    print("OSM 已經有了，不重抓：", osm_path)
else:
    for url in SERVERS:
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": QUERY}).encode(),
                                         headers={"User-Agent": "terrain-model-script/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                raw = r.read()
            n = len(json.loads(raw)["elements"])           # 回來的不是 JSON 就換下一台
            with open(osm_path, "wb") as f:
                f.write(raw)
            print("OSM 成功", url, "共", n, "筆")
            break
        except Exception as ex:
            print("  OSM 失敗", url, ex)
    else:
        sys.exit("幾台 Overpass 伺服器都抓不到，晚點再試。")
