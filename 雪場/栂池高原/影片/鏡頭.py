# -*- coding: utf-8 -*-
"""栂池高原介紹影片：算九段鏡頭的相機路徑（每一格的位置、看向哪一點、鏡頭 mm），寫成 colab_job/camera.json。
用法：python3 -I 雪場/栂池高原/影片/鏡頭.py        只做數值計算，不算圖。會順便印出每段相機離地最低幾公尺。
這支是栂池自己的鏡頭腳本（照夏油那支的九段結構改的；段名 S1–S8、S9A、S9B 不能改，共用的雲端腳本認這些名字）。
座標：X 東、Y 北、Z 真實標高（m）。山頂在西北、山麓在東南。
改鏡頭就改這個檔，再重跑；雲端的 render.py 透過 shots.py 讀 camera.json（共用的雲端腳本在 影片工具/雲端腳本/）。
"""
import sys, os, json, math
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); BUILD = os.path.join(ROOT, "build")
meta = json.load(open(os.path.join(BUILD, "meta.json")))
F = json.load(open(os.path.join(BUILD, "圖徵.json"), encoding="utf-8"))
H = np.load(os.path.join(BUILD, "height.npy")); NY, NX = H.shape
XMIN, YMIN, STEP = meta["XMIN"], meta["YMIN"], meta["STEP"]
LIFT = {L["name"]: L for L in F["lifts"]}
COURSE = {}
for c in F["courses"]:                       # 支線／連絡道有的跟主滑道同名：只收官方的 12 條（沒有 sub 的那一條）
    if not c.get("sub"):
        COURSE[c["name"]] = c
FPS = 30


def zat(x, y):
    fx = np.clip((np.asarray(x, float) - XMIN) / STEP, 0, NX - 1.001)
    fy = np.clip((np.asarray(y, float) - YMIN) / STEP, 0, NY - 1.001)
    x0 = np.floor(fx).astype(int); y0 = np.floor(fy).astype(int); tx = fx - x0; ty = fy - y0
    return (H[y0, x0] * (1 - tx) + H[y0, x0 + 1] * tx) * (1 - ty) + (H[y0 + 1, x0] * (1 - tx) + H[y0 + 1, x0 + 1] * tx) * ty


def T(n):
    return np.linspace(0.0, 1.0, n)


def sstep(t):                       # 慢起、慢停
    return t * t * (3 - 2 * t)


def ease_out(t, p=2.0):             # 一開始快、最後停下來
    return 1.0 - (1.0 - t) ** p


def lerp(a, b, k):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a[None, :] + (b - a)[None, :] * np.asarray(k, float)[:, None]


def cumlen(p):
    return np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]


def at(p, d, s):
    """折線 p（累計長度 d）上，距離 s 的點（可一次給很多 s）。"""
    s = np.clip(np.asarray(s, float), 0, d[-1])
    return np.stack([np.interp(s, d, p[:, k]) for k in range(p.shape[1])], axis=1)


def resample(p, step):
    p = np.asarray(p, float); d = cumlen(p)
    return at(p, d, np.arange(0, d[-1] + step * 0.5, step))


def smooth(a, win):
    """移動平均（頭尾用端點補），win 是奇數。"""
    a = np.asarray(a, float); one = a.ndim == 1
    if one:
        a = a[:, None]
    h = win // 2; pad = np.concatenate([np.repeat(a[:1], h, 0), a, np.repeat(a[-1:], h, 0)])
    k = np.ones(win) / win
    out = np.stack([np.convolve(pad[:, c], k, mode="valid") for c in range(a.shape[1])], axis=1)
    return out[:, 0] if one else out


def polar(p, piv):
    v = np.asarray(p, float)[:2] - np.asarray(piv, float)[:2]; return math.hypot(*v), math.atan2(v[1], v[0])


SHOTS = {}


def add(key, name, sec, loc, look, lens, hide, mat="地形_冬季", note=""):
    n = int(round(sec * FPS)); loc = np.asarray(loc, float); look = np.asarray(look, float)
    lens = np.broadcast_to(np.asarray(lens, float), (n,)).copy()
    assert loc.shape == (n, 3) and look.shape == (n, 3), (key, loc.shape, look.shape, n)
    SHOTS[key] = dict(name=name, frames=n, hide=hide, mat=mat, note=note,
                      loc=np.round(loc, 2).tolist(), look=np.round(look, 2).tolist(), lens=np.round(lens, 2).tolist())


# ───────── S1 開場飛入（8 秒）：從東南邊高空沿直線推進，停在 S2 的鏡位 ─────────
S2_LOC, S2_LOOK, S2_LENS = np.array([4300.0, -3300.0, 2900.0]), np.array([300.0, -300.0, 1000.0]), 37.0
S1_KEY = S2_LOC + (S2_LOC - S2_LOOK) / np.linalg.norm(S2_LOC - S2_LOOK) * 2600.0 + np.array([0.0, 0.0, 500.0])
S1_FAR = S2_LOC + (S1_KEY - S2_LOC) * 1.9
k = ease_out(T(240), 2.0)
add("S1", "開場飛入", 8, lerp(S1_FAR, S2_LOC, k), lerp([350.0, -250.0, 1020.0], S2_LOOK, k), 58.0 + (S2_LENS - 58.0) * k,
    ["標籤", "纜車_示意線", "滑道"])

# ───────── S2 全景與數字（10 秒）：定鏡，慢慢左搖（鏡頭朝西北，左邊是西南）─────────
S2_END_LOOK = np.array([200.0, -450.0, 1020.0])
k = sstep(T(300))
add("S2", "全景與數字", 10, lerp(S2_LOC, S2_LOC, k), lerp(S2_LOOK, S2_END_LOOK, k), S2_LENS + 2.0 * k, ["標籤", "纜車_示意線"],
    note="滑道依初級、中級、上級三種顏色浮出來（extras.py）")

# ───────── S3 纜車（10 秒）：接著 S2 的結尾，繞著雪場往南轉，轉到看得到每條纜車全長的側面 ─────────
S3_LOC, S3_LOOK = np.array([1100.0, -5300.0, 3200.0]), np.array([350.0, -350.0, 1050.0])
piv = S3_LOOK[:2]
(r0, a0), (r1, a1) = polar(S2_LOC, piv), polar(S3_LOC, piv)
k = sstep(T(300)); rr = r0 + (r1 - r0) * k; aa = a0 + (a1 - a0) * k
loc = np.stack([piv[0] + rr * np.cos(aa), piv[1] + rr * np.sin(aa), S2_LOC[2] + (S3_LOC[2] - S2_LOC[2]) * k], axis=1)
add("S3", "纜車", 10, loc, lerp(S2_END_LOOK, S3_LOOK, k), (S2_LENS + 2.0) + (42.0 - S2_LENS - 2.0) * k, ["標籤"],
    note="滑道顏色先淡出，纜車一組一組畫出來（extras.py）。繞了 %.1f 度" % math.degrees(a1 - a0))

# ───────── S4 搭 Eve 箱型纜車上山（12 秒）：跟在一台車廂的後上方，沿鋼索往山頂 ─────────
EVE = "ゴンドラリフト「イヴ」"
g1 = np.array(LIFT[EVE]["cable"], float); dg = cumlen(g1); LG = dg[-1]
d2 = g1[-1, :2] - g1[0, :2]; d2 /= np.linalg.norm(d2); side = np.array([-d2[1], d2[0]])      # 跟 04_建模.py 同一個定義
S4_U0, S4_U1 = 0.34, 0.56                                    # 被跟拍的車廂在鋼索上的位置（比例）：白樺站過後、爬得最陡的那一段
S4_SIDE = 0.5 * 6.0                                          # 上山那一條索：中心線往 side（上山方向的左手邊）3 m（gauge 6，跟 extras.py 的 UP_SIDE 一致）
u = S4_U0 + (S4_U1 - S4_U0) * (0.15 * sstep(T(360)) + 0.85 * T(360))
back = at(g1, dg, u * LG - 30.0); ahead = at(g1, dg, u * LG + 110.0)           # 在車廂後面 30 m，看前面 110 m
loc = back + np.r_[side * (S4_SIDE + 8.0), 5.5][None, :]                       # 比被跟拍的車廂再外側 8 m、高過鋼索 5.5 m
add("S4", "搭 Eve 箱型纜車上山", 12, loc, ahead + np.r_[side * S4_SIDE, -4.0][None, :], 26.0, ["標籤", "纜車_示意線", "滑道"],
    note="被跟拍的車廂：鋼索比例 %.2f→%.2f（%.0f m），偏中心線 %.1f m" % (S4_U0, S4_U1, (S4_U1 - S4_U0) * LG, S4_SIDE))
S4_CABIN = dict(lift=EVE, u=np.round(u, 5).tolist(), side_m=S4_SIDE)

# ───────── S5 上級滑道：チャンピオン往下看（10 秒）：從坡頂後上方沿視線往山腳推 ─────────
ch = np.array(COURSE["チャンピオンゲレンデ"]["pts"], float)
S5_LOOK = ch[-1] + np.array([0.0, 0.0, 10.0])
dv0 = ch[-1, :2] - ch[0, :2]; dv0 /= np.linalg.norm(dv0)
S5_KEY = np.r_[ch[0, :2] - dv0 * 250.0, ch[0, 2] + 170.0]
dv = S5_LOOK - S5_KEY
k = sstep(T(300))
add("S5", "上級滑道 チャンピオン", 10, lerp(S5_KEY - dv * 0.20, S5_KEY + dv * 0.24, k), lerp(S5_LOOK, S5_LOOK, k), 28.0, ["標籤", "纜車_示意線"])

# ───────── S6 山麓的初級道（10 秒）：從東南側橫移，一直看著山麓這一片 ─────────
S6_KEY, S6_LOOK = np.array([2250.0, -1750.0, 1450.0]), np.array([1100.0, -550.0, 880.0])
v = S6_LOOK[:2] - S6_KEY[:2]; v /= np.linalg.norm(v); perp = np.r_[v[1], -v[0], 0.0]
k = sstep(T(300))
add("S6", "山麓的初級道", 10, lerp(S6_KEY + perp * 330.0, S6_KEY - perp * 330.0, k), lerp(S6_LOOK, S6_LOOK, k), 30.0, ["標籤", "纜車_示意線"])

# ───────── S7 長滑：ハンの木ゲレンデ（18 秒）：貼著雪道低飛，越飛越快 ─────────
route = np.array(COURSE["ハンの木ゲレンデ"]["pts"], float)
P = resample(route, 5.0); P[:, :2] = smooth(P[:, :2], 41)               # 水平方向抹平約 200 m，轉彎才不會抖
P = resample(P, 5.0); dP = cumlen(P); LP = dP[-1]
ground = zat(P[:, 0], P[:, 1]); gs = smooth(ground, 31)
AHEAD = 170.0
tt = T(540); s = (LP - AHEAD - 20.0) * (0.42 * tt + 0.58 * tt * tt)      # 起步慢、越來越快
hh = 38.0 - 8.0 * sstep(tt)                                             # 離地 38 m 降到 30 m（樹最高 17 m）
xy = at(P[:, :2], dP, s)
z = np.interp(s, dP, gs) + hh
z = np.maximum(z, zat(xy[:, 0], xy[:, 1]) + 28.0); z = smooth(z, 15); z = np.maximum(z, zat(xy[:, 0], xy[:, 1]) + 25.0)
loc = np.c_[xy, z]
lk = at(P[:, :2], dP, s + AHEAD); look = np.c_[lk, np.interp(s + AHEAD, dP, gs) + 4.0]; look = smooth(look, 9)
add("S7", "長滑 ハンの木ゲレンデ", 18, loc, look, 22.0, ["標籤", "纜車_示意線"],
    note="路線模型長 %.0f m；速度 %.0f→%.0f m/s" % (LP, (s[1] - s[0]) * FPS, (s[-1] - s[-2]) * FPS))

# ───────── S8 山麓（8 秒）：繞著纜車山麓站和旅館街轉 ─────────
S8_LOOK = np.array([1620.0, -880.0, 830.0]); R8 = 640.0
k = sstep(T(240)); aa = math.radians(-80.0) + math.radians(110.0) * k                  # 從南邊繞到東北邊
xy = np.c_[S8_LOOK[0] + R8 * np.cos(aa), S8_LOOK[1] + R8 * np.sin(aa)]
z = np.maximum(np.full(240, 960.0), smooth(zat(xy[:, 0], xy[:, 1]), 31) + 110.0)
add("S8", "山麓", 8, np.c_[xy, z], lerp(S8_LOOK, S8_LOOK, k), 30.0, ["標籤", "纜車_示意線", "滑道"], note="繞了 110 度")

# ───────── S9 怎麼做的與結尾（8 秒）：同一個全景，冬季淡入空照（兩種各算一次，後製疊化）─────────
k = sstep(T(240)); loc = lerp(S2_LOC, S2_LOC + (S1_KEY - S2_LOC) * 0.10, k)
add("S9A", "結尾（冬季）", 8, loc, lerp(S2_LOOK, S2_LOOK, k), S2_LENS, ["標籤", "纜車_示意線"])
add("S9B", "結尾（空照）", 8, loc, lerp(S2_LOOK, S2_LOOK, k), S2_LENS, ["樹", "標籤", "纜車_示意線"], mat="地形_夏季空照")

ORDER = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9A", "S9B"]
# 畫面裡會動的東西的時間表（秒，從該段開頭算）。extras.py 照這個做動畫，做字卡.py 照這個對字。
KIND_ZH = [("gondola", "箱型纜車"), ("six", "六人吊椅"), ("quad", "四人吊椅"), ("triple", "三人吊椅"), ("pair", "雙人吊椅")]
GROUPS, LABELS = [], []
for kind, zh in KIND_ZH:                     # 15 條纜車照種類分五組，一組一起畫
    names = [L["name"] for L in F["lifts"] if L["kind"] == kind]
    closed = sum("休止" in LIFT[n]["zh"] for n in names)
    GROUPS.append(names)
    if kind == "gondola":
        LABELS.append("%s　%s m" % (LIFT[names[0]]["zh"], format(LIFT[names[0]]["official_len"], ",")))
    else:
        LABELS.append("%s　%d 條%s" % (zh, len(names), "（%d 條本季休止）" % closed if closed else ""))
FX = dict(
    s2=dict(t0={"滑道_初級": 1.0, "滑道_中級": 3.2, "滑道_上級": 5.4}, fade=0.8, stagger=0.06),      # 三種難度依序淡入，同一種裡一條接一條
    s3=dict(course_out=[0.2, 1.0], order=GROUPS, labels=LABELS, t0=1.2, gap=1.5, draw=1.1, stagger=0.1))   # 示意線從山腳畫到山頂
if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "colab_job"), exist_ok=True)
    out = os.path.join(HERE, "colab_job", "camera.json")
    json.dump(dict(fps=FPS, order=ORDER, shots=SHOTS, s4_cabin=S4_CABIN, fx=FX), open(out, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump([dict(name=L["name"], zh=L["zh"], kind=L["kind"], cable=L["cable"], stop="休止" in L["zh"]) for L in F["lifts"]],
              open(os.path.join(HERE, "colab_job", "lifts.json"), "w", encoding="utf-8"), ensure_ascii=False)
    TR = np.load(os.path.join(BUILD, "trees.npy"))          # 每棵樹：x, y, 地面 z, 樹高, 半徑, 顏色
    print("寫出", out, os.path.getsize(out), "bytes")
    print("S3 的字：", LABELS)
    tot = 0
    for kk in ORDER:
        S = SHOTS[kk]; L = np.array(S["loc"]); K = np.array(S["look"])
        clr = L[:, 2] - zat(L[:, 0], L[:, 1])
        hit = 0                                               # 相機有幾格鑽進樹裡（樹當成圓錐，外加 2 m）
        if kk in ("S4", "S5", "S7", "S8"):
            for q in L:
                dd = np.hypot(TR[:, 0] - q[0], TR[:, 1] - q[1]); rel = (q[2] - TR[:, 2]) / TR[:, 3]
                hit += int(np.any((rel > -0.2) & (rel < 1.0) & (dd < TR[:, 4] * (1 - np.clip(rel, 0, 1)) + 2.0)))
        inside = (L[:, 0] > meta["XMIN"]) & (L[:, 0] < meta["XMAX"]) & (L[:, 1] > meta["YMIN"]) & (L[:, 1] < meta["YMAX"])
        sp = np.linalg.norm(np.diff(L, axis=0), axis=1) * FPS
        tot += S["frames"] if kk != "S9B" else 0
        print("%-4s %-12s %4d 格｜相機離地最低 %6.0f m%s｜撞樹 %d 格｜速度 %5.0f–%5.0f m/s｜%s" % (
            kk, S["name"], S["frames"], clr[inside].min() if inside.any() else float("nan"),
            "" if inside.all() else "（部分在模型範圍外）", hit, sp.min(), sp.max(), S["note"]))
    print("全片 %d 格 = %.1f 秒（S9B 與 S9A 疊化，不另外算長度）" % (tot, tot / FPS))
