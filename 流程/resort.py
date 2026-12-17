# -*- coding: utf-8 -*-
"""共用：找出一座雪場的資料夾、讀它的設定檔。

每支腳本的第一個參數都是雪場名稱（＝ 雪場/ 底下的資料夾名，例如 夏油高原）。
一座雪場一個資料夾：雪場/<名稱>/設定.json（必要）、特例.py（選用）、data/、build/、模型檔、預覽圖/、影片/、內容.json（網頁上的介紹文字）。

用 python3 -I 跑的腳本不會自動把腳本所在的資料夾加進模組路徑，所以每支腳本開頭都自己加：
    sys.path.insert(0, <專案>/流程)
"""
import importlib.util, json, os, sys
sys.dont_write_bytecode = True                                         # 不在專案裡留 __pycache__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # 專案根目錄
RESORTS = os.path.join(ROOT, "雪場")


def names():
    """已經有設定檔的雪場名稱。"""
    if not os.path.isdir(RESORTS):
        return []
    return sorted(n for n in os.listdir(RESORTS) if os.path.isfile(os.path.join(RESORTS, n, "設定.json")))


class Resort:
    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(RESORTS, name)
        p = os.path.join(self.dir, "設定.json")
        if not os.path.isfile(p):
            sys.exit("找不到雪場「%s」的設定檔（%s）。現有的雪場：%s" % (name, p, "、".join(names()) or "還沒有"))
        self.cfg = json.load(open(p, encoding="utf-8"))
        self.code = self.cfg.get("代號", "resort")                       # 英數代號：雲端工作名稱、暫存檔名用
        self.data = os.path.join(self.dir, "data")
        self.build = os.path.join(self.dir, "build")
        self.blend = os.path.join(self.dir, self.cfg.get("模型檔", name + ".blend"))
        self.previews = os.path.join(self.dir, "預覽圖")
        self.film = os.path.join(self.dir, "影片")

    def bbox(self):
        """模型範圍：南、北、西、東（度）。"""
        b = self.cfg["範圍"]
        return b["南"], b["北"], b["西"], b["東"]

    def special(self):
        """這座雪場自己的特例處理（雪場/<名稱>/特例.py）；沒有這個檔就回傳 None。"""
        return self.module("特例.py")

    def module(self, relpath):
        """把雪場資料夾裡的一支 .py 當模組載入（例如 影片/腳本.py）；沒有這個檔就回傳 None。"""
        p = os.path.join(self.dir, relpath)
        if not os.path.isfile(p):
            return None
        spec = importlib.util.spec_from_file_location("resort_" + self.code + "_" + str(abs(hash(relpath)) % 10 ** 6), p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


def load(name=None):
    """讀一座雪場。沒給名稱時：只有一座就用那一座，不然列出清單請你指定。"""
    if not name:
        have = names()
        if len(have) == 1:
            return Resort(have[0])
        sys.exit("請在指令後面加雪場名稱。現有的雪場：%s" % ("、".join(have) or "還沒有"))
    return Resort(name)


def arg(argv=None, i=0):
    """從指令參數拿雪場名稱（第 i 個不是 -- 開頭的參數）。"""
    av = [a for a in (sys.argv[1:] if argv is None else argv) if not a.startswith("--")]
    return load(av[i] if len(av) > i else None)
