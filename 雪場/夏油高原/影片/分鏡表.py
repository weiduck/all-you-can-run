"""夏油高原介紹影片：把分鏡關鍵格加天空底，排成一張分鏡表。
用法：python3 -I 雪場/夏油高原/影片/分鏡表.py <raw 資料夾> <輸出資料夾>
"""
import os, sys
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
from PIL import Image, ImageDraw, ImageFont
SRC, OUT = sys.argv[1], sys.argv[2]
FONT = "/System/Library/Fonts/STHeiti Medium.ttc"
# 代號: (名稱, 秒數, 鏡頭運動, 畫面上的字)
SHOTS = [
    ("S1", "開場飛入", 8, "從東邊高空推進", "片名＋岩手縣北上市"),
    ("S2", "全景與數字", 10, "定鏡慢慢左搖", "14 條滑道、5 條纜車、標高差 430 m"),
    ("S3", "五條纜車", 10, "往北繞 15 度", "纜車一條一條亮起，帶長度"),
    ("S4", "搭第1箱型纜車上山", 12, "跟著車廂往上", "A 區：A1 2,120 m 主滑道"),
    ("S5", "B 區陡坡往下看", 10, "從山上往下推", "B3 最大 36 度、B2 最大 33 度"),
    ("S6", "C 區", 10, "從東北側橫移", "C4 初級 1,570 m、C2 是 SAJ 公認"),
    ("S7", "最長一滑 A6 接 C4", 18, "貼著雪道低飛（加速）", "從山頂一路滑回基地"),
    ("S8", "基地", 8, "繞半圈", "圓頂、溫泉、住宿、停車場"),
    ("S9", "怎麼做的與結尾", 8, "冬季淡入夏季空照", "資料來源＋非官方聲明"),
]


def sky(w, h):
    top, bot = (112, 152, 208), (226, 235, 246)
    col = Image.new("RGB", (1, h))
    for y in range(h):
        t = (y / (h - 1)) ** 0.8
        col.putpixel((0, y), tuple(round(top[k] * (1 - t) + bot[k] * t) for k in range(3)))
    return col.resize((w, h))


TW, TH, CAP, GAP, M = 800, 450, 96, 24, 36
f1 = ImageFont.truetype(FONT, 30); f2 = ImageFont.truetype(FONT, 22); f0 = ImageFont.truetype(FONT, 40)
sheet = Image.new("RGB", (M * 2 + TW * 3 + GAP * 2, M * 2 + 70 + (TH + CAP + GAP) * 3), (246, 247, 250))
d = ImageDraw.Draw(sheet)
total = sum(s[2] for s in SHOTS)
d.text((M, M - 6), "夏油高原スキー場 介紹影片　分鏡表（用模型實拍的關鍵格，共 %d 秒）" % total, font=f0, fill=(20, 30, 48))
t = 0
for k, (key, name, sec, move, text) in enumerate(SHOTS):
    im = Image.open(os.path.join(SRC, key + ".png")).convert("RGBA")
    bg = sky(*im.size).convert("RGBA"); bg.alpha_composite(im); bg = bg.convert("RGB")
    bg.save(os.path.join(OUT, key + ".jpg"), quality=90)
    x = M + (k % 3) * (TW + GAP); y = M + 70 + (k // 3) * (TH + CAP + GAP)
    sheet.paste(bg.resize((TW, TH), Image.LANCZOS), (x, y))
    d.rectangle([x, y + TH, x + TW, y + TH + CAP], fill=(20, 30, 48))
    d.text((x + 14, y + TH + 10), "%s　%s" % (key, name), font=f1, fill=(255, 255, 255))
    tm = "%d:%02d–%d:%02d" % (t // 60, t % 60, (t + sec) // 60, (t + sec) % 60)
    d.text((x + TW - 14 - d.textlength(tm, font=f1), y + TH + 10), tm, font=f1, fill=(255, 214, 102))
    d.text((x + 14, y + TH + 54), "鏡頭：%s｜字卡：%s" % (move, text), font=f2, fill=(205, 220, 240))
    t += sec
sheet.save(os.path.join(OUT, "分鏡表.jpg"), quality=90)
print("已排", sheet.size, "總秒數", total)
