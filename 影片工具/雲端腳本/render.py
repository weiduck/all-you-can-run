# -*- coding: utf-8 -*-
"""介紹影片：算圖腳本。正式出片在雲端 T4 跑；本機只抽幾張小圖看取景（加 --local）。
用法：
  blender -b scene.blend --python-exit-code 1 -P render.py -- 輸出資料夾 --shot S1 --engine cycles|eevee
          [--samples 64] [--eevee-samples 32] [--scale 100] [--frames 1,120,240] [--budget 1500] [--local] [--static] [--blend 存檔.blend]
          [--polish [trees,snow,windows,ribbon,sky]]
  --engine cycles  光線追蹤（NVIDIA GPU；找不到 GPU 就停，不用 CPU 硬算）
  --engine eevee   即時算圖引擎（雲端無螢幕環境不一定開得起來，job.py 會先試）
  --budget         這一段最多花幾秒算格子；Cycles 時間不夠會降取樣數，不少算格數
  --blend          只把鏡頭動畫寫進去、另存 .blend，不算圖
  --polish         正式片的近景補強（polish.py：三層樹、雪面起伏、建築窗、S7 色帶半透明、天空調淡）；不加就是動態分鏡的樣子
成品：輸出資料夾/<段>_<引擎>/0001.png…，和 輸出資料夾/<段>_<引擎>.json（實測時間）。
"""
import bpy, sys, os, json, time, argparse
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import shots as SH

ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('--shot', default='S1')
ap.add_argument('--engine', default='cycles', choices=['cycles', 'eevee'])
ap.add_argument('--samples', type=int, default=64)
ap.add_argument('--eevee-samples', type=int, default=32)
ap.add_argument('--scale', type=int, default=100)
ap.add_argument('--frames', default='')
ap.add_argument('--budget', type=float, default=1500.0)
ap.add_argument('--local', action='store_true')
ap.add_argument('--static', action='store_true')          # 車廂不動（用模型原本停著的那一批）
ap.add_argument('--blend', default='')
ap.add_argument('--polish', nargs='?', const='trees,snow,windows,ribbon,sky', default='')
args = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])
T_START = time.time()
OUT = os.path.abspath(args.out); os.makedirs(OUT, exist_ok=True)
shot = SH.SHOTS[args.shot]; NF = shot['frames']
TAG = '%s_%s' % (args.shot, args.engine)
scene = bpy.context.scene
scene.frame_start, scene.frame_end, scene.render.fps = 1, NF, SH.FPS
FRAMES = [int(x) for x in args.frames.split(',') if x] or list(range(1, NF + 1))
POLISH = [x for x in args.polish.split(',') if x]
W, H = 1920, 1080


# ───────── 1. 天空：鏡頭看到的是漸層（往下看偏白、往上看偏藍）；照在模型上的環境光維持原本的淡藍 ─────────
def lin(c):
    return tuple((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


SKY = [(-1.0, (0.95, 0.96, 0.99)), (-0.50, (0.86, 0.91, 0.98)), (-0.12, (0.60, 0.74, 0.93)),
       (0.30, (0.36, 0.55, 0.86)), (1.0, (0.20, 0.38, 0.72))]          # (視線方向的 Z, sRGB 顏色)
if 'sky' in POLISH:                                                    # 補強版：只把往上看的藍收淡（S4 往上坡看時原本太飽和）；地平線以下不變
    SKY = SKY[:3] + [(0.30, (0.47, 0.64, 0.90)), (1.0, (0.29, 0.47, 0.79))]
world = scene.world; world.use_nodes = True
nt = world.node_tree; nt.nodes.clear()
n_out = nt.nodes.new('ShaderNodeOutputWorld')
n_tc = nt.nodes.new('ShaderNodeTexCoord')
n_sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(n_tc.outputs['Generated'], n_sep.inputs[0])
n_mr = nt.nodes.new('ShaderNodeMapRange')
n_mr.inputs['From Min'].default_value = -1.0; n_mr.inputs['From Max'].default_value = 1.0
nt.links.new(n_sep.outputs['Z'], n_mr.inputs['Value'])
n_ramp = nt.nodes.new('ShaderNodeValToRGB'); el = n_ramp.color_ramp.elements
while len(el) < len(SKY):
    el.new(0.5)
for e, (z, c) in zip(el, SKY):
    e.position = (z + 1.0) / 2.0; e.color = lin(c)
nt.links.new(n_mr.outputs['Result'], n_ramp.inputs['Fac'])
n_sky = nt.nodes.new('ShaderNodeBackground'); n_sky.inputs['Strength'].default_value = 1.0
nt.links.new(n_ramp.outputs['Color'], n_sky.inputs['Color'])
n_amb = nt.nodes.new('ShaderNodeBackground')
n_amb.inputs['Color'].default_value = (0.62, 0.76, 1.0, 1.0); n_amb.inputs['Strength'].default_value = 0.32
n_lp = nt.nodes.new('ShaderNodeLightPath'); n_mix = nt.nodes.new('ShaderNodeMixShader')
nt.links.new(n_lp.outputs['Is Camera Ray'], n_mix.inputs['Fac'])
nt.links.new(n_amb.outputs[0], n_mix.inputs[1]); nt.links.new(n_sky.outputs[0], n_mix.inputs[2])
nt.links.new(n_mix.outputs[0], n_out.inputs['Surface'])

# ───────── 2. 這一段要藏哪些東西 ─────────
for c in bpy.data.collections:
    c.hide_render = c.name in shot['hide']
bpy.data.objects['地形'].data.materials[0] = bpy.data.materials[shot.get('mat', '地形_冬季')]
if POLISH and shot.get('mat', '地形_冬季') == '地形_冬季':            # 夏季空照那一層不補（樹本來就藏起來）
    import polish
    polish.apply(args.shot, POLISH, shot.get('ribbon'))
# 會動的車廂和吊椅（camera.json 才有這一項；最早的 S1 試拍沒有）
place = None
if os.path.exists(os.path.join(HERE, 'lifts.json')) and not args.static:
    import extras
    place_cab, ncab = extras.setup_cabins(scene, args.shot, shot.get('hero'), near=shot.get('near'), t0=shot.get('t0', 0.0))
    tick_fx = extras.setup_fx(scene, args.shot, getattr(SH, 'FX', None))      # S2 滑道淡入、S3 纜車畫線
    print('CABINS', ncab, 'FX', bool(tick_fx), flush=True)

    def place(f):
        place_cab(f)
        if tick_fx:
            tick_fx(f)

# ───────── 3. 相機：每一格都打關鍵格 ─────────
cd = bpy.data.cameras.new('片_相機'); cd.clip_start = 2.0; cd.clip_end = 60000.0; cd.sensor_width = 36.0
cam = bpy.data.objects.new('片_相機', cd); scene.collection.objects.link(cam); scene.camera = cam
prev = None
for f in range(1, NF + 1):
    loc, look, lens = shot['cam']((f - 1) / max(NF - 1, 1))
    q = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y')
    prev = q.to_euler('XYZ', prev) if prev else q.to_euler('XYZ')
    cam.location = loc; cam.rotation_euler = prev; cd.lens = lens
    cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f); cd.keyframe_insert('lens', frame=f)
ctrl = bpy.data.objects.get('標籤朝向')          # 標籤永遠正對相機
if ctrl is not None:
    ctrl.constraints.new('COPY_ROTATION').target = cam
if args.blend:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.blend), compress=True)
    print('SAVED', args.blend, flush=True); sys.exit(0)

# ───────── 4. 共用輸出設定 ─────────
r = scene.render
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, args.scale
r.film_transparent = False; r.use_motion_blur = False
try:
    r.image_settings.media_type = 'IMAGE'
except Exception:
    pass
r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGB'
r.image_settings.color_depth = '8'; r.image_settings.compression = 15
scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'


def lum(path):
    im = bpy.data.images.load(path)
    a = np.empty(len(im.pixels), dtype=np.float32); im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return float(a.reshape(-1, 4)[:, :3].mean())


def render_to(path):
    r.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    assert os.path.exists(path), '沒有寫出 ' + path
    return time.time() - t


# ───────── 5. 引擎與裝置 ─────────
dev_used, BENCH = '', {}
if args.engine == 'cycles':
    scene.render.engine = 'CYCLES'
    dev_used = 'CPU'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for dt in ('OPTIX', 'CUDA') + (('METAL',) if args.local else ()):
            try:
                prefs.compute_device_type = dt
                (getattr(prefs, 'refresh_devices', None) or prefs.get_devices)()
                gp = [d for d in prefs.devices if d.type == dt]
                if gp:
                    for d in prefs.devices:
                        d.use = (d.type == dt)
                    scene.cycles.device = 'GPU'; dev_used = dt + ':' + ','.join(d.name for d in gp); break
            except Exception as e:
                print('device', dt, 'fail', e)
    except Exception as e:
        print('device prefs fail', e)
    print('DEVICE', dev_used, flush=True)
    if dev_used == 'CPU':
        assert args.local, '找不到 NVIDIA GPU，不算圖（不用 CPU 硬跑）'
        scene.cycles.device = 'CPU'
    cy = scene.cycles
    cy.samples = args.samples; cy.use_adaptive_sampling = False; cy.max_bounces = 4
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'      # OptiX 降噪在 Colab T4 會整片黑（12/13 遇過），不用
    r.use_persistent_data = True                                  # 場景不動、只動相機：加速結構只建一次
else:
    for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            scene.render.engine = eng; break
        except TypeError:
            pass
    ee = scene.eevee
    for k, v in (('taa_render_samples', args.eevee_samples), ('use_shadows', True), ('use_raytracing', False), ('use_gtao', True)):
        if hasattr(ee, k):
            try:
                setattr(ee, k, v)
            except Exception as ex:
                print('略過', k, ex)
    dev_used = 'EEVEE'
    print('DEVICE', dev_used, scene.render.engine, flush=True)

d = os.path.join(OUT, TAG); os.makedirs(d, exist_ok=True)
SETUP = round(time.time() - T_START, 1)
# ───────── 6. 先試算第一格兩次：第一次含建加速結構／編譯著色器，第二次才是每格的速度 ─────────
scene.frame_set(FRAMES[0])
if place:
    place(FRAMES[0])
for rep in range(2):
    fp = os.path.join(OUT, 'bench_%s_%d.png' % (TAG, rep))
    BENCH[str(rep)] = round(render_to(fp), 2); BENCH['lum%d' % rep] = round(lum(fp), 3)
    print('BENCH', TAG, rep, BENCH[str(rep)], 'lum', BENCH['lum%d' % rep], flush=True)
    if args.engine == 'cycles' and rep == 0 and not args.local:
        scene.cycles.denoising_use_gpu = True
if args.engine == 'cycles' and BENCH['lum1'] < 0.05 and not args.local:
    scene.cycles.denoising_use_gpu = False                         # GPU 降噪出黑圖就改 CPU 降噪
    BENCH['2_cpu_denoise'] = round(render_to(os.path.join(OUT, 'bench_%s_2.png' % TAG)), 2)
    BENCH['lum1'] = round(lum(os.path.join(OUT, 'bench_%s_2.png' % TAG)), 3); BENCH['1'] = BENCH['2_cpu_denoise']
    print('BENCH', TAG, 'cpu-denoise', BENCH['1'], 'lum', BENCH['lum1'], flush=True)
assert BENCH['lum1'] > 0.05, '試算出來是黑圖，不出片'
gpu_renderer = ''
if args.engine == 'eevee':
    try:
        import gpu
        gpu_renderer = '%s | %s | %s | %s' % (gpu.platform.backend_type_get(), gpu.platform.vendor_get(), gpu.platform.renderer_get(), gpu.platform.version_get())
    except Exception as e:
        gpu_renderer = 'unknown ' + repr(e)[:120]
    print('GPU_RENDERER', gpu_renderer, flush=True)

# ───────── 7. 算每一格 ─────────
per = BENCH['1']; todo = len(FRAMES); samples = args.samples
if args.engine == 'cycles' and per * todo > args.budget:
    new = max(16, int(samples * args.budget / (per * todo) * 0.92))
    print('BUDGET 每格 %.2fs × %d 格 > 預算 %.0fs，取樣 %d → %d' % (per, todo, args.budget, samples, new), flush=True)
    samples = scene.cycles.samples = new
ts = time.time(); lums = []; done = 0
for i, f in enumerate(FRAMES):
    if args.engine == 'eevee' and time.time() - ts > args.budget:
        print('BUDGET 超過預算，停在第 %d 格' % f, flush=True); break
    scene.frame_set(f)
    if place:
        place(f)
    fp = os.path.join(d, '%04d.png' % f)
    render_to(fp); done += 1
    if i in (0, len(FRAMES) // 2, len(FRAMES) - 1):
        L = lum(fp); lums.append(round(L, 3))
        assert L > 0.05, '第 %d 格是黑的，不出片' % f
    if i % 20 == 0 or i == len(FRAMES) - 1:
        print('FRAME', TAG, f, 'sec', round(time.time() - ts), 'per', round((time.time() - ts) / (i + 1), 2), flush=True)
sec = time.time() - ts
json.dump(dict(shot=args.shot, engine=args.engine, device=dev_used, gpu_renderer=gpu_renderer, blender=bpy.app.version_string,
               fps=SH.FPS, res=[W * args.scale // 100, H * args.scale // 100], frames=done, wanted=len(FRAMES), first=FRAMES[0],
               samples=samples if args.engine == 'cycles' else getattr(scene.eevee, 'taa_render_samples', None),
               sec=round(sec, 1), per_frame=round(sec / max(done, 1), 2), lum=lums, bench=BENCH, setup_sec=SETUP,
               total_sec=round(time.time() - T_START, 1)),
          open(os.path.join(OUT, TAG + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('DONE', TAG, done, 'frames', round(sec, 1), 's', flush=True)
