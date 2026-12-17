# -*- coding: utf-8 -*-
"""夏油高原介紹影片：算九段鏡頭的相機路徑（每一格的位置、看向哪一點、鏡頭 mm），寫成 colab_job/camera.json。
用法：python3 -I 雪場/夏油高原/影片/鏡頭.py        只做數值計算，不算圖。會順便印出每段相機離地最低幾公尺。
這支是夏油自己的鏡頭腳本（九段都照夏油的地形和纜車寫）；新雪場要拍片，拿這支當範本改一份放自己的 影片/。
座標：X 東、Y 北、Z 真實標高（m）。鏡位起點來自 分鏡/raw/鏡位.json（分鏡關鍵格）。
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
LIFT = {L["name"]: L for L in F["lifts"]}; COURSE = {c["name"]: c for c in F["courses"]}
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


SHOTS = {}


def add(key, name, sec, loc, look, lens, hide, mat="地形_冬季", note=""):
    n = int(round(sec * FPS)); loc = np.asarray(loc, float); look = np.asarray(look, float)
    lens = np.broadcast_to(np.asarray(lens, float), (n,)).copy()
    assert loc.shape == (n, 3) and look.shape == (n, 3), (key, loc.shape, look.shape, n)
    SHOTS[key] = dict(name=name, frames=n, hide=hide, mat=mat, note=note,
                      loc=np.round(loc, 2).tolist(), look=np.round(look, 2).tolist(), lens=np.round(lens, 2).tolist())


# ───────── S1 開場飛入（8 秒）：從東邊高空沿直線推進，停在 S2 的鏡位 ─────────
S1_KEY = np.array([5600.0, -700.0, 3100.0])
S2_LOC, S2_LOOK, S2_LENS = np.array([3500.0, -230.0, 2250.0]), np.array([-60.0, -90.0, 770.0]), 40.0
S1_FAR = S2_LOC + (S1_KEY - S2_LOC) * 1.9
k = ease_out(T(240), 2.0)
add("S1", "開場飛入", 8, lerp(S1_FAR, S2_LOC, k), lerp([0.0, -60.0, 780.0], S2_LOOK, k), 58.0 + (S2_LENS - 58.0) * k,
    ["標籤", "纜車_示意線", "滑道"])

# ───────── S2 全景與數字（10 秒）：定鏡，慢慢左搖（鏡頭朝西，左邊是南）─────────
S2_END_LOOK = np.array([-60.0, -300.0, 770.0])
k = sstep(T(300))
add("S2", "全景與數字", 10, lerp(S2_LOC, S2_LOC, k), lerp(S2_LOOK, S2_END_LOOK, k), S2_LENS + 2.0 * k, ["標籤", "纜車_示意線"],
    note="滑道依初級、中級、上級三種顏色浮出來（extras.py）")

# ───────── S3 五條纜車（10 秒）：接著 S2 的結尾，繞著雪場往北轉到 S3 鏡位 ─────────
S3_LOC, S3_LOOK = np.array([3300.0, 760.0, 2150.0]), np.array([-60.0, -40.0, 770.0])
piv = S3_LOOK[:2]
def polar(p):
    v = p[:2] - piv; return math.hypot(*v), math.atan2(v[1], v[0])
(r0, a0), (r1, a1) = polar(S2_LOC), polar(S3_LOC)
k = sstep(T(300)); rr = r0 + (r1 - r0) * k; aa = a0 + (a1 - a0) * k
loc = np.stack([piv[0] + rr * np.cos(aa), piv[1] + rr * np.sin(aa), S2_LOC[2] + (S3_LOC[2] - S2_LOC[2]) * k], axis=1)
add("S3", "五條纜車", 10, loc, lerp(S2_END_LOOK, S3_LOOK, k), (S2_LENS + 2.0) + (40.0 - S2_LENS - 2.0) * k, ["標籤"],
    note="滑道顏色先淡出，纜車一條一條畫出來（extras.py）。繞了 %.1f 度" % math.degrees(a1 - a0))

# ───────── S4 搭第1箱型纜車上山（12 秒）：跟在一台車廂的後上方，沿鋼索往山頂 ─────────
g1 = np.array(LIFT["第1ゴンドラ"]["cable"], float); dg = cumlen(g1); LG = dg[-1]
d2 = g1[-1, :2] - g1[0, :2]; d2 /= np.linalg.norm(d2); side = np.array([-d2[1], d2[0]])      # 跟 04_建模.py 同一個定義
S4_U0, S4_U1 = 0.14, 0.60                                    # 被跟拍的車廂在鋼索上的位置（比例）
S4_SIDE = 0.5 * 6.0                                          # 上山那一條索：中心線往 side（上山方向的左手邊）3 m（gauge 6，跟 extras.py 的 UP_SIDE 一致）
u = S4_U0 + (S4_U1 - S4_U0) * (0.15 * sstep(T(360)) + 0.85 * T(360))
cab = at(g1, dg, u * LG)
back = at(g1, dg, (u - 0.017) * LG); ahead = at(g1, dg, (u + 0.065) * LG)      # 在車廂後面約 30 m，看前面約 110 m
loc = back + np.r_[side * (S4_SIDE + 8.0), 5.5][None, :]                       # 比被跟拍的車廂再外側 8 m、高過鋼索 5.5 m
add("S4", "搭第1箱型纜車上山", 12, loc, ahead + np.r_[side * S4_SIDE, -4.0][None, :], 26.0, ["標籤", "纜車_示意線", "滑道"],
    note="被跟拍的車廂：鋼索比例 %.2f→%.2f，偏中心線 %.1f m" % (S4_U0, S4_U1, S4_SIDE))
S4_CABIN = dict(lift="第1ゴンドラ", u=np.round(u, 5).tolist(), side_m=S4_SIDE)

# ───────── S5 B 區陡坡往下看（10 秒）：從山上沿視線往山腳推 ─────────
S5_KEY, S5_LOOK = np.array([-700.0, 130.0, 1150.0]), np.array([350.0, -30.0, 700.0])
dv = S5_LOOK - S5_KEY
k = sstep(T(300))
add("S5", "B 區陡坡往下看", 10, lerp(S5_KEY - dv * 0.20, S5_KEY + dv * 0.24, k), lerp(S5_LOOK, S5_LOOK, k), 28.0, ["標籤", "纜車_示意線"])

# ───────── S6 C 區（10 秒）：從東北側橫移，一直看著 C 區 ─────────
S6_KEY, S6_LOOK = np.array([1750.0, 1850.0, 1500.0]), np.array([180.0, 150.0, 770.0])
v = S6_LOOK[:2] - S6_KEY[:2]; v /= np.linalg.norm(v); perp = np.r_[v[1], -v[0], 0.0]
k = sstep(T(300))
add("S6", "C 區", 10, lerp(S6_KEY + perp * 330.0, S6_KEY - perp * 330.0, k), lerp(S6_LOOK, S6_LOOK, k), 30.0, ["標籤", "纜車_示意線"])

# ───────── S7 最長一滑：A6 接 C4（18 秒）：貼著雪道低飛，越飛越快 ─────────
route = np.array(COURSE["A6"]["pts"] + COURSE["C4"]["pts"][1:], float)
P = resample(route, 5.0); P[:, :2] = smooth(P[:, :2], 41)               # 水平方向抹平約 200 m，轉彎才不會抖
P = resample(P, 5.0); dP = cumlen(P); LP = dP[-1]
ground = zat(P[:, 0], P[:, 1]); gs = smooth(ground, 31)
AHEAD = 170.0
tt = T(540); s = (LP - AHEAD - 20.0) * (0.42 * tt + 0.58 * tt * tt)      # 起步慢、越來越快
hh = 36.0 - 8.0 * sstep(tt)                                             # 離地 36 m 降到 28 m（樹最高 17 m）
xy = at(P[:, :2], dP, s)
z = np.interp(s, dP, gs) + hh
z = np.maximum(z, zat(xy[:, 0], xy[:, 1]) + 27.0); z = smooth(z, 15); z = np.maximum(z, zat(xy[:, 0], xy[:, 1]) + 24.0)
loc = np.c_[xy, z]
lk = at(P[:, :2], dP, s + AHEAD); look = np.c_[lk, np.interp(s + AHEAD, dP, gs) + 4.0]; look = smooth(look, 9)
add("S7", "最長一滑 A6 接 C4", 18, loc, look, 22.0, ["標籤", "纜車_示意線"],
    note="路線模型長 %.0f m；速度 %.0f→%.0f m/s" % (LP, (s[1] - s[0]) * FPS, (s[-1] - s[-2]) * FPS))

# ───────── S8 基地（8 秒）：繞基地轉 ─────────
S8_KEY, S8_LOOK = np.array([1230.0, -560.0, 800.0]), np.array([760.0, -120.0, 655.0])
v = S8_KEY[:2] - S8_LOOK[:2]; R8 = float(np.linalg.norm(v)); A8 = math.atan2(v[1], v[0])
k = sstep(T(240)); aa = A8 + math.radians(-38.0) + math.radians(128.0) * k           # 從南南東繞到東北
xy = np.c_[S8_LOOK[0] + R8 * np.cos(aa), S8_LOOK[1] + R8 * np.sin(aa)]
z = np.maximum(np.full(240, S8_KEY[2]), smooth(zat(xy[:, 0], xy[:, 1]), 31) + 70.0)
add("S8", "基地", 8, np.c_[xy, z], lerp(S8_LOOK, S8_LOOK, k), 30.0, ["標籤", "纜車_示意線", "滑道"], note="繞了 128 度")

# ───────── S9 怎麼做的與結尾（8 秒）：同一個全景，冬季淡入夏季空照（兩種各算一次，後製疊化）─────────
k = sstep(T(240)); loc = lerp(S2_LOC, S2_LOC + (S1_KEY - S2_LOC) * 0.10, k)
add("S9A", "結尾（冬季）", 8, loc, lerp(S2_LOOK, S2_LOOK, k), 40.0, ["標籤", "纜車_示意線"])
add("S9B", "結尾（夏季空照）", 8, loc, lerp(S2_LOOK, S2_LOOK, k), 40.0, ["樹", "標籤", "纜車_示意線"], mat="地形_夏季空照")

ORDER = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9A", "S9B"]
# 畫面裡會動的東西的時間表（秒，從該段開頭算）。extras.py 照這個做動畫，做字卡.py 照這個對字。
FX = dict(
    s2=dict(t0={"滑道_初級": 1.0, "滑道_中級": 3.2, "滑道_上級": 5.4}, fade=0.8, stagger=0.12),      # 三種難度依序淡入，同一種裡一條接一條
    s3=dict(course_out=[0.2, 1.0],                                                              # 滑道顏色淡出
            order=["第1ゴンドラ", "第2ゴンドラ", "クワッドリフト", "第1ペアリフト", "第2ペアリフト"],
            t0=1.2, gap=1.5, draw=1.1))                                                         # 示意線從山腳畫到山頂
if __name__ == "__main__":
    out = os.path.join(HERE, "colab_job", "camera.json")
    json.dump(dict(fps=FPS, order=ORDER, shots=SHOTS, s4_cabin=S4_CABIN, fx=FX), open(out, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump([dict(name=L["name"], zh=L["zh"], kind=L["kind"], cable=L["cable"]) for L in F["lifts"]],
              open(os.path.join(HERE, "colab_job", "lifts.json"), "w", encoding="utf-8"), ensure_ascii=False)
    TR = np.load(os.path.join(BUILD, "trees.npy"))          # 每棵樹：x, y, 地面 z, 樹高, 半徑, 顏色
    print("寫出", out, os.path.getsize(out), "bytes")
    tot = 0
    for kk in ORDER:
        S = SHOTS[kk]; L = np.array(S["loc"]); K = np.array(S["look"])
        clr = L[:, 2] - zat(L[:, 0], L[:, 1])
        hit = 0                                               # 相機有幾格鑽進樹裡（樹當成圓錐，外加 2 m）
        if kk in ("S4", "S5", "S7", "S8"):
            for q in L:
                dd = np.hypot(TR[:, 0] - q[0], TR[:, 1] - q[1]); rel = (q[2] - TR[:, 2]) / TR[:, 3]
                hit += int(np.any((rel > -0.2) & (rel < 1.0) & (dd < TR[:, 4] * (1 - np.clip(rel, 0, 1)) + 2.0)))
        inside = (np.abs(L[:, 0]) < 1460) & (np.abs(L[:, 1]) < 1410)
        sp = np.linalg.norm(np.diff(L, axis=0), axis=1) * FPS
        tot += S["frames"] if kk != "S9B" else 0
        print("%-4s %-12s %4d 格｜相機離地最低 %6.0f m%s｜撞樹 %d 格｜速度 %5.0f–%5.0f m/s｜%s" % (
            kk, S["name"], S["frames"], clr[inside].min() if inside.any() else float("nan"),
            "" if inside.all() else "（部分在模型範圍外）", hit, sp.min(), sp.max(), S["note"]))
    print("全片 %d 格 = %.1f 秒（S9B 與 S9A 疊化，不另外算長度）" % (tot, tot / FPS))
