# -*- coding: utf-8 -*-
"""栂池高原的特例處理：把 OpenStreetMap 的 36 條滑道線整理成官方的 12 條。
流程/03_冬季貼圖與圖徵.py 會呼叫 courses()。

OSM 的滑道名稱是英文（Champion Slope…）或沒有名字，官方名稱是日文；
對照靠位置（在哪條纜車旁）和長度，依據寫在每一條後面。sub＝同一片雪面的支線或連絡道，
模型裡畫窄一點的色帶、不掛標籤；遊戲裡不列進出發清單。
"""
import numpy as np

# 官方名稱: (OSM way id 由上往下接, 依據)
MAIN = [
    ("馬の背コース", [454687718], "OSM: Uma-no-se Course"),
    ("チャンピオンゲレンデ", [454687723], "OSM: Champion Slope"),
    ("栂の森ゲレンデ", [454687704], "OSM: Tsuga-no-mori Slope"),
    ("ハンの木ゲレンデ", [454687705, 454687709, 454687715], "OSM: Han-no-ki Green Slope＋Han-no-ki Slope＋沿ハンの木第1クワッド的未命名線，切在第1クワッド山麓站；"
     "官方 3,000 m、平均 12° 換算落差約 620 m，要滑到山麓才對得上（推定）"),
    ("白樺ゲレンデ", [454687720], "OSM: Shirakaba Slope"),
    ("丸山ゲレンデ", [454687714], "OSM 未命名；沿丸山第1クワッド、長度接近官方 700 m（推定）"),
    ("林道コース", [127842729], "OSM 未命名；樹林裡的之字路，長度接近官方 6,600 m（推定）"),
    ("鐘の鳴る丘第2ゲレンデ", [454687717], "OSM 未命名；丸山南側、ロマンスリフト上方，長度接近官方 890 m（推定）"),
    ("鐘の鳴る丘ゲレンデ", [546862554], "OSM: 鐘の鳴る丘ゲレンデ（沿スカイライナーIII 的那一條）"),
    ("からまつゲレンデ", [454687727], "OSM: Karamatsu Slope"),
    ("親の原ゲレンデ", [454687728], "OSM: Oya-no-hara Slope"),
    ("御殿場コース", [1453336415], "OSM 未命名；起點在栂の森、つが第2ペア下方，長度接近官方 1,100 m（推定）"),
]
HANNOKI_END = (685.0, -334.0)        # ハンの木第1クワッド山麓站（模型座標，取自 OSM 纜車線的端點）

# 支線：way id: (歸在哪條官方滑道底下, 難度；None＝照 OSM)
SUB = {
    454687712: ("鐘の鳴る丘ゲレンデ", None), 546862552: ("鐘の鳴る丘ゲレンデ", None), 546862553: ("鐘の鳴る丘ゲレンデ", None),
    1453331611: ("丸山ゲレンデ", "intermediate"),
    454687725: ("チャンピオンゲレンデ", None),          # 繞過陡坡的中級線
    454687708: ("ハンの木ゲレンデ", None),              # 通往ハンの木第3クワッド山麓站
    546862555: ("栂の森ゲレンデ", None),                # つが第1ペア（本季休止）那一側
    454687707: ("地形公園", None), 454687706: ("地形公園", None),   # OSM: Intermediate／Advanced Terrain Park
}


def _hi2lo(pts):
    return pts if pts[0][2] >= pts[-1][2] else pts[::-1]


def _chain(ways):
    """把幾條線由上往下接起來：每次接在兩條線最靠近的那一對點。回傳 (接好的線, 最後一條從第幾點接上)"""
    out = _hi2lo(ways[0]); j = 0
    for w in ways[1:]:
        w = _hi2lo(w)
        a = np.array([q[:2] for q in out]); b = np.array([q[:2] for q in w])
        d = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
        i, j = np.unravel_index(int(np.argmin(d)), d.shape)
        print("  接線：前一條第 %d/%d 點 → 下一條第 %d/%d 點，相距 %.0f m" % (i, len(out) - 1, j, len(w) - 1, d[i, j]))
        out = out[:i + 1] + w[j:]
    return out, j


def courses(pistes, stations, cfg):
    by = {p["id"]: p for p in pistes}
    used = set(); out = []; tail = None
    for name, ids, why in MAIN:
        pts, j = _chain([by[i]["pts"] for i in ids])
        if name == "ハンの木ゲレンデ":
            a = np.array([q[:2] for q in pts])
            k = int(np.argmin(np.linalg.norm(a - np.array(HANNOKI_END), axis=1)))
            tail = pts[k:]                       # 第1クワッド山麓站以下的那一段另外算支線
            pts = pts[:k + 1]
        used.update(ids)
        out.append({"name": name, "pts": pts, "note": "OSM way %s；%s" % ("＋".join(str(i) for i in ids), why)})
    if tail and len(tail) > 1:
        out.append({"name": "未命名滑道", "pts": tail, "diff": "easy", "sub": True, "note": "OSM way 454687715 在ハンの木第1クワッド山麓站以下的那一段"})
    for p in pistes:
        if p["id"] in used:
            continue
        name, diff = SUB.get(p["id"], ("未命名滑道", None))
        out.append({"name": name, "pts": p["pts"], "diff": diff or p.get("difficulty") or "easy", "sub": True,
                    "note": "OSM way %d（%s）%s" % (p["id"], p["name"] or "未命名", "" if p.get("difficulty") or diff else "；OSM 沒標難度，當初級（假設）")})
    return out
