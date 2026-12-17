# Colab 端（經 colab-remote 送件；在 /content/job/ 執行）：介紹影片，照 job.json 的設定算圖。
# 設定檔放在 雪場/<名稱>/影片/送件設定/，送件.sh 會轉成工作夾裡的 job.json（多帶一個 code：雪場代號）。三種用法：
#   動態分鏡   960×540、疊字卡和旁白稿、時間不夠會隔格算、最後接成一支 <代號>_animatic.mp4，順便出近景兩種引擎的比較圖
#   補強試算   1080p、開近景補強（polish.py），每段只算連續幾十格：確認雲端跑得動、量每格幾秒、看會不會閃
#   正式片     1080p、開近景補強、每段每一格都算（不隔格）；乾淨畫面不疊字（字卡、字幕、聲音之後在本機合）。
#              一件上限 60 分，算不完的段落不硬擠：寫進 summary 的 not_done，下一件接著算。
# 流程：裝 Blender 5.2.2 → 先試 2 格確認即時算圖引擎（EEVEE）真的跑在 T4 上 → 各段依序算 → 每段算完馬上接成 seg_<段>.mp4。
# 沒有 GPU、或 GPU 沒被用到，就不出片（不用 CPU 硬跑）。成品在 /content/out/。
# 舊版：舊版/job_S1試拍.py（S1 八秒，兩種引擎）、舊版/job_動態分鏡.py（12/15 那支動態分鏡實際跑的版本）。
import subprocess, os, re, sys, shutil, time, json, math, threading, urllib.request
JOB, W, OUT = '/content/job', '/content/work', '/content/out'
BL = '5.2.2'
REL = 'https://download.blender.org/release/Blender5.2/'
CFG = dict(code='film', kind='animatic', scale=50, eevee_samples=16, polish=False, shots=None, ranges={}, overlays=True, allow_step=True,
           concat=True, compare=False, stills=False, crf=20, preset='veryfast')
CFG.update(json.load(open(JOB + '/job.json', encoding='utf-8')))
assert not (CFG['allow_step'] and CFG['ranges']), '隔格算和只算一小段不能同時開'
T_END = 3150.0                                         # job.py 自己最晚做到第幾秒（整件上限 60 分）
RENDER_END = T_END - 150.0                             # 算圖和接片最晚做到第幾秒（後面留給收尾）
COMPARE = [('S4', '60,180,300'), ('S7', '100,270,440'), ('S8', '40,120,200')]   # 近景比較圖：哪一段的哪幾格
t0 = time.time()
def el(): return time.time() - t0
def say(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def sh(c, t=1800):
    r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=t)
    return r.returncode, (r.stdout + r.stderr).strip()
os.makedirs(W, exist_ok=True); os.makedirs(OUT, exist_ok=True)
summary = dict(started=time.strftime('%F %T'), ok=False, config=CFG); code = 1
def save():
    summary['seconds'] = round(el(), 1)
    json.dump(summary, open(OUT + '/summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


class Mon:
    """每 3 秒看一次 nvidia-smi：GPU 使用率和記憶體的最大值。"""
    def __init__(self):
        self.d = dict(util_max=0, mem_max_mib=0, mem_start_mib=self.read()[1], samples=0, busy=0)
        self.stop = threading.Event(); threading.Thread(target=self.loop, daemon=True).start()
    @staticmethod
    def read():
        try:
            o = sh('nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits', 20)[1]
            u, m = [int(x) for x in o.split('\n')[0].split(',')]; return u, m
        except Exception:
            return 0, 0
    def loop(self):
        while not self.stop.wait(3):
            u, m = self.read(); d = self.d
            d['util_max'] = max(d['util_max'], u); d['mem_max_mib'] = max(d['mem_max_mib'], m)
            d['samples'] += 1; d['busy'] += int(u >= 20)
    def end(self):
        self.stop.set(); return self.d


KEYS = ('DEVICE', 'BENCH', 'BUDGET', 'FRAME', 'DONE', 'GPU_RENDERER', 'CABINS', 'POLISH', 'Error', 'Traceback', '  File', 'AssertionError')
def blender(shot, out_dir, engine, extra, logname, timeout, pre=(), env=None):
    """跑一次 render.py。回傳 (結束碼, GPU 監看, 實測 json 或 None, log 尾巴, 「Shadow buffer full」出現幾次)。"""
    cmd = ['/content/blender/blender', '-b', *pre, W + '/scene.blend', '--python-exit-code', '1', '-P', W + '/render.py', '--',
           out_dir, '--shot', shot, '--engine', engine, *extra]
    e = dict(os.environ); e.pop('DISPLAY', None); e.pop('WAYLAND_DISPLAY', None); e.update(env or {})
    jp = '%s/%s_%s.json' % (out_dir, shot, engine)
    if os.path.exists(jp):
        os.remove(jp)
    mon = Mon(); tail = []; rc = -9; shadow = 0
    log = open(OUT + '/' + logname, 'a')
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=W, env=e)
    killer = threading.Timer(max(30, timeout), p.kill); killer.start()
    try:
        for line in p.stdout:
            if 'Shadow buffer full' in line:             # 這句一格會印幾十次，只記次數，不灌爆 log
                shadow += 1
                if shadow > 3:
                    continue
            log.write(line); tail.append(line.rstrip()); tail[:] = tail[-25:]
            if line.startswith(KEYS) or 'rror' in line:
                print('   ', line.rstrip()[:300], flush=True)
        rc = p.wait()
    finally:
        killer.cancel(); log.close()
    m = mon.end()
    return rc, m, (json.load(open(jp)) if os.path.exists(jp) else None), tail, shadow


def on_gpu(renderer):
    r = (renderer or '').lower()
    soft = any(k in r for k in ('llvmpipe', 'softpipe', 'swiftshader', 'lavapipe', 'software', 'mesa'))
    return ('nvidia' in r or 'tesla' in r) and not soft


try:
    rc, gpu = sh('nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader', 60)
    say('GPU', rc, gpu); summary['gpu'] = gpu
    if rc != 0 or not gpu:
        say('沒有 GPU，不算圖'); code = 3; raise SystemExit(3)
    summary['cpu'] = sh('nproc; free -g | sed -n 2p', 30)[1]
    if not os.path.exists('/content/blender/blender'):
        v = BL
        rc, o = sh(f'cd /content && wget -q {REL}blender-{v}-linux-x64.tar.xz -O b.tar.xz')
        if rc != 0:
            html = urllib.request.urlopen(REL, timeout=60).read().decode()
            v = sorted(set(re.findall(r'blender-(5\.2\.\d+)-linux-x64\.tar\.xz', html)), key=lambda s: int(s.split('.')[2]))[-1]
            rc, o = sh(f'cd /content && wget -q {REL}blender-{v}-linux-x64.tar.xz -O b.tar.xz')
        assert rc == 0, 'Blender 下載失敗 ' + o[-300:]
        rc, o = sh(f'cd /content && tar xf b.tar.xz && mv blender-{v}-linux-x64 blender && rm b.tar.xz')
        say('blender', v, rc, o[-300:], 'sec', round(el())); assert rc == 0, 'Blender 解壓失敗'
        summary['blender_build'] = v
    say(sh('apt-get install -y -qq libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libxkbcommon0 libsm6 libegl1 libgles2 '
           'libvulkan1 > /dev/null 2>&1; echo apt-done', 600)[1])
    for f in os.listdir(JOB):
        if f != 'job.py' and os.path.isfile(os.path.join(JOB, f)):
            shutil.copy(os.path.join(JOB, f), os.path.join(W, f))
    parts = sorted(f for f in os.listdir(W) if f.startswith('scene.blend.part'))
    if parts:                                                   # 模型超過單檔 90 MB 上限時，送件.sh 會切成幾塊上傳：這裡接回去，再對 sha256
        import hashlib
        h = hashlib.sha256()
        with open(W + '/scene.blend', 'wb') as fo:
            for f in parts:
                with open(os.path.join(W, f), 'rb') as fi:
                    for blk in iter(lambda: fi.read(1 << 22), b''):
                        fo.write(blk); h.update(blk)
                os.remove(os.path.join(W, f))
        want = open(W + '/scene.blend.sha256').read().split()[0]
        say('scene.blend 由', len(parts), '塊接回', os.path.getsize(W + '/scene.blend'), 'bytes')
        assert h.hexdigest() == want, 'scene.blend 接回後 sha256 對不上'
        summary['scene_parts'] = len(parts)
    OV = {}
    if CFG['overlays']:
        import zipfile
        zipfile.ZipFile(W + '/overlays.zip').extractall(W)      # 疊字圖和時間表（包成一個檔上傳比較快）
        OV = json.load(open(W + '/overlays.json', encoding='utf-8'))['shots']
    sys.path.insert(0, W)
    import edit
    CAM = json.load(open(W + '/camera.json', encoding='utf-8')); FPS = CAM['fps']
    ORDER = [s for s in CAM['order'] if CFG['shots'] is None or s in CFG['shots']]
    assert ORDER, '設定裡的段落一個都對不上'

    def frames_of(s):                                      # 這一段要算哪些格（ranges 有給就只算那一小段，頭尾都含）
        a, b = CFG['ranges'].get(s) or (1, CAM['shots'][s]['frames'])
        return list(range(int(a), int(b) + 1))
    NF = {s: len(frames_of(s)) for s in ORDER}
    summary['install_sec'] = round(el(), 1); summary['ffmpeg'] = sh('ffmpeg -version | head -1', 30)[1]

    # 無螢幕環境要讓 EGL 找得到 NVIDIA（S1 試拍驗證過的開法）
    EGLJ = '/usr/share/glvnd/egl_vendor.d/10_nvidia.json'
    os.makedirs(os.path.dirname(EGLJ), exist_ok=True)
    if not os.path.exists(EGLJ):
        open(EGLJ, 'w').write('{"file_format_version":"1.0.0","ICD":{"library_path":"libEGL_nvidia.so.0"}}\n')
    PRE = ['--gpu-backend', 'opengl']; ENV = {'__EGL_VENDOR_LIBRARY_FILENAMES': EGLJ, '__GLX_VENDOR_LIBRARY_NAME': 'nvidia'}
    EV = ['--scale', str(CFG['scale']), '--eevee-samples', str(CFG['eevee_samples'])] + (['--polish'] if CFG['polish'] else [])

    # ───────── 0. 先試 2 格：確認 EEVEE 跑在 T4 上（第一次會編譯著色器，約 1 分多鐘）─────────
    say('試開 EEVEE', '（含近景補強）' if CFG['polish'] else '')
    f0 = frames_of(ORDER[0])
    rc, mon, R, tail, shw = blender(ORDER[0], W + '/probe', 'eevee', EV + ['--frames', '%d,%d' % (f0[0], f0[len(f0) // 2]), '--budget', '300'],
                                    'blender_probe.log', 600, PRE, ENV)
    ren = (R or {}).get('gpu_renderer', '') or ' '.join(x for x in tail if 'GPU_RENDERER' in x)
    summary['probe'] = dict(rc=rc, renderer=ren, gpu_monitor=mon, result=R, shadow_buffer_full=shw, tail=tail[-8:] if rc != 0 else [])
    say('試開結果 rc', rc, 'renderer', ren[:160], 'gpu', mon, 'bench', (R or {}).get('bench')); save()
    assert rc == 0 and R and R['frames'] == 2, 'EEVEE 開不起來 ' + ' | '.join(tail[-6:])
    if not on_gpu(ren):
        say('EEVEE 沒有跑在 NVIDIA GPU 上，不出片：', ren); summary['error'] = 'EEVEE 沒用到 GPU：' + ren; code = 4; raise SystemExit(4)
    per = max(R['bench']['1'], R['per_frame'])           # 每格幾秒（之後每算完一段就更新）
    launch = 8.0                                         # 每次啟動的額外秒數（邊跑邊更新）
    enc = 0.12 if CFG['scale'] <= 50 else 0.30           # 每格接片秒數（先用猜的，邊跑邊更新）

    # ───────── 1. 各段依序算，每段算完馬上接成 mp4 ─────────
    A = summary['film'] = dict(shots={}, segments={}, done=[], not_done=[], gpu_util_max=0, gpu_mem_max_mib=0)
    FD = W + '/frames'; parts = []; tA = time.time(); real_total = 0; render_total = 0.0

    def cut(key, shots):
        dst = '%s/seg_%s.mp4' % (OUT, key); tE = time.time(); n = NF[shots[0]]
        rc, o = edit.segment(['%s/%s_eevee' % (FD, s) for s in shots], n, OV.get(key, []), dst, W, timeout=1500,
                             start=frames_of(shots[0])[0], crf=CFG['crf'], preset=CFG['preset'])
        assert rc == 0 and os.path.exists(dst), '接片失敗 %s：%s' % (key, o[-400:])
        info = edit.probe(dst)
        assert int(info.get('nb_read_frames', 0)) == n, '%s 接出來的格數不對 %s/%s' % (key, info.get('nb_read_frames'), n)
        A['segments'][key] = dict(file=os.path.basename(dst), bytes=os.path.getsize(dst), frames=n, sec=round(time.time() - tE, 1), note=o[:300])
        parts.append(dst); A['done'] += shots
        return (time.time() - tE) / n

    for i, shot in enumerate(ORDER):
        rest = ORDER[i:]; R_fr = sum(NF[s] for s in rest); left = RENDER_END - el() - launch * len(rest) - enc * R_fr
        fr_all = frames_of(shot); step = 1
        if CFG['allow_step']:                              # 動態分鏡：時間不夠就隔格算，片長不變
            step = 1 if per * R_fr * 1.1 <= left else min(4, math.ceil(per * R_fr * 1.1 / max(left, 60.0)))
            budget = max(45.0, left * NF[shot] / R_fr * (1.6 if len(rest) > 1 else 1.0))
        else:                                              # 正式片：一格都不少算。這一段（S9 是冬夏兩段一組）估起來算不完，就留給下一件
            group = ['S9A', 'S9B'] if shot == 'S9A' and 'S9B' in ORDER else [shot]
            PAIR = ['S9A'] if shot == 'S9B' and 'S9A' in ORDER else []      # 夏季那段沒算成時，冬季那段也要重算（兩段要一起溶接）
            need = sum(per * NF[s] * 1.12 + launch + enc * NF[s] for s in group)
            if el() + need > RENDER_END:
                say('%s 估要 %.0f 秒，這一件剩下的時間不夠，留給下一件：%s' % (shot, need, rest)); A['not_done'] += PAIR + rest; break
            budget = min(RENDER_END - el() - enc * NF[shot] - 20, per * NF[shot] * 3 + 180)   # 卡住的話最多等到估計的 3 倍就停
        frames = fr_all[::step]
        say('%s 開始：%d 格%s，目前每格 %.2f 秒，這段最多 %.0f 秒' % (shot, len(frames), '' if step == 1 else '（隔 %d 格算 1 格）' % step, per, budget))
        for attempt in (1, 2):
            tS = time.time()
            rc, mon, R, tail, shw = blender(shot, FD, 'eevee', EV + ['--budget', str(int(budget))]
                                            + (['--frames', ','.join(map(str, frames))] if len(frames) != CAM['shots'][shot]['frames'] else []),
                                            'blender_render.log', budget + 150, PRE, ENV)
            if rc == 0 and R and R['frames'] > 0:
                break
            say('  %s 第 %d 次失敗 rc %s：%s' % (shot, attempt, rc, ' | '.join(tail[-4:])[:500]))
        wall = time.time() - tS
        d = dict(rc=rc, attempt=attempt, step=step, first=fr_all[0], last=fr_all[-1], wanted=len(frames), gpu_monitor=mon,
                 wall_sec=round(wall, 1), shadow_buffer_full=shw, result=R)
        A['shots'][shot] = d; save()
        assert rc == 0 and R and R['frames'] > 0, '%s 算圖失敗 %s' % (shot, ' | '.join(tail[-6:]))
        assert on_gpu(R.get('gpu_renderer', '')), '%s 沒有跑在 GPU 上：%s' % (shot, R.get('gpu_renderer'))
        short = R['frames'] < R['wanted']
        real, made = (edit.fill_gaps('%s/%s_eevee' % (FD, shot), NF[shot]) if CFG['allow_step'] else (R['frames'], 0))
        d.update(rendered=real, filled=made, short=short)
        real_total += real; render_total += R['sec']
        A['gpu_util_max'] = max(A['gpu_util_max'], mon['util_max']); A['gpu_mem_max_mib'] = max(A['gpu_mem_max_mib'], mon['mem_max_mib'])
        per = max(R['per_frame'], 0.05); launch = max(4.0, wall - R['sec'])
        say('  %s 好了：算了 %d 格、補 %d 格，每格 %.2f 秒，共 %.0f 秒；GPU %s；影子緩衝不夠 %d 次' % (shot, real, made, R['per_frame'], wall, mon, shw))
        if i == 0:                                       # 第一段算完再確認一次 GPU 真的有在動
            assert mon['util_max'] >= 10 or mon['mem_max_mib'] - mon['mem_start_mib'] >= 200, 'GPU 看起來沒被用到，不出片 ' + json.dumps(mon)
        if short and not CFG['allow_step']:
            say('%s 沒算完（%d/%d 格），不接片，留給下一件' % (shot, R['frames'], R['wanted'])); A['not_done'] += PAIR + rest; break
        if CFG['stills']:                                # 每段留頭、中、尾三格的圖，方便不開影片就檢查
            for f in sorted({fr_all[0], fr_all[len(fr_all) // 2], fr_all[-1]}):
                src = '%s/%s_eevee/%04d.png' % (FD, shot, f)
                if os.path.exists(src):
                    edit.ff(['-i', src, '-q:v', '2', '%s/still_%s_%04d.jpg' % (OUT, shot, f)], 120)
        if shot == 'S9A' and 'S9B' in ORDER:
            continue
        enc = cut('S9' if shot == 'S9B' and 'S9A' in ORDER else shot, ['S9A', 'S9B'] if shot == 'S9B' and 'S9A' in ORDER else [shot])
        save()

    A.update(frames_rendered=real_total, render_sec=round(render_total, 1), per_frame_avg=round(render_total / max(real_total, 1), 3),
             wall_sec=round(time.time() - tA, 1), any_step=any(v['step'] > 1 for v in A['shots'].values()),
             any_short=any(v.get('short') for v in A['shots'].values()),
             shadow_buffer_full=sum(v.get('shadow_buffer_full', 0) for v in A['shots'].values()))
    assert parts, '一段都沒算出來'
    if CFG['concat'] and not A['not_done']:
        name = '%s_%s.mp4' % (CFG['code'], CFG['kind']); final = OUT + '/' + name
        rc, o = edit.concat(parts, final, W)
        assert rc == 0 and os.path.exists(final), '接片失敗：' + o[-400:]
        info = edit.probe(final); total = sum(NF[s] for s in ORDER if not (s == 'S9B' and 'S9A' in ORDER))
        A.update(video=dict(file=name, bytes=os.path.getsize(final), probe=info), frames_in_film=total)
        say('整支接好了', info, 'sec', round(el()))
        assert int(info.get('nb_read_frames', 0)) == total, '成片格數不對 %s/%s' % (info.get('nb_read_frames'), total)
    say('算圖結束：好了', A['done'], '沒做', A['not_done'], 'sec', round(el()))
    summary['ok'] = True; code = 0; save()

    # ───────── 2. 近景比較圖（1080p，兩種引擎）：設定有開才做；做不完不影響上面的成品 ─────────
    if CFG['compare']:
        try:
            C = summary['compare'] = []; CD = W + '/cmp'
            est = dict(eevee=45.0, cycles=150.0)
            for shot, fr in COMPARE:
                for engine in ('eevee', 'cycles'):
                    if el() + est[engine] > T_END:
                        say('時間不夠，不做', shot, engine); C.append(dict(shot=shot, engine=engine, skipped='時間不夠')); continue
                    tC = time.time()
                    if engine == 'eevee':
                        rc, mon, R, tail, shw = blender(shot, CD, 'eevee', ['--eevee-samples', '32', '--frames', fr, '--budget', '120'],
                                                        'blender_cmp.log', T_END - el(), PRE, ENV)
                    else:
                        rc, mon, R, tail, shw = blender(shot, CD, 'cycles', ['--samples', '64', '--frames', fr, '--budget', '600'],
                                                        'blender_cmp.log', T_END - el())
                    c = dict(shot=shot, engine=engine, rc=rc, gpu_monitor=mon, wall_sec=round(time.time() - tC, 1), result=R,
                             tail=tail[-6:] if rc != 0 else [], files=[])
                    est[engine] = max(est[engine], (time.time() - tC) * 1.15)
                    if rc == 0 and R:
                        for f in fr.split(','):
                            src = '%s/%s_%s/%04d.png' % (CD, shot, engine, int(f)); dst = '%s/cmp_%s_%04d_%s.jpg' % (OUT, shot, int(f), engine)
                            if os.path.exists(src) and edit.ff(['-i', src, '-q:v', '2', dst], 120)[0] == 0:
                                c['files'].append(os.path.basename(dst))
                    C.append(c); save()
                    say('  比較圖', shot, engine, 'rc', rc, 'per', (R or {}).get('per_frame'), 'bench', (R or {}).get('bench'), 'sec', round(el()))
        except Exception as e:
            say('比較圖失敗（不影響上面的成品）', repr(e)); summary['compare_error'] = repr(e)
except SystemExit:
    pass
except Exception as e:
    say('FAILED', repr(e)); summary['error'] = repr(e)
finally:
    summary['finished'] = time.strftime('%F %T'); save()
    say('JOB_END code', code)
sys.exit(code)
