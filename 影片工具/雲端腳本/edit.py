# -*- coding: utf-8 -*-
"""介紹影片：接片用的小工具（只叫 ffmpeg，不碰 Blender）。雲端的 job.py 會用；本機也能拿假畫面測。
  fill_gaps(資料夾, 格數)                 隔格算的時候，把沒算的格子用前一格補上（做連結，不複製）
  segment(畫面資料夾們, 格數, 疊字, 成品)   一段的 PNG → mp4，照時間疊上字；給兩個資料夾就是前後兩段溶接（S9 冬 → 夏）
  concat(各段 mp4, 成品)                   把各段直接接起來（不重新壓）
"""
import os, subprocess
FPS = 30
DISSOLVE = (2.5, 3.0)                       # S9：第幾秒開始溶、溶幾秒
X264 = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-r', str(FPS), '-video_track_timescale', '15360']


def x264(crf=20, preset='veryfast'):
    return ['-c:v', 'libx264', '-preset', preset, '-crf', str(crf), '-r', str(FPS), '-video_track_timescale', '15360']
TAGS = ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']


def ff(args, timeout=900):
    r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *args], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def fill_gaps(d, n):
    """回傳 (真的算出來的格數, 補上的格數)。"""
    have = [f for f in range(1, n + 1) if os.path.exists('%s/%04d.png' % (d, f))]
    assert have, d + ' 裡一格都沒有'
    last = have[0]; real = set(have); made = 0
    for f in range(1, n + 1):
        if f in real:
            last = f
        else:
            os.symlink('%04d.png' % last, '%s/%04d.png' % (d, f)); made += 1
    return len(have), made


def segment(srcs, n, items, dst, ovdir, timeout=900, start=1, crf=20, preset='veryfast'):
    """srcs：一個或兩個 PNG 資料夾；items：[{file, t0, t1}]（秒，這一段開頭起算）。回傳 (結束碼, 訊息)。
    start：第一張 PNG 的編號（整段都算就是 1；只試算中間一小段時給那一段的第一格）。crf 越小畫質越好、檔越大。"""
    X = x264(crf, preset)
    a = []
    for s in srcs:
        a += ['-framerate', str(FPS), '-start_number', str(start), '-i', s + '/%04d.png']
    k = len(srcs)
    for it in items:
        a += ['-i', os.path.join(ovdir, it['file'])]

    def graph(last):
        fc = []; cur = '0:v'
        if k == 2:
            # 兩段時間對齊著溶接：前段留到溶完、後段從開始溶的地方切進來，用 xfade 疊。
            # （動態分鏡用的是 blend 逐點算式，540p 240 格就壓了 82.2 秒；xfade 快很多，畫面一樣）
            t0, d = DISSOLVE
            fc.append("[0:v]trim=end=%g,setpts=PTS-STARTPTS,format=gbrp[xa];[1:v]trim=start=%g,setpts=PTS-STARTPTS,format=gbrp[xb];"
                      "[xa][xb]xfade=transition=fade:duration=%g:offset=%g[x0]" % (t0 + d, t0, d, t0)); cur = 'x0'
        for j, it in enumerate(items):
            fc.append("[%s][%d:v]overlay=0:0:format=auto:enable='gte(t,%.3f)*lt(t,%.3f)'[o%d]" % (cur, k + j, it['t0'], it['t1'], j))
            cur = 'o%d' % j
        fc.append('[%s]%s[v]' % (cur, last))
        return ';'.join(fc)
    rc, o = ff(a + ['-filter_complex', graph('scale=out_color_matrix=bt709:out_range=tv,format=yuv420p'), '-map', '[v]',
                    '-frames:v', str(n), *X, *TAGS, '-movflags', '+faststart', dst], timeout)
    if rc != 0 or not os.path.exists(dst):          # 舊版 ffmpeg 不吃上面的寫法時，退回最單純的轉色
        rc, o2 = ff(a + ['-filter_complex', graph('format=yuv420p'), '-map', '[v]', '-frames:v', str(n), *X,
                         '-movflags', '+faststart', dst], timeout)
        o = 'fallback（第一次：%s）%s' % (o[-200:], o2[-300:])
    return rc, o


def concat(parts, dst, workdir):
    lst = os.path.join(workdir, 'concat.txt')
    open(lst, 'w').write(''.join("file '%s'\n" % p for p in parts))
    return ff(['-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', '-movflags', '+faststart', dst])


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames', '-show_entries',
                        'stream=width,height,r_frame_rate,nb_read_frames,pix_fmt:format=duration,size', '-of', 'default=nw=1', path],
                       capture_output=True, text=True, timeout=300)
    return dict(x.split('=', 1) for x in r.stdout.strip().split('\n') if '=' in x)
