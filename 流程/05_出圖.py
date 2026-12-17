"""出一座雪場的靜態預覽圖（EEVEE）。只出靜態圖，影片不在本機做。
用法：blender -b -P 流程/05_出圖.py -- <雪場名稱> [視角,視角…｜all] [寬] [輸出資料夾]
模型自己開（雪場/<雪場名稱>/ 的模型檔）；不寫輸出資料夾＝雪場/<雪場名稱>/build/算圖/。
有哪些視角寫在 設定.json 的「預覽圖」→「視角」。
"""
import bpy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resort
argv = sys.argv[sys.argv.index("--") + 1:]
R = resort.load(argv[0] if argv else None)
ONLY = argv[1].split(",") if len(argv) > 1 and argv[1] != "all" else None
W = int(argv[2]) if len(argv) > 2 else 2400
OUT = os.path.abspath(argv[3]) if len(argv) > 3 else os.path.join(R.build, "算圖")
bpy.ops.wm.open_mainfile(filepath=R.blend)
scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = W, int(W * 0.625), 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = True
scene.render.image_settings.color_mode = 'RGBA'
ee = scene.eevee
for k, v in (("taa_render_samples", 32), ("use_shadows", True), ("use_raytracing", False), ("use_gtao", True)):
    if hasattr(ee, k):
        try:
            setattr(ee, k, v)
        except Exception as ex:
            print("略過", k, ex)
ctrl = bpy.data.objects["標籤朝向"]
terrain = bpy.data.objects["地形"]
col = {c.name: c for c in bpy.data.collections}
# 視角: (相機, 檔名, 隱藏的集合, 地形材質)
VLIST = R.cfg.get("預覽圖", {}).get("視角")
if not VLIST:       # 設定沒寫：主相機一張、正上方一張
    VLIST = [{"鍵": "全景", "相機": scene.camera.name, "檔名": "01_全景"}, {"鍵": "俯視", "相機": "相機_正上方", "檔名": "02_正上方俯視"}]
VIEWS = {v["鍵"]: (v["相機"], v["檔名"], v.get("隱藏", []), v.get("材質", "地形_冬季")) for v in VLIST}
for key, (cam, fn, hide, mat) in VIEWS.items():
    if ONLY and key not in ONLY:
        continue
    scene.camera = bpy.data.objects[cam]
    ctrl.rotation_euler = scene.camera.rotation_euler
    for c in col.values():
        c.hide_render = c.name in hide
    terrain.data.materials[0] = bpy.data.materials[mat]
    scene.render.filepath = os.path.join(OUT, fn + ".png")
    bpy.ops.render.render(write_still=True)
    print("已出", scene.render.filepath)
