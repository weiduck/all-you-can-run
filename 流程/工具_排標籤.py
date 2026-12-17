"""幫一座雪場的滑道、纜車標籤找不互相擋到的位置（照主相機的畫面算）。
用法：python3 -I 流程/工具_排標籤.py <雪場名稱> [--寫入]
不加 --寫入＝只印出建議；加了＝寫進 設定.json「建模」的 滑道標籤位置／滑道標籤桿高／纜車標籤位置／纜車標籤桿高，
之後重跑 04_建模.py 才會生效。纜車標籤位置已經寫 null（不掛標籤）的會保留。
標籤多、擠在一起的雪場才需要跑；排完還是要出一張圖用眼睛看。
"""
import json, os, sys
sys.path.append("/Users/jerry/Library/Python/3.9/lib/python/site-packages")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import resort

av = [a for a in sys.argv[1:] if not a.startswith("--")]
WRITE = "--寫入" in sys.argv
R = resort.load(av[0] if av else None)
B = R.cfg.get("建模", {})
F = json.load(open(os.path.join(R.build, "圖徵.json"), encoding="utf-8"))
m = json.load(open(os.path.join(R.build, "meta.json"), encoding="utf-8"))
H = np.load(os.path.join(R.build, "height.npy"))
XMIN, YMIN, STEP = m["XMIN"], m["YMIN"], m["STEP"]
W, HH = 2400, 1500
LS = float(B.get("標籤倍率", 1.0))
cams = [c for c in B.get("相機", []) if not c.get("正上方")]
if not cams:
    sys.exit("設定.json「建模」→「相機」還沒寫主相機，沒辦法算畫面位置。")
cam = ([c for c in cams if c.get("主相機")] or cams)[0]
C = np.array(cam["位置"], float); T = np.array(cam["看向"], float)
f = T - C; f /= np.linalg.norm(f)
r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); u = np.cross(r, f)
FP = cam.get("鏡頭", 35.0) / 36.0 * W


def zat(x, y):
    fx = min(max((x - XMIN) / STEP, 0), H.shape[1] - 1.001); fy = min(max((y - YMIN) / STEP, 0), H.shape[0] - 1.001)
    x0, y0 = int(fx), int(fy); tx, ty = fx - x0, fy - y0
    return float((H[y0, x0] * (1 - tx) + H[y0, x0 + 1] * tx) * (1 - ty) + (H[y0 + 1, x0] * (1 - tx) + H[y0 + 1, x0 + 1] * tx) * ty)


def box(p, text, size):
    """標籤在主相機畫面上的方框（像素）：x0, y0, x1, y1。字寬是估的。"""
    v = np.array(p, float) - C; d = float(v @ f)
    cx, cy = W / 2 + float(v @ r) / d * FP, HH / 2 - float(v @ u) / d * FP
    tw = sum(1.0 if ord(ch) > 0x2E7F else 0.3 if ch in " ," else 0.56 for ch in text) * size
    w = (max(tw, size * 0.8) + size * 0.7) * FP / d; h = size * 1.45 * FP / d
    return [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]


def hit(a, b, pad=6):
    return a[0] < b[2] + pad and b[0] < a[2] + pad and a[1] < b[3] + pad and b[1] < a[3] + pad


placed = [[0, 0, 1000, 190], [0, HH - 130, 1500, HH], [W - 760, HH - 110, W, HH]]     # 標題、資料來源、圖例佔掉的位置
FR = (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.12, 0.88)
UP = (1.0, 1.6, 2.3, 3.0)
out = {"滑道標籤位置": {}, "滑道標籤桿高": {}, "纜車標籤位置": {}, "纜車標籤桿高": {}}
fail = []


def place(kind, name, text, size, pole0, at_fn):
    best = None
    for k in UP:
        for at in FR:
            x, y, z = at_fn(at)
            b = box((x, y, z + pole0 * k * LS), text, size * LS)
            n = sum(hit(b, q) for q in placed) + (0 if (20 < b[0] and b[2] < W - 20 and 20 < b[1] and b[3] < HH - 20) else 5)
            if best is None or n < best[0]:
                best = (n, at, k, b)
            if n == 0:
                break
        if best[0] == 0:
            break
    n, at, k, b = best
    placed.append(b)
    out[kind + "標籤位置"][name] = at
    if k != 1.0:
        out[kind + "標籤桿高"][name] = round(pole0 * k, 1)
    if n:
        fail.append(name)


for c in sorted([c for c in F["courses"] if not c.get("sub")], key=lambda c: -c["model_len"]):
    place("滑道", c["name"], c["name"], 40.0, 55.0, lambda at, c=c: c["pts"][int(len(c["pts"]) * at)])
OLD = B.get("纜車標籤位置", {})
for L in sorted(F["lifts"], key=lambda L: -L["model_len"]):
    if L["name"] in OLD and OLD[L["name"]] is None:
        out["纜車標籤位置"][L["name"]] = None
        continue
    txt = "%s  %s m" % (L["zh"], format(L["official_len"], ",")) if L["official_len"] else "%s  約 %s m" % (L["zh"], format(round(L["model_len"]), ","))
    a, b = np.array(L["cable"][0]), np.array(L["cable"][-1])

    def at_fn(at, a=a, b=b):
        q = a * (1 - at) + b * at
        return q[0], q[1], zat(q[0], q[1])
    place("纜車", L["name"], txt, 27.0, 95.0, at_fn)

print(json.dumps(out, ensure_ascii=False, indent=1))
print("還是會擋到的：%s" % ("、".join(fail) or "沒有"))
if WRITE:
    p = os.path.join(R.dir, "設定.json")
    cfg = json.load(open(p, encoding="utf-8"))
    cfg.setdefault("建模", {}).update(out)
    json.dump(cfg, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("已寫進", p)
