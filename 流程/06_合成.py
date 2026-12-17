"""把透明背景的算圖合成天空底、標題、圖例和資料來源。
用法：python3 -I 流程/06_合成.py <雪場名稱> [算圖資料夾] [輸出資料夾]
不寫資料夾＝讀 雪場/<雪場名稱>/build/算圖/，寫到 雪場/<雪場名稱>/預覽圖/。
標題、副標、出處寫在 設定.json 的「預覽圖」；圖例要換項目就寫「圖例項目」。
"""
import os, sys
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFont
import resort
av = sys.argv[1:]
R = resort.load(av[0] if av else None)
PV = R.cfg.get("預覽圖", {})
SRC = av[1] if len(av) > 1 else os.path.join(R.build, "算圖")
OUT = av[2] if len(av) > 2 else R.previews
os.makedirs(OUT, exist_ok=True)
FONT = "/System/Library/Fonts/STHeiti Medium.ttc"
if PV.get("視角"):   # 檔名: (副標, 要不要圖例)
    VIEWS = {v["檔名"]: (v.get("副標", ""), v.get("圖例", True)) for v in PV["視角"]}
else:                # 設定沒寫：算圖資料夾裡有幾張就合幾張
    VIEWS = {os.path.splitext(n)[0]: ("", True) for n in sorted(os.listdir(SRC)) if n.endswith(".png")}
LEGEND = [((13, 158, 51), "初級"), ((18, 92, 230), "中級"), ((25, 25, 28), "上級"), ((224, 50, 45), "纜車")]
if PV.get("圖例項目"):   # 只有部分難度的雪場自己寫：[["初級", [13, 158, 51]], ...]
    LEGEND = [(tuple(c), t) for t, c in PV["圖例項目"]]
TITLE = PV.get("標題", "%s　3D 重建模型" % R.cfg.get("全名", R.name))
CREDIT = PV.get("出處", "地形、空照：%s｜滑道、纜車、建築：© OpenStreetMap contributors" % R.cfg.get("地形來源", ""))


def sky(w, h):
    top, bot = (112, 152, 208), (226, 235, 246)
    col = Image.new("RGB", (1, h))
    for y in range(h):
        t = (y / (h - 1)) ** 0.8
        col.putpixel((0, y), tuple(round(top[k] * (1 - t) + bot[k] * t) for k in range(3)))
    return col.resize((w, h))


for fn, (sub, legend) in VIEWS.items():
    p = os.path.join(SRC, fn + ".png")
    if not os.path.exists(p):
        continue
    im = Image.open(p).convert("RGBA"); w, h = im.size; u = w / 2400.0
    bg = sky(w, h).convert("RGBA"); bg.alpha_composite(im)
    d = ImageDraw.Draw(bg, "RGBA")
    f1 = ImageFont.truetype(FONT, round(54 * u)); f2 = ImageFont.truetype(FONT, round(30 * u)); f3 = ImageFont.truetype(FONT, round(21 * u))
    m = round(44 * u)
    # 標題
    t1 = TITLE
    bw = max(d.textlength(t1, font=f1), d.textlength(sub, font=f2)) + m
    d.rounded_rectangle([m * 0.6, m * 0.6, m * 0.6 + bw + m * 0.4, m * 0.6 + 132 * u], radius=14 * u, fill=(20, 30, 48, 205))
    d.text((m, m * 0.82), t1, font=f1, fill=(255, 255, 255, 255))
    d.text((m, m * 0.82 + 66 * u), sub, font=f2, fill=(205, 220, 240, 255))
    # 圖例
    if legend:
        lw = sum(d.textlength(t, font=f2) + 92 * u for _, t in LEGEND) + 16 * u
        x0, y0 = w - m * 0.6 - lw, h - m * 0.6 - 56 * u      # 右下角，不擋左下的山頂站標籤
        d.rounded_rectangle([x0, y0, x0 + lw, y0 + 56 * u], radius=12 * u, fill=(255, 255, 255, 225))
        x = x0 + 20 * u
        for c, t in LEGEND:
            d.rounded_rectangle([x, y0 + 21 * u, x + 46 * u, y0 + 35 * u], radius=5 * u, fill=c + (255,))
            d.text((x + 56 * u, y0 + 12 * u), t, font=f2, fill=(25, 30, 40, 255))
            x += d.textlength(t, font=f2) + 92 * u
    # 資料來源
    lines = [CREDIT, "1 單位＝1 m、無垂直誇大。建築高度、塔高、車廂與樹是示意假設值；影像與地圖資料僅供參考。"]
    cw = max(d.textlength(t, font=f3) for t in lines) + 36 * u
    y0 = h - m * 0.6 - 84 * u
    d.rounded_rectangle([m * 0.6, y0, m * 0.6 + cw, y0 + 84 * u], radius=10 * u, fill=(20, 30, 48, 190))
    for k, t in enumerate(lines):
        d.text((m * 0.6 + 18 * u, y0 + 13 * u + k * 32 * u), t, font=f3, fill=(235, 240, 248, 255))
    op = os.path.join(OUT, fn + ".jpg")
    bg.convert("RGB").save(op, quality=92)
    print("已合成", op, bg.size)
