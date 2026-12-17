# -*- coding: utf-8 -*-
"""蔵王温泉介紹影片：算每一段鏡頭的相機路徑（每一格的位置、看向哪一點、鏡頭 mm），寫成 colab_job/camera.json。
用法：python3 -I 雪場/蔵王温泉/影片/鏡頭.py        只做數值計算，不算圖。會順便印出每段相機離地最低幾公尺、有沒有鑽進樹裡、主要滑道有沒有入鏡。
這支是蔵王自己的鏡頭腳本。蔵王比夏油、栂池大（官方：纜車 3 條、箱型纜車 1 條、吊椅 26 條），片子不照九段 94 秒，
拉長成十三段（Jerry 2026-12-16：片長照雪場規模，不用每支都剛好 94 秒）。跟九段片不一樣的地方：
  S4、S4B  搭兩段纜車到山頂（山麓線是往復式大車廂，山頂線是循環式車廂）
  S7、S7B、S7C  同一條路線從山頂飛到山麓，切成三段算（雲端一件 60 分鐘，一段太長算不完）；接點的畫面是連著的
  S6、S6B、S6C  山麓北側、中央高原、南側三個區各看一次
段名可以自己取，但 S1、S2、S3、S9A、S9B 不能改（共用的雲端腳本認這些名字）；其他段要的設定直接寫在每一段：
  hero（跟拍哪一台車廂）、near（近景，鋼索改細）、ribbon（滑道色帶保留幾成原色）、t0（車廂從第幾秒的位置開始動）。
片子裡的順序就是最下面的 ORDER。
座標：X 東、Y 北、Z 真實標高（m）。山頂（地蔵山頂站）在東南、溫泉街在西邊，雪面朝西。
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
for c in F["courses"]:                       # 支線／連絡道有的跟主滑道同名：只收主線（沒有 sub 的那一條）
    if not c.get("sub"):
        COURSE[c["name"]] = c
SUBCOURSE = {c["name"]: c for c in F["courses"] if c.get("sub") and c["name"] not in COURSE}      # 只有支線才有的名字（横倉のカベ）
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


def add(key, name, sec, loc, look, lens, hide, mat="地形_冬季", note="", **opt):
    """opt：hero、near、ribbon、t0（見檔頭）。"""
    n = int(round(sec * FPS)); loc = np.asarray(loc, float); look = np.asarray(look, float)
    lens = np.broadcast_to(np.asarray(lens, float), (n,)).copy()
    assert loc.shape == (n, 3) and look.shape == (n, 3), (key, loc.shape, look.shape, n)
    assert set(opt) <= {"hero", "near", "ribbon", "t0"}, opt
    SHOTS[key] = dict(name=name, frames=n, hide=hide, mat=mat, note=note, near=bool(opt.pop("near", False)), **opt,
                      loc=np.round(loc, 2).tolist(), look=np.round(look, 2).tolist(), lens=np.round(lens, 2).tolist())


# ───────── S1 開場飛入（8 秒）：從西邊高空沿直線推進，停在 S2 的鏡位 ─────────
S2_LOC, S2_LOOK, S2_LENS = np.array([-5600.0, -250.0, 3300.0]), np.array([150.0, -50.0, 1150.0]), 37.0
S1_KEY = S2_LOC + (S2_LOC - S2_LOOK) / np.linalg.norm(S2_LOC - S2_LOOK) * 2600.0 + np.array([0.0, 0.0, 500.0])
S1_FAR = S2_LOC + (S1_KEY - S2_LOC) * 1.9
k = ease_out(T(240), 2.0)
add("S1", "開場飛入", 8, lerp(S1_FAR, S2_LOC, k), lerp([200.0, -30.0, 1170.0], S2_LOOK, k), 58.0 + (S2_LENS - 58.0) * k,
    ["標籤", "纜車_示意線", "滑道"])

# ───────── S2 全景與數字（10 秒）：定鏡，慢慢左搖（鏡頭朝東，左邊是北）─────────
S2_END_LOOK = np.array([150.0, 150.0, 1150.0])
k = sstep(T(300))
add("S2", "全景與數字", 10, lerp(S2_LOC, S2_LOC, k), lerp(S2_LOOK, S2_END_LOOK, k), S2_LENS + 2.0 * k, ["標籤", "纜車_示意線"],
    note="滑道依初級、中級、上級三種顏色浮出來（extras.py）")

# ───────── S3 纜車（12 秒）：接著 S2 的結尾，繞著雪場往西南轉，纜車照官方的六種一組一組畫出來 ─────────
S3_LOC, S3_LOOK = np.array([-3000.0, -4700.0, 3400.0]), np.array([200.0, -100.0, 1150.0])
piv = S3_LOOK[:2]
(r0, a0), (r1, a1) = polar(S2_LOC, piv), polar(S3_LOC, piv)
k = sstep(T(360)); rr = r0 + (r1 - r0) * k; aa = a0 + (a1 - a0) * k
loc = np.stack([piv[0] + rr * np.cos(aa), piv[1] + rr * np.sin(aa), S2_LOC[2] + (S3_LOC[2] - S2_LOC[2]) * k], axis=1)
add("S3", "纜車", 12, loc, lerp(S2_END_LOOK, S3_LOOK, k), (S2_LENS + 2.0) + (42.0 - S2_LENS - 2.0) * k, ["標籤"],
    note="滑道顏色先淡出，纜車一組一組畫出來（extras.py）。繞了 %.1f 度" % math.degrees(a1 - a0))


# ───────── S4、S4B 搭兩段纜車上山（各 10 秒）：跟在一台車廂的後上方，沿鋼索往山頂 ─────────
def ride(key, name, lift, u0, u1, gauge, back, out, up, fwd, drop, note):
    """跟拍 lift 的第 0 台車廂：車廂在鋼索上的比例 u0→u1；相機在車廂後面 back m、再往外側 out m、高過鋼索 up m，
    看車廂前面 fwd m、鋼索下面 drop m 的地方。"""
    g = np.array(LIFT[lift]["cable"], float); dg = cumlen(g); LG = dg[-1]
    d2 = g[-1, :2] - g[0, :2]; d2 /= np.linalg.norm(d2); side = np.array([-d2[1], d2[0]])        # 跟 04_建模.py 同一個定義
    S = 0.5 * gauge                                             # 上山那一條索：中心線往 side（上山方向的左手邊）半個索距（跟 extras.py 的 UP_SIDE 一致）
    u = u0 + (u1 - u0) * (0.15 * sstep(T(300)) + 0.85 * T(300))
    b = at(g, dg, u * LG - back); ahead = at(g, dg, u * LG + fwd)
    add(key, name, 10, b + np.r_[side * (S + out), up][None, :], ahead + np.r_[side * S, -drop][None, :], 26.0, ["標籤", "纜車_示意線", "滑道"],
        note="%s：鋼索比例 %.2f→%.2f（%.0f m），偏中心線 %.1f m。%s" % (lift, u0, u1, (u1 - u0) * LG, S, note),
        near=True, hero=dict(lift=lift, u=np.round(u, 5).tolist(), side_m=S))


ride("S4", "搭山麓線上山", "蔵王ロープウェイ山麓線", 0.30, 0.62, 8.0, 34.0, 8.0, 6.0, 80.0, 7.0, "往復式：下山那台在全線一半的地方迎面交會")
ride("S4B", "搭山頂線到山頂", "蔵王ロープウェイ山頂線", 0.48, 0.88, 6.0, 30.0, 8.0, 5.5, 110.0, 4.0, "循環式車廂（照 OpenStreetMap 的標法畫）")

# ───────── S7、S7B、S7C 從山頂一路飛到山麓（各 10 秒，畫面連著）：貼著雪道低飛 ─────────
RUN = ["ザンゲ坂コース", "樹氷原コース", "ユートピアゲレンデ", "百万人ゲレンデ", "横倉ゲレンデ"]
seg = [np.array(COURSE[n]["pts"], float) for n in RUN]
for a, b in zip(seg[:3], seg[1:4]):                             # 前四條頭尾相接（同一個點）
    assert np.linalg.norm(a[-1] - b[0]) < 5.0, (a[-1], b[0])
GAP = float(np.linalg.norm(seg[3][-1, :2] - seg[4][0, :2]))     # 百万人的底到横倉的頂：OpenStreetMap 沒有線，直線接過去（假設）
route = np.concatenate(seg); route = route[np.r_[True, np.linalg.norm(np.diff(route, axis=0), axis=1) > 0.5]]
RUN_END = np.cumsum([cumlen(s)[-1] for s in seg]) + np.r_[0, 0, 0, 0, GAP]       # 每一條滑道結束時，路線累計幾公尺（接點那段算進横倉）
P = resample(route, 5.0); P[:, :2] = smooth(P[:, :2], 41)               # 水平方向抹平約 200 m，轉彎才不會抖
P = resample(P, 5.0); dP = cumlen(P); LP = dP[-1]
ground = zat(P[:, 0], P[:, 1]); gs = smooth(ground, 31)
AHEAD = 170.0; N7 = 900
tt = T(N7); s = (LP - AHEAD - 20.0) * (0.80 * tt + 0.20 * tt * tt)      # 起步稍慢、後面稍快
hh = 38.0 - 8.0 * sstep(tt)                                             # 離地 38 m 降到 30 m（樹最高 17 m）
xy = at(P[:, :2], dP, s)
z = np.interp(s, dP, gs) + hh
z = np.maximum(z, zat(xy[:, 0], xy[:, 1]) + 28.0); z = smooth(z, 15); z = np.maximum(z, zat(xy[:, 0], xy[:, 1]) + 25.0)
loc = np.c_[xy, z]
lk = at(P[:, :2], dP, s + AHEAD); look = np.c_[lk, np.interp(s + AHEAD, dP, gs) + 4.0]; look = smooth(look, 9)
S7_PASS = [float(np.searchsorted(s, e * LP / RUN_END[-1])) / FPS for e in RUN_END[:-1]]     # 相機飛過每一條滑道終點大約是第幾秒（路線抹平後短一點，照比例換算）
for i, (kk, nm) in enumerate([("S7", "從山頂往下（上段）"), ("S7B", "從山頂往下（中段）"), ("S7C", "從山頂往下（下段）")]):
    a, b = i * 300, (i + 1) * 300
    add(kk, nm, 10, loc[a:b], look[a:b], 22.0, ["標籤", "纜車_示意線"], near=True, ribbon=0.55, t0=i * 10.0,
        note="整條路線模型長 %.0f m（其中百万人→横倉 %.0f m 是直線接的）；這一段 %.0f→%.0f m，速度 %.0f→%.0f m/s" % (
            LP, GAP, s[a], s[b - 1], (s[a + 1] - s[a]) * FPS, (s[b - 1] - s[b - 2]) * FPS))

# ───────── S5 上級：横倉のカベ（10 秒）：從坡下西側繞到正面，仰看整面牆 ─────────
# 第一版是從坡頂沿著坡面往下看，視線跟坡面平行，整面牆被壓成一小段，看不出陡；改成從坡下往上看（抽小圖後改的）。
ch = np.array(SUBCOURSE["横倉のカベ"]["pts"], float)
S5_LOOK = ch[len(ch) // 3] + np.array([0.0, 0.0, 4.0])                   # 最陡那一段的中間
dv0 = ch[-1, :2] - ch[0, :2]; dv0 /= np.linalg.norm(dv0); west = np.r_[-dv0[1], dv0[0]]     # dv0＝往坡下（東北）；west＝坡的左手邊（西北）
k = sstep(T(300)); aa = np.radians(S5_A0 := 62.0) + np.radians(12.0 - S5_A0) * k; S5_R = 300.0 - 40.0 * k
xy = S5_LOOK[None, :2] + (np.cos(aa) * S5_R)[:, None] * dv0[None, :] + (np.sin(aa) * S5_R)[:, None] * west[None, :]
z = np.maximum(S5_LOOK[2] + 2.0 + 26.0 * k, smooth(zat(xy[:, 0], xy[:, 1]), 31) + 40.0)
add("S5", "上級 横倉のカベ", 10, np.c_[xy, z], lerp(S5_LOOK, S5_LOOK, k), 32.0, ["標籤", "纜車_示意線"], near=True, note="從坡下繞了 50 度，往上看")


# ───────── S6、S6B、S6C 三個區（各 9 秒）：橫移，一直看著那一片 ─────────
def area(key, name, cam_key, look_pt, half, lens, note=""):
    cam_key, look_pt = np.asarray(cam_key, float), np.asarray(look_pt, float)
    v = look_pt[:2] - cam_key[:2]; v /= np.linalg.norm(v); perp = np.r_[v[1], -v[0], 0.0]
    k = sstep(T(270))
    add(key, name, 9, lerp(cam_key + perp * half, cam_key - perp * half, k), lerp(look_pt, look_pt, k), lens, ["標籤", "纜車_示意線"], note=note)


area("S6", "山麓北側（溫泉街旁）", [-2300.0, 950.0, 1480.0], [-500.0, 950.0, 960.0], 330.0, 28.0)
area("S6B", "中央高原", [-700.0, 1250.0, 2100.0], [950.0, 600.0, 1290.0], 330.0, 28.0)
area("S6C", "南側（黒姫、大森）", [-900.0, 1300.0, 2400.0], [-800.0, -1150.0, 1050.0], 330.0, 32.0)

# ───────── S8 溫泉街（8 秒）：在西邊繞著溫泉街轉，背景是雪場 ─────────
S8_LOOK = np.array([-880.0, 680.0, 870.0]); R8 = 640.0
k = sstep(T(240)); aa = math.radians(235.0) - math.radians(110.0) * k                  # 從西南邊繞到西北邊
xy = np.c_[S8_LOOK[0] + R8 * np.cos(aa), S8_LOOK[1] + R8 * np.sin(aa)]
z = np.maximum(np.full(240, 1000.0), smooth(zat(xy[:, 0], xy[:, 1]), 31) + 110.0)
add("S8", "溫泉街", 8, np.c_[xy, z], lerp(S8_LOOK, S8_LOOK, k), 30.0, ["標籤", "纜車_示意線", "滑道"], note="繞了 110 度", near=True)

# ───────── S9 怎麼做的與結尾（8 秒）：同一個全景，冬季淡入空照（兩種各算一次，後製疊化）─────────
k = sstep(T(240)); loc = lerp(S2_LOC, S2_LOC + (S1_KEY - S2_LOC) * 0.10, k)
add("S9A", "結尾（冬季）", 8, loc, lerp(S2_LOOK, S2_LOOK, k), S2_LENS, ["標籤", "纜車_示意線"])
add("S9B", "結尾（空照）", 8, loc, lerp(S2_LOOK, S2_LOOK, k), S2_LENS, ["樹", "標籤", "纜車_示意線"], mat="地形_夏季空照")

ORDER = ["S1", "S2", "S3", "S4", "S4B", "S7", "S7B", "S7C", "S5", "S6", "S6B", "S6C", "S8", "S9A", "S9B"]      # 片子裡的順序
assert set(ORDER) == set(SHOTS)
# ───────── 畫面裡會動的東西的時間表（秒，從該段開頭算）。extras.py 照這個做動畫，做字卡.py 照這個對字 ─────────
# S3 的六組照官方的分法（設定.json 官方規格：ロープウェイ 3 基、ケーブル 1 基、リフト 26 基＝クワッド 4、トリプル 2、ペア 18、シングル 2）。
# 官方把並排的 A・B 線算兩條，模型只畫一條，所以畫面上的線比字卡上的條數少：雙人吊椅畫 15 條、單人吊椅畫 1 條。
ROPEWAY = ["蔵王ロープウェイ山麓線", "蔵王ロープウェイ山頂線", "蔵王中央ロープウェイ"]
CABLE = ["スカイケーブル"]
OFFICIAL = dict(quad=4, triple=2, pair=18, single=2)
GROUPS = [ROPEWAY, CABLE]; LABELS = ["纜車（ロープウェイ）　3 條", "箱型纜車（スカイケーブル）　1 條"]
for kind, zh in (("quad", "四人吊椅"), ("triple", "三人吊椅"), ("pair", "雙人吊椅"), ("single", "單人吊椅")):
    names = [L["name"] for L in F["lifts"] if L["kind"] == kind]
    twin = sum(("AB" in n) or ("A・B" in n) for n in names)                # 並排的 A・B 線
    assert len(names) + twin == OFFICIAL[kind], (kind, len(names), twin)   # 模型畫的＋並排的＝官方條數
    GROUPS.append(names); LABELS.append("%s　%d 條" % (zh, OFFICIAL[kind]))
assert sorted(sum(GROUPS, [])) == sorted(LIFT), "有纜車沒分到組"
FX = dict(
    s2=dict(t0={"滑道_初級": 1.0, "滑道_中級": 3.2, "滑道_上級": 5.4}, fade=0.8, stagger=0.03),      # 三種難度依序淡入，同一種裡一條接一條
    s3=dict(course_out=[0.2, 1.0], order=GROUPS, labels=LABELS, t0=1.2, gap=1.5, draw=1.1, stagger=0.1))   # 示意線從山腳畫到山頂


def in_frame(S, i, pts):
    """第 i 格，pts 這些點有幾成在畫面裡（16:9，底片寬 36 mm）。"""
    L = np.array(S["loc"][i]); K = np.array(S["look"][i]); f = K - L; f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); u = np.cross(r, f)
    v = np.asarray(pts, float) - L; d = v @ f
    nx = (v @ r) / d * S["lens"][i] / 18.0; ny = (v @ u) / d * S["lens"][i] / 10.125
    return float(np.mean((d > 0) & (np.abs(nx) < 0.96) & (np.abs(ny) < 0.94)))


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "colab_job"), exist_ok=True)
    out = os.path.join(HERE, "colab_job", "camera.json")
    json.dump(dict(fps=FPS, order=ORDER, shots=SHOTS, fx=FX), open(out, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump([dict(name=L["name"], zh=L["zh"], kind=L["kind"], cable=L["cable"], stop="休止" in L["zh"]) for L in F["lifts"]],
              open(os.path.join(HERE, "colab_job", "lifts.json"), "w", encoding="utf-8"), ensure_ascii=False)
    TR = np.load(os.path.join(BUILD, "trees.npy"))          # 每棵樹：x, y, 地面 z, 樹高, 半徑, 顏色
    print("寫出", out, os.path.getsize(out), "bytes")
    print("S3 的字：", LABELS, "｜每組畫幾條：", [len(g) for g in GROUPS])
    print("S7 飛過每條滑道終點的時間（秒，從 S7 開頭算）：", ["%s %.1f" % (n, t) for n, t in zip(RUN, S7_PASS)])
    tot = 0
    for kk in ORDER:
        S = SHOTS[kk]; L = np.array(S["loc"]); K = np.array(S["look"])
        clr = L[:, 2] - zat(L[:, 0], L[:, 1])
        hit = 0                                               # 相機有幾格鑽進樹裡（樹當成圓錐，外加 2 m）
        if S["near"]:
            for q in L:
                dd = np.hypot(TR[:, 0] - q[0], TR[:, 1] - q[1]); rel = (q[2] - TR[:, 2]) / TR[:, 3]
                hit += int(np.any((rel > -0.2) & (rel < 1.0) & (dd < TR[:, 4] * (1 - np.clip(rel, 0, 1)) + 2.0)))
        inside = (L[:, 0] > meta["XMIN"]) & (L[:, 0] < meta["XMAX"]) & (L[:, 1] > meta["YMIN"]) & (L[:, 1] < meta["YMAX"])
        sp = np.linalg.norm(np.diff(L, axis=0), axis=1) * FPS
        tot += S["frames"] if kk != "S9B" else 0
        print("%-4s %-14s %4d 格｜相機離地最低 %6.0f m%s｜撞樹 %d 格｜速度 %5.0f–%5.0f m/s｜%s" % (
            kk, S["name"], S["frames"], clr[inside].min() if inside.any() else float("nan"),
            "" if inside.all() else "（部分在模型範圍外）", hit, sp.min(), sp.max(), S["note"]))
    print("全片 %d 格 = %.1f 秒（S9B 與 S9A 疊化，不另外算長度）" % (tot, tot / FPS))
    # 取景檢查：每一段的頭、中、尾三格，下面這些東西有幾成在畫面裡
    ALLC = np.concatenate([np.array(c["pts"], float) for c in F["courses"]]); ALLL = np.concatenate([np.array(L["cable"], float) for L in F["lifts"]])
    BLD = np.array([np.mean(np.array(b["pts"], float), axis=0) for b in F["buildings"]])
    town = BLD[(np.abs(BLD[:, 0] + 880) < 400) & (np.abs(BLD[:, 1] - 680) < 450)]
    WHAT = {"S1": [("全部滑道", ALLC)], "S2": [("全部滑道", ALLC), ("全部纜車", ALLL)], "S3": [("全部纜車", ALLL)], "S9A": [("全部滑道", ALLC)],
            "S5": [("横倉のカベ", ch)],
            "S6": [(n, np.array(COURSE[n]["pts"])) for n in ("竜山ゲレンデ", "上の台ゲレンデ", "サンライズゲレンデ", "中森ゲレンデ")],
            "S6B": [(n, np.array(COURSE[n]["pts"])) for n in ("中央ゲレンデ", "ダイヤモンドバレーゲレンデ", "ハーネンカムA・Bコース", "大平コース", "菖蒲沼ゲレンデ", "パラダイスゲレンデ")],
            "S6C": [(n, np.array(COURSE[n]["pts"])) for n in ("黒姫ゲレンデ", "黒姫スーパージャイアントコース", "大森ゲレンデ", "大森ジャイアントコース")],
            "S8": [("溫泉街建築", town)]}
    for kk, items in WHAT.items():
        S = SHOTS[kk]; n = S["frames"]
        print("取景 %-4s" % kk, "｜".join("%s %s" % (nm, "/".join("%d%%" % round(100 * in_frame(S, i, p)) for i in (0, n // 2, n - 1))) for nm, p in items))
