# -*- coding: utf-8 -*-
"""介紹影片：做字卡（透明底 PNG，合成時疊在畫面上）。字卡和旁白的內容在 雪場/<名稱>/影片/腳本.py。
用法：python3 -I 影片工具/做字卡.py <雪場名稱> 輸出資料夾 [縮放百分比]
  title_S1.png          S1 片名卡，1920×1080（正式片用）
  ov_<段>_<序>.png       動態分鏡用的疊字：左上分鏡標、左下字卡、下方旁白稿
  overlays.json         每張疊字在該段第幾秒出現、第幾秒消失（雲端合成時照這個疊）
正式片：python3 -I 影片工具/做字卡.py <雪場名稱> 輸出資料夾 final [旁白時間.json]（平常由 合成.py 叫）
  fin_<序>_<card|sub>.png   1920×1080，沒有分鏡標和「不是成品」字樣；字卡時間同動態分鏡，字幕有半透明底條
  final_overlays.json      每張在全片第幾秒出現、消失（合成.py 照這個疊）。有給 旁白時間.json 字幕就照配音的實際時間，沒給就照字數比例排
所有版面都用 1920×1080 的座標排，存檔時再縮（動態分鏡 50% ＝ 960×540）。
字型：Noto Sans TC（開放字型授權 OFL），可變字重。
S2、S3 的字跟畫面動畫對時間：時間表讀該雪場 影片/colab_job/camera.json 的 fx（來源是該雪場的 影片/鏡頭.py）。
"""
import sys, os, json, glob
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "流程"))
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import resort

R = resort.load(sys.argv[1] if len(sys.argv) > 1 else None)
SCRIPT = R.module("影片/腳本.py")
if SCRIPT is None:
    sys.exit("「%s」還沒有影片腳本（%s）。可以拿 雪場/夏油高原/影片/腳本.py 當範本。" % (R.name, os.path.join(R.film, "腳本.py")))
CAMERA = os.path.join(R.film, "colab_job", "camera.json")
FEATURES = os.path.join(R.build, "圖徵.json")
FONT = os.path.expanduser("~/Library/Fonts/NotoSansTC-VariableFont_wght.ttf")
W, H = 1920, 1080
_F = {}


def font(size, weight):
    if (size, weight) not in _F:
        f = ImageFont.truetype(FONT, size)
        try:
            f.set_variation_by_axes([weight])
        except Exception as e:
            print("字重設定失敗，用預設字重", e)
        _F[(size, weight)] = f
    return _F[(size, weight)]


# 主字型（Noto Sans TC）沒有的日文漢字（蔵、横、黒…）自動換成系統的日文黑體，不然會印成方框（2026-12-16 做蔵王時加的）
FONT_JP = "/System/Library/Fonts/ヒラギノ角ゴシック W%d.ttc"
try:
    from fontTools.ttLib import TTFont
    _HAVE = set(TTFont(FONT, lazy=True).getBestCmap())
except Exception as e:
    _HAVE = None; print("讀不到字型的字表，缺字不會自動換字型：", e)
_FJ = {}


def font_jp(size, weight):
    w = min(9, max(0, int(round(weight / 100.0))))
    if (size, w) not in _FJ:
        _FJ[(size, w)] = ImageFont.truetype(FONT_JP % w, size)
    return _FJ[(size, w)]


def runs(text, size, weight):
    """把一行字切成幾小段 [字, 字型, 是不是換了字型]：主字型有的字用主字型，沒有的用日文字型。"""
    out = []
    for ch in text:
        jp = _HAVE is not None and ord(ch) > 0x2E7F and ord(ch) not in _HAVE
        if out and out[-1][2] == jp:
            out[-1][0] += ch
        else:
            out.append([ch, font_jp(size, weight) if jp else font(size, weight), jp])
    return out


def tlen(text, size, weight):
    return sum(f.getlength(t) for t, f, _ in runs(text, size, weight))


def write(d, xy, text, size, weight, fill=(255, 255, 255, 255)):
    """跟 d.text 一樣從左上角畫；缺的字換日文字型，兩種字型對齊同一條基線。"""
    x, y = xy; base = y + font(size, weight).getmetrics()[0]
    for t, f, _ in runs(text, size, weight):
        d.text((x, base), t, font=f, fill=fill, anchor="ls"); x += f.getlength(t)


def shadowed(draw_white, draw_color=None):
    """draw_white(d)：畫白色的字和線；自動加兩層柔邊深色影子。draw_color(d)：影子做完後再畫的彩色東西。"""
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0)); draw_white(ImageDraw.Draw(txt))
    a = txt.split()[3]
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for blur, strength in ((22, 0.55), (6, 0.75)):   # 兩層影子：大範圍淡的＋貼字的深的
        m = a.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: min(255, int(v * strength * 1.6)))
        layer = Image.new("RGBA", (W, H), (8, 22, 48, 0)); layer.putalpha(m)
        sh = Image.alpha_composite(sh, layer)
    im = Image.alpha_composite(sh, txt)
    if draw_color:
        draw_color(ImageDraw.Draw(im))
    return im


def block(d, lines, x, y_top, bar=True):
    """lines：[(文字, 字級, 字重, 行距)]，由上到下，左上角在 (x, y_top)。回傳底邊 y。"""
    y = y_top
    for text, size, weight, gap in lines:
        write(d, (x, y), text, size, weight); y += size + gap
    if bar and lines:                               # 左邊一條細直線，把幾行字綁成一塊
        d.rectangle([x - 30, y_top + 12, x - 22, y - lines[-1][3] - 4 + 8], fill=(255, 255, 255, 255))
    return y


def card(lines, x, y_bottom, bar=True):
    """整塊左下角對齊 (x, y_bottom) 的字卡（S1 片名卡用）。"""
    total = sum(s + gap for _, s, _, gap in lines)
    return shadowed(lambda d: block(d, lines, x, y_bottom - total, bar))


# ───────── 字卡的三種字級；內容（每段的字卡與旁白）讀該雪場的 影片/腳本.py ─────────
BIG, MID, SML = (64, 700, 22), (46, 500, 16), (40, 500, 14)
STYLE = {"大": BIG, "中": MID, "小": SML}
def L(text, style): return (text, style[0], style[1], style[2])
def line(x):
    """腳本裡的一行字：("文字", "大"｜"中"｜"小") 或 ("文字", 字級, 字重, 行距)。"""
    return L(x[0], STYLE[x[1]]) if len(x) == 2 else tuple(x)
CARD_X, CARD_BOTTOM = 150, 880
TITLE = [line(x) for x in SCRIPT.TITLE]
SHOTS = [(key, name, sec, cards if isinstance(cards, str) else [(t0, t1, [line(x) for x in ls]) for t0, t1, ls in cards], lines, win)
         for key, name, sec, cards, lines, win in SCRIPT.SHOTS]
LEAD = dict(getattr(SCRIPT, "LEAD", {}))
DIFF_COLOR = {"滑道_初級": ("初級", (13, 158, 51)), "滑道_中級": ("中級", (18, 92, 230)), "滑道_上級": ("上級", (20, 20, 24))}


def mmss(s):
    return "%d:%02d" % (int(s) // 60, int(s) % 60)


def beats(t):
    return max(1, sum(1 for ch in t if ch not in " 　，。、；：,.（）"))


def cards_of(key, sec, cards, fx, lifts):
    """這一段的字卡：[(圖, 出現秒, 消失秒)]，秒數從該段開頭起算。動態分鏡和正式片共用。"""
    res = []
    if cards == "S2":                       # 三行數字一行一行加上去；右邊的難度圖例跟著滑道淡入的時間出現
        rows = [(t0, L(text, BIG)) for t0, text in SCRIPT.S2_ROWS]
        top = CARD_BOTTOM - sum(r[1][1] + r[1][3] for r in rows)
        for i, (t0, _) in enumerate(rows):
            t1 = rows[i + 1][0] if i + 1 < len(rows) else sec - 0.3
            res.append((shadowed(lambda d, i=i: block(d, [r[1] for r in rows[:i + 1]], CARD_X, top)), t0, t1))
        leg = sorted(fx["s2"]["t0"].items(), key=lambda kv: kv[1])
        for i, (mn, t0) in enumerate(leg):
            t1 = leg[i + 1][1] if i + 1 < len(leg) else sec - 0.3
            def white(d, i=i):
                for j, (m2, _) in enumerate(leg[:i + 1]):
                    write(d, (1560, 716 + j * 60), DIFF_COLOR[m2][0], 42, 600)
                    d.rectangle([1496, 722 + j * 60, 1540, 766 + j * 60], fill=(255, 255, 255, 255))
            def color(d, i=i):
                for j, (m2, _) in enumerate(leg[:i + 1]):
                    d.rectangle([1499, 725 + j * 60, 1537, 763 + j * 60], fill=DIFF_COLOR[m2][1] + (255,))
            res.append((shadowed(white, color), t0, t1))
    elif cards == "S3":                     # 纜車的名字和官方長度，跟示意線同時一條一條出現
        c = fx["s3"]; rows = []             # fx.s3 有 labels 就照它寫（一組纜車一行，用在纜車很多、官方沒公布每條長度的雪場）
        for i, nm in enumerate(c["order"]):
            text = c["labels"][i] if c.get("labels") else "%s　%s m" % (lifts[nm]["zh"], format(lifts[nm]["official_len"], ","))
            rows.append((c["t0"] + i * c["gap"], L(text, MID)))
        top = CARD_BOTTOM - sum(r[1][1] + r[1][3] for r in rows)
        for i, (t0, _) in enumerate(rows):
            t1 = rows[i + 1][0] if i + 1 < len(rows) else sec - 0.3
            res.append((shadowed(lambda d, i=i: block(d, [r[1] for r in rows[:i + 1]], CARD_X, top)), t0, t1))
    else:
        for t0, t1, ls in cards:
            res.append((card(ls, CARD_X, CARD_BOTTOM), t0, t1))
    return res


def subtitle(text):
    """正式片的字幕：畫面下方置中，白字加半透明深色圓角底條（壓在雪地上才看得清楚）。"""
    x0 = (W - tlen(text, 46, 500)) / 2
    im = shadowed(lambda d: write(d, (x0, 946), text, 46, 500))
    bar = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(bar).rounded_rectangle([x0 - 32, 938, x0 + tw + 32, 1018], radius=16, fill=(8, 18, 36, 125))
    return Image.alpha_composite(bar, im)


def final(out, timing=None):
    """正式片的疊字，時間是全片時間（秒）。旁白從該段開始後幾秒起放：腳本.py 的 LEAD，沒寫的段用 0.5（合成.py 的混音用同一份）。"""
    lead = LEAD
    cam = json.load(open(CAMERA, encoding="utf-8"))
    fx = cam["fx"]; lifts = {x["name"]: x for x in json.load(open(FEATURES, encoding="utf-8"))["lifts"]}
    T = json.load(open(timing, encoding="utf-8")) if timing else None
    for old in glob.glob(os.path.join(out, "fin_*.png")):
        os.remove(old)
    items = []; t_run = 0.0

    def put(im, t0, t1, kind, key, **kw):
        name = "fin_%03d_%s.png" % (len(items), kind); im.save(os.path.join(out, name), optimize=True)
        items.append(dict(file=name, t0=round(t0, 3), t1=round(t1, 3), kind=kind, shot=key, **kw))

    for key, name, sec, cards, lines, win in SHOTS:
        cs = cards_of(key, sec, cards, fx, lifts)
        for i, (im, t0, t1) in enumerate(cs):       # 後面緊接著同一組的下一張（多一行）時不淡出，免得舊的那幾行閃一下
            chained = any(abs(t1 - c[1]) < 1e-6 for c in cs); joined = any(abs(t0 - c[2]) < 1e-6 for c in cs)
            put(im, t_run + t0, t_run + t1, "card", key, chained=chained, joined=joined)
        if T and key in T:                          # 照配音的實際時間：每一行從它開始念的時候出現，留到下一行開始
            spans = T[key]["lines"]; assert len(spans) == len(lines), "%s 的行數對不上：稿 %d 行、時間 %d 行" % (key, len(lines), len(spans))
            ld = lead.get(key, 0.5)
            for i, text in enumerate(lines):
                t0 = t_run + ld + spans[i][0]
                t1 = t_run + ld + (spans[i + 1][0] if i + 1 < len(spans) else spans[i][1] + 0.30)
                # 字幕不跨換鏡頭：聲音比畫面早進來時（起點是負的），字等畫面換了才出現；尾巴最晚留到這一段結束
                t0 = max(t0, t_run); t1 = min(t1, t_run + sec)
                put(subtitle(text), t0, t1, "sub", key, text=text)
        else:                                       # 還沒有配音：照字數比例排（只用來看版面）
            a, b = win or (0.3, sec - 0.4); tot = sum(beats(x) for x in lines); t = a
            for text in lines:
                dt = (b - a) * beats(text) / tot
                put(subtitle(text), t_run + t, t_run + t + dt, "sub", key, text=text); t += dt
        t_run += sec
    json.dump(dict(size=[W, H], total_sec=t_run, lead=lead, timed=bool(T), items=items),
              open(os.path.join(out, "final_overlays.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("正式片疊字 %d 張（字卡 %d、字幕 %d；字幕時間%s），全片 %.0f 秒" % (
        len(items), sum(i["kind"] == "card" for i in items), sum(i["kind"] == "sub" for i in items),
        "照配音" if T else "照字數比例（還沒有配音）", t_run))


def animatic(out, pct):
    cam = json.load(open(CAMERA, encoding="utf-8"))
    fx = cam["fx"]; lifts = {x["name"]: x for x in json.load(open(FEATURES, encoding="utf-8"))["lifts"]}
    for old in glob.glob(os.path.join(out, "ov_*.png")):
        os.remove(old)
    size = (W * pct // 100, H * pct // 100); table = {}; t_run = 0.0

    def put(key, items, im, t0, t1):
        name = "ov_%s_%02d.png" % (key, len(items))
        (im if pct == 100 else im.resize(size, Image.LANCZOS)).save(os.path.join(out, name), optimize=True)
        items.append(dict(file=name, t0=round(t0, 2), t1=round(t1, 2)))

    for key, name, sec, cards, lines, win in SHOTS:
        items = []
        # 1. 分鏡標：左上是第幾段、名稱和它在全片的時間；右上註明這不是成品
        def slate(d, key=key, name=name, t_run=t_run, sec=sec):
            write(d, (60, 44), "%s　%s　%s–%s" % (key, name, mmss(t_run), mmss(t_run + sec)), 34, 600)
            t = "動態分鏡・低解析・不是成品"; f = font(30, 500)
            d.text((W - 60 - d.textlength(t, font=f), 46), t, font=f, fill=(255, 255, 255, 235))
        put(key, items, shadowed(slate), 0.0, sec)
        # 2. 字卡
        for im, t0, t1 in cards_of(key, sec, cards, fx, lifts):
            put(key, items, im, t0, t1)
        # 3. 旁白稿：畫面下方置中，一句一句換；每句的時間照字數比例分
        a, b = win or (0.3, sec - 0.4); tot = sum(beats(x) for x in lines); t = a
        for text in lines:
            dt = (b - a) * beats(text) / tot
            def sub(d, text=text):
                write(d, ((W - tlen(text, 48, 500)) / 2, 950), text, 48, 500)
            put(key, items, shadowed(sub), t, t + dt); t += dt
        table[key] = items; t_run += sec
    json.dump(dict(size=list(size), total_sec=t_run, shots=table), open(os.path.join(out, "overlays.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    n = sum(len(v) for v in table.values()); kb = sum(os.path.getsize(os.path.join(out, i["file"])) for v in table.values() for i in v) // 1024
    print("動態分鏡疊字 %d 張（%d×%d），共 %d KB；全片 %.0f 秒" % (n, size[0], size[1], kb, t_run))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("用法：python3 -I 影片工具/做字卡.py <雪場名稱> 輸出資料夾 [縮放百分比｜final [旁白時間.json]]")
    out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    if len(sys.argv) > 3 and sys.argv[3] == "final":
        final(out, sys.argv[4] if len(sys.argv) > 4 else None); sys.exit(0)
    im = card(TITLE, 150, 940)
    p = os.path.join(out, "title_S1.png"); im.save(p)
    print("字卡", p, os.path.getsize(p), "bytes")
    animatic(out, int(sys.argv[3]) if len(sys.argv) > 3 else 50)
