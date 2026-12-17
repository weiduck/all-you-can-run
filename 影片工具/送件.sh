#!/bin/bash
# 介紹影片：把模型壓一份進工作夾、重算鏡頭、放進共用的雲端腳本，照設定檔送雲端佇列算圖（不在本機算）。
# 用法：bash 影片工具/送件.sh <雪場名稱> <設定名> [工作名稱]
#       bash 影片工具/送件.sh <雪場名稱> <設定名> --只準備      只把工作夾備好，不送件（檢查用、本機抽圖用）
#   設定檔在 雪場/<名稱>/影片/送件設定/<設定名>.json；成品會出現在 雲端硬碟/ColabJobs/<工作ID>/
#   工作夾是 雪場/<名稱>/影片/colab_job/：每次送件都重新組（模型、鏡頭、設定、雲端腳本），裡面的 .py 是複本，要改請改 影片工具/雲端腳本/。
# 夏油高原現有的設定：
#   動態分鏡   960×540、疊字卡和旁白稿的九段粗剪（12/15 交給 Jerry 看節奏的那支）
#   補強試算   1080p、近景補強（三層樹、雪面細起伏、建築窗線）每段只算幾十格，量速度、看會不會閃
#   正式A／正式B   正式片前半（S1 到 S5）、後半（S6 到 S9）：1080p、每格都算、乾淨畫面不疊字
# 正式片的字卡、字幕、旁白、音樂不在雲端疊：雲端只出乾淨畫面，之後在本機合（影片工具/合成.py，輕量工作）。
# 要改什麼去哪裡改：
#   鏡頭和畫面動畫的時間      雪場/<名稱>/影片/鏡頭.py
#   字卡和旁白稿              雪場/<名稱>/影片/腳本.py（版面在 影片工具/做字卡.py）
#   天空、取樣數、引擎設定    影片工具/雲端腳本/render.py；近景補強：polish.py；會動的車廂、滑道淡入、纜車畫線：extras.py；接片方式：edit.py
# 送件前想先看取景（本機只抽幾張小圖）：先跑一次 --只準備，再
#   （模型超過 90 MB 的雪場，工作夾裡只有切塊，下面的 scene.blend 改成 雪場/<名稱>/<模型檔>）
#   cd /tmp && /Applications/Blender.app/Contents/MacOS/Blender -b "雪場/<名稱>/影片/colab_job/scene.blend" --python-exit-code 1 \
#     -P "雪場/<名稱>/影片/colab_job/render.py" -- /tmp/stills --shot S1 --engine eevee --local --scale 34 --frames 1,120,240 [--polish]
set -euo pipefail
T="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(dirname "$T")"
RESORT="${1:-}"; CFG="${2:-}"; D="$ROOT/雪場/$RESORT"; V="$D/影片"; J="$V/colab_job"
if [ -z "$RESORT" ] || [ ! -f "$D/設定.json" ]; then
  echo "用法：bash 影片工具/送件.sh <雪場名稱> <設定名> [工作名稱｜--只準備]；現有的雪場："; ls "$ROOT/雪場"; exit 1
fi
if [ ! -f "$V/鏡頭.py" ]; then
  echo "「$RESORT」還沒有鏡頭腳本（$V/鏡頭.py）。可以拿 雪場/夏油高原/影片/鏡頭.py 當範本。"; exit 1
fi
if [ -z "$CFG" ] || [ ! -f "$V/送件設定/$CFG.json" ]; then
  echo "用法：bash 影片工具/送件.sh $RESORT <設定名> [工作名稱｜--只準備]；現有設定："; ls "$V/送件設定" 2>/dev/null | sed 's/\.json$//'; exit 1
fi
{ read -r CODE; read -r MODEL; } < <(python3 -I -c "
import json, sys
c = json.load(open(sys.argv[1], encoding='utf-8')); print(c.get('代號', 'resort')); print(c.get('模型檔', sys.argv[2] + '.blend'))" "$D/設定.json" "$RESORT")
KIND=$(python3 -I -c "import json,sys; print(json.load(open(sys.argv[1], encoding='utf-8'))['kind'])" "$V/送件設定/$CFG.json")
OVL=$(python3 -I -c "import json,sys; print(int(bool(json.load(open(sys.argv[1], encoding='utf-8')).get('overlays'))))" "$V/送件設定/$CFG.json")
PREP=0; NAME="$CODE-$KIND"
if [ "${3:-}" = "--只準備" ]; then PREP=1; elif [ -n "${3:-}" ]; then NAME="$3"; fi
BL=/Applications/Blender.app/Contents/MacOS/Blender
SRC="$D/$MODEL"
[ -f "$SRC" ] || { echo "找不到模型 $SRC（先跑 流程/04_建模.py）"; exit 1; }
mkdir -p "$J"
# 模型有改才重壓。雲端單檔上限 90 MB：超過就切成每塊 70 MB 的 scene.blend.partaa、partab…（外加 sha256），雲端 job.py 開工前接回去。
# 切過的工作夾裡沒有整份的 scene.blend；本機抽圖直接開模型檔（內容一樣）。
HAVE=""; [ -f "$J/scene.blend" ] && HAVE="$J/scene.blend"; [ -f "$J/scene.blend.sha256" ] && HAVE="$J/scene.blend.sha256"
if [ -z "$HAVE" ] || [ "$SRC" -nt "$HAVE" ]; then
  rm -f "$J/scene.blend" "$J"/scene.blend.part* "$J/scene.blend.sha256"
  (cd /tmp && "$BL" -b "$SRC" --python-exit-code 1 --python-expr \
    "import bpy; bpy.ops.wm.save_as_mainfile(filepath=r'$J/scene.blend', compress=True, copy=True)" > "/tmp/${CODE}_scene_pack.log" 2>&1)
  SZ=$(stat -f%z "$J/scene.blend"); echo "scene.blend $SZ bytes"
  if [ "$SZ" -ge 90000000 ]; then
    (cd "$J" && shasum -a 256 scene.blend | cut -d' ' -f1 > scene.blend.sha256 && split -b 70m scene.blend scene.blend.part && rm scene.blend)
    echo "超過 90 MB，切成 $(ls "$J"/scene.blend.part* | wc -l | tr -d ' ') 塊上傳"
  fi
fi
BIG=0
for f in "$J"/scene.blend "$J"/scene.blend.part*; do
  [ -f "$f" ] || continue
  [ "$(stat -f%z "$f")" -lt 90000000 ] || { echo "$f 超過 90 MB，不送"; exit 1; }
  case "$f" in *.part*) BIG=1;; esac
done
[ -f "$J/scene.blend" ] || [ "$BIG" = "1" ] || { echo "工作夾裡沒有模型"; exit 1; }
(cd /tmp && python3 -I "$V/鏡頭.py" > "/tmp/${CODE}_camera.log" && tail -1 "/tmp/${CODE}_camera.log")   # 重算鏡頭路徑 → camera.json、lifts.json
# 共用的雲端腳本每次重新放一份進工作夾（舊的先清掉）
rm -f "$J"/*.py && cp "$T/雲端腳本/"*.py "$J/"
# 送件設定 → job.json，順便帶上雪場代號（雲端接好的片子叫 <代號>_<kind>.mp4）
python3 -I -c "
import json, sys
c = json.load(open(sys.argv[1], encoding='utf-8')); c['code'] = sys.argv[2]
json.dump(c, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)" "$V/送件設定/$CFG.json" "$CODE" "$J/job.json"
rm -f "$J/overlays.zip" "$J"/ov_*.png "$J/overlays.json" "$J/title_S1.png"
if [ "$OVL" = "1" ]; then
  # 片名卡＋動態分鏡的疊字（50% ＝ 960×540）。先做在 疊字/，再包成一個 overlays.zip 放進工作夾：
  # 上傳是一個檔一個檔傳，幾十張小圖會拖到逾時（12/15 遇過），所以工作夾裡的檔案數要少。
  rm -rf "$V/疊字" && mkdir -p "$V/疊字"
  (cd /tmp && python3 -I "$T/做字卡.py" "$RESORT" "$V/疊字" 50)
  (cd "$V/疊字" && zip -q -X "$J/overlays.zip" ./*.png overlays.json)
  echo "overlays.zip $(stat -f%z "$J/overlays.zip") bytes"
fi
find "$J" -name "__pycache__" -type d -prune -exec rm -rf {} \; 2>/dev/null || true
find "$J" -name ".DS_Store" -delete 2>/dev/null || true
echo "雪場 $RESORT，設定 $CFG（$KIND），工作夾 $(ls "$J" | wc -l | tr -d ' ') 個檔，工作名稱 $NAME"
if [ "$PREP" = "1" ]; then
  echo "只準備，沒有送件。工作夾：$J"; ls "$J"; exit 0
fi
# 上傳偶爾會卡住不動：4 分多鐘沒送完就中斷，先用 colab-remote status 確認沒排進去再重跑這支
# 切塊的大模型上傳比較久，多給一點時間
WAIT=280; [ "$BIG" = "1" ] && WAIT=480
cd /tmp && timeout "$WAIT" colab-remote submit "$J" --gpu T4 --max-min 60 --name "$NAME"
