# -*- coding: utf-8 -*-
"""夏油高原的特例處理：OpenStreetMap 的資料和官方滑道圖對不上的地方，在這裡補。
流程/03_冬季貼圖與圖徵.py 會呼叫 courses()；沒有這個檔的雪場就直接照 OSM 的滑道用。
"""
import numpy as np


def courses(pistes, stations, cfg):
    """把 OSM 的滑道整理成官方的滑道清單。回傳 [{name, pts, note[, diff]}…]。"""
    out = []
    # 四人吊椅山頂站（兩個同名車站裡比較高的那個）
    qtop = np.array(max([s["xyz"] for s in stations if s["name"] == "クワッドリフト"], key=lambda q: q[2])[:2])
    for p in pistes:
        pts = p["pts"]
        name = p["name"]
        if name == "A6":
            # OSM 把 A6 和 C4 畫成同一條（合計約 3 km＝官方「最長滑走距離 2,980 m」）。
            # 切點選四人吊椅山頂站：切出來 A6 約 1,410 m、C4 約 1,600 m，和官方 1,410／1,570 m 吻合；
            # 若切在第2纜車山頂站會變成 852／2,175 m，對不上。
            arr = np.array([q[:2] for q in pts])
            k = int(np.argmin(np.linalg.norm(arr - qtop, axis=1)))
            if pts[0][2] < pts[-1][2]:        # 讓線從第1纜車山頂（高的那端）開始
                pts = pts[::-1]; k = len(pts) - 1 - k
            out.append({"name": "A6", "pts": pts[:k + 1], "note": "OSM way %d 前段" % p["id"]})
            out.append({"name": "C4", "pts": pts[k:], "note": "OSM way %d 後段（OSM 沒有獨立的 C4）" % p["id"]})
            continue
        if name is None:
            out.append({"name": "連絡道", "pts": pts, "diff": "easy", "note": "OSM 未命名，A1／A5 到纜車站的連絡段"})
            continue
        if name == "B1" and p["difficulty"] == "advanced":
            out.append({"name": "B1支線", "pts": pts, "diff": "intermediate", "note": "OSM 標 advanced 的 B1 短支線（通往第2纜車山麓站），官方 B1 是中級，照官方上色"})
            continue
        out.append({"name": name, "pts": pts, "note": "OSM way %d" % p["id"]})
    return out
