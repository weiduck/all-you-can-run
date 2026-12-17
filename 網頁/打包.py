# 把雪場打包成一個網頁：選雪場 → 一座雪場（地圖和滑雪共用同一個 3D 場景）。版型只有一份：頁面.html。
USAGE = """用法（一律從 /tmp 跑）：
  cd /tmp && python3 -I <專案>/網頁/打包.py                  全部雪場 → 網頁/index.html（單一檔）
  cd /tmp && python3 -I <專案>/網頁/打包.py 栂池高原          只包一座（沒有選雪場那一頁）→ 雪場/栂池高原/網頁/index.html
選項：
  --輸出=路徑/index.html   寫到別的地方
  --分檔                   每座雪場的資料另存 <代號>.js，點了才讀（index.html 很小；對話裡的頁面用這個）
  --上限MB=4.8             分檔時整個資料夾的大小上限；照順序放，放不下的雪場卡片變灰
  --圖寬=720               選雪場卡片上那張圖的寬度（像素）
  --不放=雪場名            這幾座（逗號分開）只留一張灰色卡片，不放圖也不放資料；公開版用（docs/）
  --不放原因=文字          灰色卡片上寫的原因（沒寫＝「這一版沒有放」）
每座雪場讀：雪場/<名稱>/設定.json（「遊戲」那一段）、內容.json（介紹文字）、build/（地形、樹、滑道、纜車）、預覽圖/01_*。
選雪場那一頁的文字和順序：網頁/首頁.json。"""
import sys, os
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "流程"))
import io, json, base64, math
import numpy as np
from PIL import Image, ImageDraw
import resort

NAMES, OPT = [], {}
for a in sys.argv[1:]:
    if a in ("-h", "--help"):
        print(USAGE); sys.exit(0)
    if a.startswith("--"):
        k, _, v = a[2:].partition("=")
        if k not in ("輸出", "分檔", "上限MB", "圖寬", "不放", "不放原因"):
            sys.exit("不認得的選項 --%s\n\n%s" % (k, USAGE))
        OPT[k] = v or True
    else:
        NAMES.append(a)
CONF = json.load(open(os.path.join(HERE, "首頁.json"), encoding="utf-8"))
ALL = resort.names()
if not NAMES:
    NAMES = [n for n in CONF.get("順序", []) if n in ALL] + [n for n in ALL if n not in CONF.get("順序", [])]
for n in NAMES:
    if n not in ALL:
        sys.exit("沒有「%s」這座雪場。現有的：%s\n\n%s" % (n, "、".join(ALL), USAGE))
ONE = len(NAMES) == 1
SKIP = [s for s in OPT["不放"].split(",") if s] if isinstance(OPT.get("不放"), str) else []
SKIP_WHY = OPT["不放原因"] if isinstance(OPT.get("不放原因"), str) else "這一版沒有放"
for n in SKIP:
    if n not in NAMES or ONE:
        sys.exit("--不放 寫的「%s」不在這次要包的雪場裡（只包一座時不能用 --不放）。" % n)
SPLIT = bool(OPT.get("分檔"))
LIMIT = float(OPT["上限MB"]) * 1e6 if isinstance(OPT.get("上限MB"), str) else None
IMG_W = int(OPT["圖寬"]) if isinstance(OPT.get("圖寬"), str) else 720
OUT = os.path.abspath(OPT["輸出"]) if isinstance(OPT.get("輸出"), str) else \
    os.path.join(resort.load(NAMES[0]).dir, "網頁", "index.html") if ONE else os.path.join(HERE, "index.html")
OUTDIR = os.path.dirname(OUT)

ZH = {"easy": "初級", "intermediate": "中級", "advanced": "上級"}
STATION_DEFAULT = {"gondola": (30, 18, 9), "quad": (14, 9, 6), "pair": (10, 7, 5), "triple": (12, 8, 6), "six": (18, 11, 7), "single": (8, 6, 5), "ropeway": (34, 20, 12)}     # 設定沒寫的纜車兩端都蓋一個（假設）


def num(x):
    return format(int(round(x)), ",")


def emb(o):
    """放進 <script> 的 JSON：</ 和 <!-- 要拆開，不然瀏覽器會以為程式到這裡結束。"""
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\u0021--")


def b64(a):
    return base64.b64encode(a.tobytes()).decode("ascii")


def flat(pts, nd=1, step=1, dims=2):
    keep = pts[::step]
    if keep[-1] is not pts[-1]:
        keep = keep + [pts[-1]]
    out = []
    for p in keep:
        out += [round(float(v), nd) for v in p[:dims]]
    return out


def card_image(R):
    d = R.previews
    fs = sorted(f for f in os.listdir(d) if f.startswith("01_") and f.lower().endswith((".jpg", ".jpeg", ".png"))) if os.path.isdir(d) else []
    if not fs:
        return ""
    im = Image.open(os.path.join(d, fs[0])).convert("RGB")
    w, h = im.size
    im = im.crop((0, int(h * 0.11), w, int(h * 0.91)))      # 切掉預覽圖上面的標題和下面的圖例，卡片自己有字
    im = im.resize((IMG_W, int(round(IMG_W * im.size[1] / float(im.size[0])))), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=78, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode("ascii")


def build(R):
    """一座雪場 → (D, 卡片)。D＝頁面.html 要的全部資料：地形、樹、雪面、滑道、纜車、建築、介紹文字、出發點、跳台。"""
    G, MODEL, BUILD = R.cfg.get("遊戲", {}), R.cfg.get("建模", {}), R.build
    m = json.load(open(os.path.join(BUILD, "meta.json"), encoding="utf-8"))
    F = json.load(open(os.path.join(BUILD, "圖徵.json"), encoding="utf-8"))
    H = np.load(os.path.join(BUILD, "height.npy"))            # H[j,i]：j 往北、i 往東，5 m 一格
    T = np.load(os.path.join(BUILD, "trees.npy"))             # x, y, z, 樹高, 樹冠半徑, 亂數
    XMIN, XMAX, YMIN, YMAX, PXM = m["XMIN"], m["XMAX"], m["YMIN"], m["YMAX"], m["PXM"]
    W, HH = XMAX - XMIN, YMAX - YMIN
    cp = os.path.join(R.dir, "內容.json")
    info = json.load(open(cp, encoding="utf-8")) if os.path.isfile(cp) else {}
    info.pop("說明", None)

    # ---- 高程：16 位元整數（基準＝最低點往下取整百公尺）。一階 0.01 m 裝得下就用 0.01 m，裝不下才放大成 0.02、0.05 m ----
    ZB = float(math.floor((float(H.min()) - 1.0) / 100.0) * 100)
    ZK = next((k for k in (100, 50, 20) if (H - ZB).max() * k < 65535), None)       # 每公尺幾階
    if ZK is None:
        sys.exit("「%s」模型範圍的高低差超過 3,270 m，現在的高程格式裝不下。" % R.name)
    h16 = np.round((H - ZB) * ZK).astype("<u2")
    assert h16.min() > 0

    # ---- 樹：x、y 各 16 位元，樹高 8 位元（5–18 m）----
    tb = np.zeros((len(T), 5), "u1")
    tb[:, 0:2] = np.round((T[:, 0] - XMIN) / W * 65535).astype("<u2").view("u1").reshape(-1, 2)
    tb[:, 2:4] = np.round((T[:, 1] - YMIN) / HH * 65535).astype("<u2").view("u1").reshape(-1, 2)
    tb[:, 4] = np.clip(np.round((T[:, 3] - 5.0) / 13.0 * 255), 0, 255).astype("u1")

    # ---- 雪面分類圖（2 m 一格）：0 樹林、128 開闊粉雪、255 壓雪滑道 ----
    open_ = np.asarray(Image.open(os.path.join(BUILD, "遮罩_開闊地.png")).convert("L")) > 127
    th_, tw_ = open_.shape
    def P(q):
        return ((q[0] - XMIN) / PXM, (YMAX - q[1]) / PXM)
    im = Image.new("L", (tw_, th_), 0); dr = ImageDraw.Draw(im)
    for c in F["courses"]:
        pts = [P(q) for q in c["pts"]]
        dr.line(pts, fill=255, width=50)                       # 壓雪帶：中心線左右各 25 m（假設值）
        for p in pts[::3]:
            dr.ellipse([p[0] - 25, p[1] - 25, p[0] + 25, p[1] + 25], fill=255)
    groom = (np.asarray(im) > 127) & open_
    surf = np.zeros((th_, tw_), "u1"); surf[open_] = 128; surf[groom] = 255
    buf = io.BytesIO(); Image.fromarray(surf).resize((tw_ // 2, th_ // 2), Image.NEAREST).save(buf, "PNG", optimize=True)
    surf_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    # ---- 滑道 ----
    # 哪些算「沒列名的支線」（sub：照樣能滑、能選，但不算進條數、地圖上不掛牌子、清單收在最下面）。全站只有這一套規則，照順序看：
    #   1. 圖徵裡有 sub 記號（栂池、蔵王：OpenStreetMap 有畫、官方沒列名的幾十段）→ 照記號
    #   2. 內容.json 有「沒編號的滑道」清單 → 照清單（空清單＝全部都算主線，合歡山用這個）
    #   3. 都沒有 → 別的滑道有官方長度、只有它沒有的才算（夏油的連絡道、B1支線）
    FC = F["courses"]
    FLAGGED = any(c.get("sub") for c in FC)
    LISTED = info.pop("沒編號的滑道", None)
    ANY_OFF = any(c.get("official_len") for c in FC)
    def is_sub(c):
        if FLAGGED:
            return bool(c.get("sub"))
        if isinstance(LISTED, list):
            return c["name"] in LISTED
        return c.get("official_len") is None and ANY_OFF
    main_names = [c["name"] for c in FC if not is_sub(c)]
    # 地圖牌子用的短名：內容.json 的「標籤去字尾」（例如 ["ゲレンデ", "コース"]）；去掉後會撞名的就不去
    SUFS = info.pop("標籤去字尾", [])
    def short(name):
        for s in SUFS:
            if name.endswith(s) and len(name) > len(s):
                return name[:-len(s)]
        return name
    SHORT = dict((n, short(n)) for n in main_names)
    for n in main_names:
        if list(SHORT.values()).count(SHORT[n]) > 1:
            SHORT[n] = n
    sub_name = lambda c: "連絡道" if c["name"] == "未命名滑道" else c["name"]
    sub_total, sub_seen = {}, {}
    for c in FC:
        if is_sub(c):
            sub_total[sub_name(c)] = sub_total.get(sub_name(c), 0) + 1
    courses = []
    for c in FC:
        sub = is_sub(c)
        e = dict(name=c["name"], diff=c["diff"], zh=ZH[c["diff"]],
                 len=c["official_len"] or round(c["model_len"]), official=c["official_len"] is not None,
                 avg=c["official_avg"] if c["official_avg"] is not None else c["model_avg"],
                 max=c["official_max"] if c["official_max"] is not None else c["model_max50"],
                 drop=round(c["drop"]), ml=round(c["model_len"]), tz=round(c["top_z"]), bz=round(c["bottom_z"]), pts=flat(c["pts"], 1, 2))
        for k, src in (("ol", "official_len"), ("oa", "official_avg"), ("om", "official_max"), ("ma", "model_avg"), ("mm", "model_max50")):
            if c.get(src) is not None:
                e[k] = c[src]
        if sub:
            e["sub"] = True
            if FLAGGED:                  # 有記號的支線常常同名（「未命名滑道」十幾段，或跟主線同名）：畫面上另外給一個分得出來的名字
                nm = e["name"] = sub_name(c)
                k = sub_seen[nm] = sub_seen.get(nm, 0) + 1
                many = sub_total[nm] > 1
                if nm in main_names:
                    e["dn"] = "%s 支線%s" % (nm, (" %d" % k) if many else "")
                elif many:
                    e["dn"] = "%s %d" % (nm, k)
        elif SHORT[c["name"]] != c["name"]:
            e["lb"] = SHORT[c["name"]]
        courses.append(e)
    MAIN = [c for c in courses if not c.get("sub")]
    if not MAIN:
        sys.exit("「%s」沒有任何一條算主線的滑道。" % R.name)

    # ---- 纜車。山麓站／山頂站的大小和 流程/04_建模.py 用同一份假設值（設定.json「建模」→「纜車站」：長, 寬, 高）；None＝那一端已有 OSM 建築 ----
    STATION = {k: tuple(None if d is None else (d["長"], d["寬"], d["高"]) for d in v) for k, v in MODEL.get("纜車站", {}).items()}
    STATION.update({k: tuple(None if d is None else (d["長"], d["寬"], d["高"]) for d in v) for k, v in G.get("纜車站", {}).items()})   # 「遊戲」→「纜車站」：只改這一頁的站房（模型的站房自己另外做的時候用，例如合歡山）
    lifts = [dict(name=l["name"], zh=l["zh"], kind=l["kind"], len=l["official_len"], ml=round(l["model_len"]),
                  cable=flat(l["cable"], 1, 1, 3), st=STATION.get(l["name"], (STATION_DEFAULT[l["kind"]],) * 2)) for l in F["lifts"]]

    # ---- 建築。高度和 流程/04_建模.py 用同一份假設值（設定.json「建模」→「建築」）；沒寫的一律 6 m ----
    BLD = {int(k): (v.get("短名") or v["名稱"], v["高_m"]) for k, v in MODEL.get("建築", {}).items()}
    blds = [dict(name=BLD.get(b["id"], ("建築", 6.0))[0], h=BLD.get(b["id"], ("建築", 6.0))[1], pts=flat(b["pts"], 1)) for b in F["buildings"]]
    # 這座雪場自己加的建築（選用）：特例.py 的 game_buildings(zat) 回傳 [{"name", "pts": [[x, y], …], "top": 屋頂的絕對高程,
    # "col": "#rrggbb"（牆色，可省）, "bands": [[z0, z1], …]（深色窗帶的絕對高程，可省）}]。OSM 沒有、模型裡自己做的房子用這個放進來（例如合歡山的原版松雪樓）。
    def zat(x, y):                           # 模型地面高（雙線性）
        fx = min(max((x - XMIN) / m["STEP"], 0), m["nx"] - 1.001); fy = min(max((y - YMIN) / m["STEP"], 0), m["ny"] - 1.001)
        i, j = int(fx), int(fy); tx, ty = fx - i, fy - j
        return float(H[j, i] * (1 - tx) * (1 - ty) + H[j, i + 1] * tx * (1 - ty) + H[j + 1, i] * (1 - tx) * ty + H[j + 1, i + 1] * tx * ty)
    SP_ = R.special()
    n_extra = 0
    if SP_ is not None and hasattr(SP_, "game_buildings"):
        for b in SP_.game_buildings(zat):
            lo = min(zat(x, y) for x, y in b["pts"])
            d = dict(name=b["name"], h=round(b["top"] - lo, 2), pts=flat(b["pts"], 2))
            if b.get("col"):
                d["col"] = int(b["col"].lstrip("#"), 16)
            if b.get("bands"):
                d["bands"] = [[round(z0 - lo, 2), round(z1 - lo, 2)] for z0, z1 in b["bands"]]
            blds.append(d); n_extra += 1
    roads = [flat(r["pts"], 1, 2) for r in F["roads"]]

    # ---- 山頂的大牌子 ----
    if G.get("山頂標示"):                       # 設定指定：{"名稱": …, "位置": [x, y]}；標高讀模型（有寫「標高」就照寫的）
        px, py = G["山頂標示"]["位置"]
        pz = float(H[int(round((py - YMIN) / m["STEP"])), int(round((px - XMIN) / m["STEP"]))])
        pk = {"name": G["山頂標示"]["名稱"], "xyz": [px, py], "ele": G["山頂標示"].get("標高") or "約 %d" % round(pz)}
        pk_src = G.get("山頂標示說明", "位置是設定檔指定的，標高讀模型")
    elif F["peaks"]:
        pk, pk_src = F["peaks"][0], "位置和標高出自 OpenStreetMap 的山頂點"
    else:                                    # OSM 沒有山頂點：用模型裡最高的那一格
        j, i = np.unravel_index(int(np.argmax(H)), H.shape)
        pk = {"name": "最高點", "xyz": [round(XMIN + i * m["STEP"], 2), round(YMIN + j * m["STEP"], 2)], "ele": str(round(float(H.max())))}
        pk_src = "模型範圍裡最高的一格"

    META = dict(XMIN=XMIN, XMAX=XMAX, YMIN=YMIN, YMAX=YMAX, STEP=m["STEP"], nx=m["nx"], ny=m["ny"], ZB=ZB)
    if ZK != 100:
        META["ZS"] = 1.0 / ZK                 # 高程一階幾公尺；0.01 m 的不寫（頁面.html 預設 0.01）
    if G.get("遠山加高_m"):
        META["FARUP"] = float(G["遠山加高_m"])   # 遠景的山整個墊高幾公尺：引擎的遠山是照 500–1,800 m 的雪場調的，高海拔雪場（合歡山 3,000 m 以上）要墊高才不會變成孤島
    if G.get("最短列出滑道_m"):
        META["MINL"] = float(G["最短列出滑道_m"])   # 引擎預設不到 200 m 的滑道不立牌子；整座雪場都很短的時候調低（合歡山）

    # ---- 出發點、跳台（設定.json「遊戲」）----
    names = [c["name"] for c in MAIN]
    start = G.get("出發滑道") or max(MAIN, key=lambda c: c["len"])["name"]       # 沒寫＝最長的那條
    if start not in names:
        sys.exit("「%s」設定.json「遊戲」→「出發滑道」寫的「%s」不在主線滑道裡：%s" % (R.name, start, "、".join(names)))
    for k in G.get("跳台", []):
        if k[0] not in names:
            print("  注意：跳台寫的滑道「%s」不是主線滑道，略過" % k[0])
    title = G.get("遊戲名", R.name)
    info.pop("地點標籤出處", None)              # 舊介紹頁的地點標籤已經拿掉
    if isinstance(info.get("基地"), dict):
        info["基地"].pop("視角", None)
    D = dict(name=R.name, title=title, meta=META, H=b64(h16), trees=b64(tb), ntree=int(len(T)), surf=surf_url,
             courses=courses, lifts=lifts, buildings=blds, roads=roads,
             peak=dict(name=pk["name"], x=pk["xyz"][0], y=pk["xyz"][1], ele=pk["ele"], src=pk_src),
             game=dict(start=start, kickers=[k for k in G.get("跳台", []) if k[0] in names],
                       credit=G.get("出處", "滑道、纜車、建築：© OpenStreetMap contributors。樹的位置、建築高度、跳台和遠山是遊戲自己加的。")),
             info=info)

    # ---- 選雪場的卡片：數字都是模型量的；滑道數＝主線條數（和雪場頁面裡的清單同一個數）----
    cs, ls = F["courses"], F["lifts"]
    zt = [c["top_z"] for c in cs] + [l["top_z"] for l in ls]
    zb = [c["bottom_z"] for c in cs] + [l["base_z"] for l in ls]
    stats = [{"v": str(len(MAIN)), "u": "條", "n": "滑道"}, {"v": str(len(ls)), "u": "條", "n": "纜車"},
             {"v": num(max(zt) - min(zb)), "u": "m", "n": "高低差"}, {"v": num(max(c["ml"] for c in MAIN)), "u": "m", "n": "最長的滑道"}]
    full = R.cfg.get("全名", "")
    card = {"id": R.code, "name": R.name, "game": title, "orig": full if full and full != R.name else "", "place": R.cfg.get("地點", ""),
            "note": CONF.get("備註", {}).get(R.name, ""), "img": "" if ONE else card_image(R), "stats": stats}
    print("%s：高程 %d 格（一階 %.2f m）、樹 %d 棵、滑道 %d 條（另有支線／連絡道 %d 段）、纜車 %d、建築 %d%s%s" % (
        R.name, h16.size, 1.0 / ZK, len(T), len(MAIN), len(courses) - len(MAIN), len(lifts), len(blds),
        "（%d 棟是特例.py 加的）" % n_extra if n_extra else "", "" if info else "；沒有 內容.json，資料欄只有清單"))
    return D, card


tpl = open(os.path.join(HERE, "頁面.html"), encoding="utf-8").read()
assert tpl.count("/*__SITE__*/") == 1 and tpl.count("<!--__DATA__-->") == 1, "頁面.html 裡 /*__SITE__*/ 和 <!--__DATA__--> 應該各剛好一處"
os.makedirs(OUTDIR, exist_ok=True)
cards, blobs, codes = [], [], set()
for n in NAMES:
    R = resort.load(n)
    if R.code in codes:
        sys.exit("代號「%s」重複了（%s）。每座雪場的 設定.json「代號」要不一樣。" % (R.code, n))
    codes.add(R.code)
    D, card = build(R)
    if n in SKIP:                               # 指定不放：卡片留著（灰色、寫原因），圖和資料都不放
        card["off"] = SKIP_WHY; card["img"] = ""
    cards.append(card); blobs.append(emb(D))

inline, written = [], []
if SPLIT:
    for c in ALL:                               # 先清掉上次包的資料檔（只清「<雪場代號>.js」）
        p = os.path.join(OUTDIR, resort.load(c).code + ".js")
        if os.path.isfile(p):
            os.remove(p)
    OFF = "這裡放不下，請開完整版"
    used = len(tpl.encode("utf-8")) + sum(len(emb(c).encode("utf-8")) + len(OFF.encode("utf-8")) + 12 for c in cards) + 600
    for c, blob in zip(cards, blobs):
        if c.get("off"):
            continue
        js = '(window.AYCR=window.AYCR||{})[%s]=%s;\n' % (json.dumps(c["id"]), blob)
        size = len(js.encode("utf-8"))
        if LIMIT is not None and used + size > LIMIT:
            c["off"] = OFF
            continue
        used += size
        c["src"] = c["id"] + ".js"
        open(os.path.join(OUTDIR, c["src"]), "w", encoding="utf-8").write(js)
        written.append((c["src"], size))
else:
    inline = ['<script type="application/json" id="d-%s">%s</script>' % (c["id"], blob) for c, blob in zip(cards, blobs) if not c.get("off")]
SITE = {"title": CONF.get("標題", "雪場"), "en": CONF.get("英文標題", ""), "sub": CONF.get("副標", ""),
        "foot": [s for s in (CONF.get("數字說明"), CONF.get("聲明")) if s], "resorts": cards}
html = tpl.replace("/*__SITE__*/", emb(SITE)).replace("<!--__DATA__-->", "\n".join(inline))
open(OUT, "w", encoding="utf-8").write(html)
print("→ %s　%.2f MB" % (OUT, os.path.getsize(OUT) / 1e6))
for f, s in written:
    print("   %s　%.2f MB" % (f, s / 1e6))
off = [c["name"] for c in cards if c.get("off")]
if off:
    print("   卡片變灰的（放不下或指定不放）：%s" % "、".join(off))
if SPLIT:
    print("   資料夾合計 %.2f MB" % ((os.path.getsize(OUT) + sum(s for _, s in written)) / 1e6))
