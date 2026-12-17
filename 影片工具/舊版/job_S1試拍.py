# Colab 端（經 colab-remote 送件；在 /content/job/ 執行）：夏油高原介紹影片，開場 S1 八秒試拍。
# 目的：確認雲端 T4 算得出來、量出每格要幾秒，並試出即時算圖引擎（EEVEE）在無螢幕環境能不能用 GPU。
# 流程：裝 Blender 5.2.2 → A 段：Cycles + T4 算 240 格 1920×1080 → 接成 mp4（另一支疊片名卡）
#       → B 段：EEVEE 各種開法各試 2 格；用得到 GPU 而且時間夠，就整段也算一次，給兩種引擎比較。
# 沒有 GPU、或 GPU 沒被用到，就不出片（不用 CPU 硬跑）。成品在 /content/out/。
import subprocess, os, re, sys, shutil, time, json, threading, urllib.request
JOB, W, OUT = '/content/job', '/content/work', '/content/out'
BL = '5.2.2'
REL = 'https://download.blender.org/release/Blender5.2/'
SHOT = os.environ.get('SHOT', 'S1')
T_END = float(os.environ.get('T_END', '3150'))        # job.py 自己最晚做到第幾秒（整件上限 60 分）
t0 = time.time()
def el(): return time.time() - t0
def say(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def sh(c, t=1800):
    r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=t)
    return r.returncode, (r.stdout + r.stderr).strip()
os.makedirs(W, exist_ok=True); os.makedirs(OUT, exist_ok=True)
summary = dict(started=time.strftime('%F %T'), ok=False, shot=SHOT); code = 1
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


KEYS = ('DEVICE', 'BENCH', 'BUDGET', 'FRAME', 'DONE', 'GPU_RENDERER', 'Error', 'Traceback', '  File', 'AssertionError')
def blender(out_dir, engine, extra, logname, timeout, pre=(), env=None):
    """跑一次 render.py。回傳 (結束碼, GPU 監看, 實測 json 或 None, log 尾巴)。"""
    cmd = ['/content/blender/blender', '-b', *pre, W + '/scene.blend', '--python-exit-code', '1', '-P', W + '/render.py', '--',
           out_dir, '--shot', SHOT, '--engine', engine, *extra]
    e = dict(os.environ); e.pop('DISPLAY', None); e.pop('WAYLAND_DISPLAY', None); e.update(env or {})
    mon = Mon(); tail = []; rc = -9
    log = open(OUT + '/' + logname, 'w')
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=W, env=e)
    killer = threading.Timer(timeout, p.kill); killer.start()
    try:
        for line in p.stdout:
            log.write(line); tail.append(line.rstrip()); tail[:] = tail[-25:]
            if line.startswith(KEYS) or 'rror' in line:
                print('   ', line.rstrip()[:300], flush=True)
        rc = p.wait()
    finally:
        killer.cancel(); log.close()
    m = mon.end()
    jp = '%s/%s_%s.json' % (out_dir, SHOT, engine)
    return rc, m, (json.load(open(jp)) if os.path.exists(jp) else None), tail


def encode(frames_dir, fps, name):
    """把一段的 PNG 接成 mp4；有片名卡就再出一支疊字版。"""
    res = {}
    plain = '%s/%s.mp4' % (OUT, name)
    rc, o = sh(f'ffmpeg -y -loglevel error -framerate {fps} -start_number 1 -i "{frames_dir}/%04d.png" '
               f'-c:v libx264 -preset medium -crf 17 -pix_fmt yuv420p -movflags +faststart "{plain}"', 900)
    assert rc == 0 and os.path.exists(plain), 'ffmpeg 失敗 ' + o[-400:]
    res['plain'] = dict(file=os.path.basename(plain), bytes=os.path.getsize(plain))
    card = '%s/title_%s.png' % (W, SHOT)
    if os.path.exists(card):
        titled = '%s/%s_titled.mp4' % (OUT, name)
        n = len([x for x in os.listdir(frames_dir) if x.endswith('.png')]); dur = n / fps
        fc = ('[1:v]format=rgba,fade=t=in:st=2.2:d=0.9:alpha=1,fade=t=out:st=%.2f:d=0.7:alpha=1[t];'
              '[0:v][t]overlay=0:0:format=auto[v]') % (dur - 1.0)
        rc, o = sh(f'ffmpeg -y -loglevel error -framerate {fps} -start_number 1 -i "{frames_dir}/%04d.png" '
                   f'-loop 1 -framerate {fps} -t {dur:.3f} -i "{card}" -filter_complex "{fc}" -map "[v]" -frames:v {n} '
                   f'-c:v libx264 -preset medium -crf 17 -pix_fmt yuv420p -movflags +faststart "{titled}"', 900)
        if rc == 0 and os.path.exists(titled):
            res['titled'] = dict(file=os.path.basename(titled), bytes=os.path.getsize(titled))
        else:
            res['titled_error'] = o[-400:]
    return res


def stills(frames_dir, tag, which):
    for f in which:
        s = '%s/%04d.png' % (frames_dir, f)
        if os.path.exists(s):
            shutil.copy(s, '%s/%s_%04d.png' % (OUT, tag, f))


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
    summary['install_sec'] = round(el(), 1)

    # ───────── A 段：Cycles + T4（12/13 驗證過的做法），整段 240 格 ─────────
    say('A 段：Cycles 開始')
    FA = W + '/frames_cycles'; tA = time.time()
    rc, mon, A, tail = blender(FA, 'cycles', ['--samples', os.environ.get('SAMPLES', '64'), '--budget', os.environ.get('BUDGET_S', '1200')],
                               'blender_cycles.log', 1700)
    summary['cycles'] = dict(rc=rc, gpu_monitor=mon, wall_sec=round(time.time() - tA, 1), result=A)
    say('A 段結束 rc', rc, 'gpu', mon, 'sec', round(el()))
    assert rc == 0 and A, 'Cycles 算圖失敗 ' + ' | '.join(tail[-6:])
    assert not A['device'].startswith('CPU'), '用 CPU 算的，不出片'
    assert mon['util_max'] >= 20 and mon['mem_max_mib'] >= 300, 'GPU 看起來沒被用到，不出片 ' + json.dumps(mon)
    assert A['frames'] == A['wanted'], '格數不對 %s/%s' % (A['frames'], A['wanted'])
    dA = '%s/%s_cycles' % (FA, SHOT)
    stills(dA, SHOT + '_cycles', (1, A['frames'] // 2, A['frames']))
    tE = time.time()
    summary['cycles']['video'] = encode(dA, A['fps'], 'geto_%s_cycles' % SHOT)
    summary['cycles']['encode_sec'] = round(time.time() - tE, 1)
    say('A 段影片好了', summary['cycles']['video'], 'sec', round(el()))
    summary['ok'] = True; code = 0; save()

    # ───────── B 段：EEVEE 試開（失敗不影響 A 段成品）─────────
    try:
        say('B 段：EEVEE 試開')
        libs = sh('ls /usr/lib64-nvidia/ 2>/dev/null | tr "\\n" " "; echo; ldconfig -p | grep -i -E "EGL_nvidia|GLX_nvidia|nvidia-glcore|vulkan" | head -20; '
                  'ls /usr/share/glvnd/egl_vendor.d/ /usr/share/vulkan/icd.d/ /etc/vulkan/icd.d/ 2>&1', 60)[1]
        summary['eevee'] = dict(libs=libs[-3000:], tries=[])
        EGLJ = '/usr/share/glvnd/egl_vendor.d/10_nvidia.json'            # 讓無螢幕的 EGL 找得到 NVIDIA（百變怪 12/12 用過同一招）
        os.makedirs(os.path.dirname(EGLJ), exist_ok=True)
        if not os.path.exists(EGLJ):
            open(EGLJ, 'w').write('{"file_format_version":"1.0.0","ICD":{"library_path":"libEGL_nvidia.so.0"}}\n')
        has_vk = any(os.path.exists(p) for p in ('/usr/share/vulkan/icd.d/nvidia_icd.json', '/etc/vulkan/icd.d/nvidia_icd.json'))
        if not has_vk:
            os.makedirs('/etc/vulkan/icd.d', exist_ok=True)
            open('/etc/vulkan/icd.d/nvidia_icd.json', 'w').write(
                '{"file_format_version":"1.0.0","ICD":{"library_path":"libGLX_nvidia.so.0","api_version":"1.3.0"}}\n')
        nv_env = {'__EGL_VENDOR_LIBRARY_FILENAMES': EGLJ, '__GLX_VENDOR_LIBRARY_NAME': 'nvidia'}
        VAR = [('opengl_nvidia', ['--gpu-backend', 'opengl'], nv_env),
               ('vulkan', ['--gpu-backend', 'vulkan'], {}),
               ('default', [], {})]
        good = None
        for name, pre, env in VAR:
            if el() > T_END - 500:
                say('時間不夠，不再試', name); break
            FB = '%s/probe_%s' % (W, name)
            rc, mon, R, tail = blender(FB, 'eevee', ['--frames', '1,120', '--budget', '150'], 'blender_eevee_%s.log' % name, 220, pre, env)
            ren = (R or {}).get('gpu_renderer', '') or ' '.join(x for x in tail if 'GPU_RENDERER' in x)
            soft = any(k in ren.lower() for k in ('llvmpipe', 'softpipe', 'swiftshader', 'lavapipe', 'software'))
            hard = ('nvidia' in ren.lower() or 'tesla' in ren.lower()) and not soft
            t = dict(name=name, rc=rc, gpu_monitor=mon, renderer=ren, uses_gpu=bool(hard), result=R, tail=tail[-8:] if rc != 0 else [])
            summary['eevee']['tries'].append(t); save()
            say('  試', name, 'rc', rc, 'renderer', ren[:160], 'gpu', mon, 'per', (R or {}).get('per_frame'))
            if rc == 0 and R and R['frames'] == 2:
                stills('%s/%s_eevee' % (FB, SHOT), '%s_eevee_probe_%s' % (SHOT, name), (1, 120))
                if hard:
                    good = (name, pre, env, R); break
        if good:
            name, pre, env, R = good
            per = R['bench']['1']; left = T_END - el() - 150
            summary['eevee']['chosen'] = name; summary['eevee']['probe_per_frame'] = per
            if per * 240 * 1.15 + 40 < left:
                say('B 段：EEVEE 整段開始（%s，試算每格 %.2f 秒）' % (name, per))
                FE = W + '/frames_eevee'; tB = time.time()
                rc, mon, E, tail = blender(FE, 'eevee', ['--budget', str(int(left - 40))], 'blender_eevee_full.log', left, pre, env)
                summary['eevee']['full'] = dict(rc=rc, gpu_monitor=mon, wall_sec=round(time.time() - tB, 1), result=E)
                say('B 段整段結束 rc', rc, 'gpu', mon, 'sec', round(el()))
                if rc == 0 and E and E['frames'] == E['wanted']:
                    dE = '%s/%s_eevee' % (FE, SHOT)
                    stills(dE, SHOT + '_eevee', (1, E['frames'] // 2, E['frames']))
                    summary['eevee']['full']['video'] = encode(dE, E['fps'], 'geto_%s_eevee' % SHOT)
            else:
                summary['eevee']['full_skipped'] = '時間不夠：每格 %.2f 秒 × 240 格，剩 %.0f 秒' % (per, left)
                say(summary['eevee']['full_skipped'])
        else:
            say('B 段：EEVEE 沒有一種開法用得到 GPU')
    except Exception as e:
        say('B 段失敗（不影響 A 段）', repr(e)); summary.setdefault('eevee', {})['error'] = repr(e)
except SystemExit:
    pass
except Exception as e:
    say('FAILED', repr(e)); summary['error'] = repr(e)
finally:
    summary['finished'] = time.strftime('%F %T'); save()
    say('JOB_END code', code)
sys.exit(code)
