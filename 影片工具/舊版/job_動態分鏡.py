# Colab 端（經 colab-remote 送件；在 /content/job/ 執行）：夏油高原介紹影片，九段「動態分鏡」（低解析、無聲，給人看節奏用）。
# 流程：裝 Blender 5.2.2 → 先試 2 格確認即時算圖引擎（EEVEE）真的跑在 T4 上 → 十個鏡頭（S1…S8、S9 冬、S9 夏）依序算 960×540
#       → 每段算完馬上疊字接成 mp4（疊字是 做字卡.py 做的 ov_*.png，時間表在 overlays.json）→ 全部接成 geto_animatic.mp4
#       → 還有時間，就拿近景三段（S4、S7、S8）各 3 格，用兩種引擎算 1080p 比較圖，量近景每格幾秒（決定正式片用哪個引擎）。
# 時間不夠會自動隔格算（每 2～4 格算 1 格，沒算的用前一格補），片長不變。
# 沒有 GPU、或 GPU 沒被用到，就不出片（不用 CPU 硬跑）。成品在 /content/out/。
# 上一版（S1 八秒試拍，兩種引擎各算一次）留在 影片/舊版/job_S1試拍.py。
import subprocess, os, re, sys, shutil, time, json, math, threading, urllib.request
JOB, W, OUT = '/content/job', '/content/work', '/content/out'
BL = '5.2.2'
REL = 'https://download.blender.org/release/Blender5.2/'
SCALE, EEVEE_SAMPLES = 50, 16                          # 動態分鏡：960×540、每格 16 次取樣
T_END = 3150.0                                         # job.py 自己最晚做到第幾秒（整件上限 60 分）
ANIM_END = T_END - 150.0                               # 動態分鏡最晚做到第幾秒（後面留給接片和收尾）
COMPARE = [('S4', '60,180,300'), ('S7', '100,270,440'), ('S8', '40,120,200')]   # 近景比較圖：哪一段的哪幾格
t0 = time.time()
def el(): return time.time() - t0
def say(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def sh(c, t=1800):
    r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=t)
    return r.returncode, (r.stdout + r.stderr).strip()
os.makedirs(W, exist_ok=True); os.makedirs(OUT, exist_ok=True)
summary = dict(started=time.strftime('%F %T'), ok=False, kind='animatic', scale=SCALE, eevee_samples=EEVEE_SAMPLES); code = 1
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


KEYS = ('DEVICE', 'BENCH', 'BUDGET', 'FRAME', 'DONE', 'GPU_RENDERER', 'CABINS', 'Error', 'Traceback', '  File', 'AssertionError')
def blender(shot, out_dir, engine, extra, logname, timeout, pre=(), env=None):
    """跑一次 render.py。回傳 (結束碼, GPU 監看, 實測 json 或 None, log 尾巴)。"""
    cmd = ['/content/blender/blender', '-b', *pre, W + '/scene.blend', '--python-exit-code', '1', '-P', W + '/render.py', '--',
           out_dir, '--shot', shot, '--engine', engine, *extra]
    e = dict(os.environ); e.pop('DISPLAY', None); e.pop('WAYLAND_DISPLAY', None); e.update(env or {})
    jp = '%s/%s_%s.json' % (out_dir, shot, engine)
    if os.path.exists(jp):
        os.remove(jp)
    mon = Mon(); tail = []; rc = -9
    log = open(OUT + '/' + logname, 'a')
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=W, env=e)
    killer = threading.Timer(max(30, timeout), p.kill); killer.start()
    try:
        for line in p.stdout:
            log.write(line); tail.append(line.rstrip()); tail[:] = tail[-25:]
            if line.startswith(KEYS) or 'rror' in line:
                print('   ', line.rstrip()[:300], flush=True)
        rc = p.wait()
    finally:
        killer.cancel(); log.close()
    m = mon.end()
    return rc, m, (json.load(open(jp)) if os.path.exists(jp) else None), tail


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
    import zipfile
    zipfile.ZipFile(W + '/overlays.zip').extractall(W)      # 疊字圖和時間表（包成一個檔上傳比較快）
    sys.path.insert(0, W)
    import edit
    CAM = json.load(open(W + '/camera.json', encoding='utf-8')); OV = json.load(open(W + '/overlays.json', encoding='utf-8'))['shots']
    ORDER = CAM['order']; NF = {k: CAM['shots'][k]['frames'] for k in ORDER}; FPS = CAM['fps']
    summary['install_sec'] = round(el(), 1); summary['ffmpeg'] = sh('ffmpeg -version | head -1', 30)[1]

    # 無螢幕環境要讓 EGL 找得到 NVIDIA（S1 試拍驗證過的開法）
    EGLJ = '/usr/share/glvnd/egl_vendor.d/10_nvidia.json'
    os.makedirs(os.path.dirname(EGLJ), exist_ok=True)
    if not os.path.exists(EGLJ):
        open(EGLJ, 'w').write('{"file_format_version":"1.0.0","ICD":{"library_path":"libEGL_nvidia.so.0"}}\n')
    PRE = ['--gpu-backend', 'opengl']; ENV = {'__EGL_VENDOR_LIBRARY_FILENAMES': EGLJ, '__GLX_VENDOR_LIBRARY_NAME': 'nvidia'}
    EV = ['--scale', str(SCALE), '--eevee-samples', str(EEVEE_SAMPLES)]

    # ───────── 0. 先試 2 格：確認 EEVEE 跑在 T4 上（第一次會編譯著色器，約 1 分多鐘）─────────
    say('試開 EEVEE')
    rc, mon, R, tail = blender('S1', W + '/probe', 'eevee', EV + ['--frames', '1,120', '--budget', '200'], 'blender_probe.log', 320, PRE, ENV)
    ren = (R or {}).get('gpu_renderer', '') or ' '.join(x for x in tail if 'GPU_RENDERER' in x)
    summary['probe'] = dict(rc=rc, renderer=ren, gpu_monitor=mon, result=R, tail=tail[-8:] if rc != 0 else [])
    say('試開結果 rc', rc, 'renderer', ren[:160], 'gpu', mon, 'bench', (R or {}).get('bench')); save()
    assert rc == 0 and R and R['frames'] == 2, 'EEVEE 開不起來 ' + ' | '.join(tail[-6:])
    if not on_gpu(ren):
        say('EEVEE 沒有跑在 NVIDIA GPU 上，不出片：', ren); summary['error'] = 'EEVEE 沒用到 GPU：' + ren; code = 4; raise SystemExit(4)
    per = max(R['bench']['1'], R['per_frame'])           # 每格幾秒（之後每算完一段就更新）
    launch, enc = 8.0, 0.12                              # 每次啟動的額外秒數、每格接片秒數（先用猜的，邊跑邊更新）

    # ───────── 1. 十個鏡頭依序算，每段算完馬上疊字接成 mp4 ─────────
    A = summary['animatic'] = dict(shots={}, segments={}, gpu_util_max=0, gpu_mem_max_mib=0)
    FD = W + '/anim'; parts = []; tA = time.time(); real_total = 0; render_total = 0.0

    def cut(key, shots):
        dst = '%s/seg_%s.mp4' % (OUT, key); tE = time.time()
        rc, o = edit.segment(['%s/%s_eevee' % (FD, s) for s in shots], NF[shots[0]], OV.get(key, []), dst, W)
        assert rc == 0 and os.path.exists(dst), '接片失敗 %s：%s' % (key, o[-400:])
        A['segments'][key] = dict(file=os.path.basename(dst), bytes=os.path.getsize(dst), sec=round(time.time() - tE, 1), note=o[:300])
        parts.append(dst)
        return (time.time() - tE) / NF[shots[0]]

    for i, shot in enumerate(ORDER):
        rest = ORDER[i:]; R_fr = sum(NF[s] for s in rest); left = ANIM_END - el() - launch * len(rest) - enc * R_fr
        step = 1 if per * R_fr * 1.1 <= left else min(4, math.ceil(per * R_fr * 1.1 / max(left, 60.0)))
        frames = list(range(1, NF[shot] + 1, step))
        budget = max(45.0, left * NF[shot] / R_fr * (1.6 if len(rest) > 1 else 1.0))
        say('%s 開始：%d 格%s，目前每格 %.2f 秒，這段最多 %.0f 秒' % (shot, len(frames), '' if step == 1 else '（隔 %d 格算 1 格）' % step, per, budget))
        for attempt in (1, 2):
            tS = time.time()
            rc, mon, R, tail = blender(shot, FD, 'eevee', EV + ['--budget', str(int(budget))] + (['--frames', ','.join(map(str, frames))] if step > 1 else []),
                                       'blender_anim.log', budget + 150, PRE, ENV)
            if rc == 0 and R and R['frames'] > 0:
                break
            say('  %s 第 %d 次失敗 rc %s：%s' % (shot, attempt, rc, ' | '.join(tail[-4:])[:500]))
        wall = time.time() - tS
        d = dict(rc=rc, attempt=attempt, step=step, wanted=len(frames), gpu_monitor=mon, wall_sec=round(wall, 1), result=R)
        A['shots'][shot] = d; save()
        assert rc == 0 and R and R['frames'] > 0, '%s 算圖失敗 %s' % (shot, ' | '.join(tail[-6:]))
        assert on_gpu(R.get('gpu_renderer', '')), '%s 沒有跑在 GPU 上：%s' % (shot, R.get('gpu_renderer'))
        real, made = edit.fill_gaps('%s/%s_eevee' % (FD, shot), NF[shot])
        d.update(rendered=real, filled=made, short=R['frames'] < R['wanted'])
        real_total += real; render_total += R['sec']
        A['gpu_util_max'] = max(A['gpu_util_max'], mon['util_max']); A['gpu_mem_max_mib'] = max(A['gpu_mem_max_mib'], mon['mem_max_mib'])
        per = max(R['per_frame'], 0.05); launch = max(4.0, wall - R['sec'])
        say('  %s 好了：算了 %d 格、補 %d 格，每格 %.2f 秒，共 %.0f 秒；GPU %s' % (shot, real, made, R['per_frame'], wall, mon))
        if shot == 'S1':                                 # 第一段算完再確認一次 GPU 真的有在動
            assert mon['util_max'] >= 10 or mon['mem_max_mib'] - mon['mem_start_mib'] >= 200, 'GPU 看起來沒被用到，不出片 ' + json.dumps(mon)
        if shot == 'S9A':
            continue
        enc = cut('S9' if shot == 'S9B' else shot, ['S9A', 'S9B'] if shot == 'S9B' else [shot])
        save()

    final = OUT + '/geto_animatic.mp4'
    rc, o = edit.concat(parts, final, W)
    assert rc == 0 and os.path.exists(final), '接片失敗：' + o[-400:]
    info = edit.probe(final); total = sum(NF[s] for s in ORDER if s != 'S9B')
    A.update(video=dict(file='geto_animatic.mp4', bytes=os.path.getsize(final), probe=info), frames_in_film=total,
             frames_rendered=real_total, render_sec=round(render_total, 1), per_frame_avg=round(render_total / max(real_total, 1), 3),
             wall_sec=round(time.time() - tA, 1), any_step=any(v['step'] > 1 for v in A['shots'].values()),
             any_short=any(v.get('short') for v in A['shots'].values()))
    say('動態分鏡好了', info, 'sec', round(el()))
    assert int(info.get('nb_read_frames', 0)) == total, '成片格數不對 %s/%s' % (info.get('nb_read_frames'), total)
    summary['ok'] = True; code = 0; save()

    # ───────── 2. 近景比較圖（1080p，兩種引擎）：做不完不影響上面的成品 ─────────
    try:
        C = summary['compare'] = []; CD = W + '/cmp'
        est = dict(eevee=45.0, cycles=150.0)
        for shot, fr in COMPARE:
            for engine in ('eevee', 'cycles'):
                if el() + est[engine] > T_END:
                    say('時間不夠，不做', shot, engine); C.append(dict(shot=shot, engine=engine, skipped='時間不夠')); continue
                tC = time.time()
                if engine == 'eevee':
                    rc, mon, R, tail = blender(shot, CD, 'eevee', ['--eevee-samples', '32', '--frames', fr, '--budget', '120'],
                                               'blender_cmp.log', T_END - el(), PRE, ENV)
                else:
                    rc, mon, R, tail = blender(shot, CD, 'cycles', ['--samples', '64', '--frames', fr, '--budget', '600'],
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
        say('比較圖失敗（不影響動態分鏡）', repr(e)); summary['compare_error'] = repr(e)
except SystemExit:
    pass
except Exception as e:
    say('FAILED', repr(e)); summary['error'] = repr(e)
finally:
    summary['finished'] = time.strftime('%F %T'); save()
    say('JOB_END code', code)
sys.exit(code)
