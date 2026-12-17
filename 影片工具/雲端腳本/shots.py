# -*- coding: utf-8 -*-
"""介紹影片：各段鏡頭。相機路徑由 雪場/<名稱>/影片/鏡頭.py 算好存在 camera.json（每一格的位置、看向哪一點、鏡頭 mm），
這個檔只負責讀進來給 render.py 用。要改鏡頭：改 鏡頭.py 再重跑，不要改這裡。
座標：X 東、Y 北、Z 真實標高（m）。cam(t)：t 從 0 到 1，回傳 (相機位置, 看向哪一點, 鏡頭 mm)。
"""
import os, json
HERE = os.path.dirname(os.path.abspath(__file__))
_C = json.load(open(os.path.join(HERE, 'camera.json'), encoding='utf-8'))
FPS = _C['fps']; ORDER = _C['order']; S4_CABIN = _C.get('s4_cabin'); FX = _C.get('fx', {})


def _opt(k, S):
    """每一段可以自己帶的設定。camera.json 沒寫就照九段片的老規矩（夏油、栂池）：S4 跟拍、S4/S5/S7/S8 是近景、S7 色帶調淡。
    片子不只九段時（蔵王温泉，2026-12-16 起）在 鏡頭.py 的每一段直接寫：
      hero    這一段跟拍哪一台車廂：{lift: 纜車名, u: [每一格在鋼索上的比例…], side_m}
      near    近景：鋼索改細
      ribbon  近看時滑道色帶保留幾成原色
      t0      這一段的車廂從第幾秒的位置開始動（同一條路線切成幾段算時，接點的吊椅才不會跳）"""
    return dict(hero=S.get('hero', S4_CABIN if k == 'S4' else None), near=bool(S.get('near', k in ('S4', 'S5', 'S7', 'S8'))),
                ribbon=S.get('ribbon', 0.55 if k == 'S7' else None), t0=float(S.get('t0', 0.0)))


def _cam(S):
    n = S['frames']

    def f(t):
        i = min(n - 1, max(0, int(round(t * (n - 1)))))
        return tuple(S['loc'][i]), tuple(S['look'][i]), S['lens'][i]
    return f


SHOTS = {k: dict(name=S['name'], frames=S['frames'], cam=_cam(S), hide=S['hide'], mat=S['mat'], **_opt(k, S)) for k, S in _C['shots'].items()}
