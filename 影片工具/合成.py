# -*- coding: utf-8 -*-
"""本機合成：乾淨畫面 ＋ 字卡 ＋ 字幕 ＋ 旁白 ＋ 音樂 → 成片。只用 ffmpeg，本機幾分鐘的輕量工作，不算 3D。
用法（雪場名稱放第一個；以下的資料夾都在 雪場/<名稱>/影片/ 裡）：
  python3 -I 影片工具/合成.py <雪場名稱>                 正式片/seg_<段>.mp4 → 正式片/<片名>.mp4（片名在 設定.json 的「影片」）
  python3 -I 影片工具/合成.py <雪場名稱> --audio-only     只出 聲音/旁白加音樂_<秒數>s.m4a（給人先聽旁白）
  python3 -I 影片工具/合成.py <雪場名稱> --video X.mp4 --out Y.mp4 [--crf 23]   拿任何一支一樣長的片當畫面（測試用，會自動縮放到 1920×1080）
步驟：
  1. 做字卡.py final：照 聲音/旁白時間.json 和 腳本.py 的 LEAD 出字卡、字幕和時間表（疊字_正式/final_overlays.json）
  2. 混音：各段旁白（聲音/旁白_<段>.wav）放在「該段開頭 ＋ LEAD」，音樂（聲音/音樂.wav）墊底，有人講話時音樂自動壓低，結尾 2.5 秒淡出
  3. 一次 ffmpeg：接各段畫面 → 疊字（字卡淡入淡出 0.3 秒、字幕 0.12 秒）→ 配上混音 → mp4
各段的順序、秒數、旁白起點都讀 雪場/<名稱>/影片/腳本.py（SHOTS、LEAD）。
"""
import json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "流程"))
import resort

R = resort.load(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else None)
SCRIPT = R.module("影片/腳本.py")
if SCRIPT is None:
    sys.exit("「%s」還沒有影片腳本（%s）。可以拿 雪場/夏油高原/影片/腳本.py 當範本。" % (R.name, os.path.join(R.film, "腳本.py")))
SND, OVD, FIN = [os.path.join(R.film, x) for x in ("聲音", "疊字_正式", "正式片")]
FPS, W, H = 30, 1920, 1080
ORDER = [(s[0], s[2]) for s in SCRIPT.SHOTS]                    # [(段, 秒數)]
TOTAL = float(sum(sec for _, sec in ORDER))
LEAD = {k: getattr(SCRIPT, "LEAD", {}).get(k, 0.5) for k, _ in ORDER}   # 每段旁白從該段開頭後幾秒起放
FILM_NAME = R.cfg.get("影片", {}).get("片名", R.name + "_介紹影片")
FADE_CARD, FADE_SUB, FADE_OUT = 0.30, 0.12, 2.5
MUSIC_GAIN_DB, VOICE_GAIN_DB = -3.5, 2.0


def run(cmd, timeout=1800):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        sys.exit("ffmpeg 失敗：\n" + r.stderr[-1500:])
    return r


def starts():
    t = 0.0; d = {}
    for k, sec in ORDER:
        d[k] = t; t += sec
    assert abs(t - TOTAL) < 1e-6
    return d


def audio_graph(first):
    """first：第一個聲音輸入的編號（音樂），後面每段一個旁白。回傳 (濾鏡字串, 輸出標籤)。"""
    st = starts(); fc = []; vs = []
    for i, (k, _) in enumerate(ORDER):
        ms = int(round((st[k] + LEAD[k]) * 1000)); assert ms >= 0
        fc.append("[%d:a]aresample=48000,adelay=%d:all=1,volume=%gdB[v%d]" % (first + 1 + i, ms, VOICE_GAIN_DB, i)); vs.append("[v%d]" % i)
    fc.append("%samix=inputs=%d:normalize=0:dropout_transition=0,aformat=channel_layouts=stereo,apad=whole_dur=%g,asplit=2[vo][key]" % ("".join(vs), len(vs), TOTAL))
    # 有人講話時音樂壓低（旁白當鑰匙），講完 0.6 秒內放回來
    fc.append("[%d:a]aresample=48000,atrim=end=%g,volume=%gdB[mu]" % (first, TOTAL, MUSIC_GAIN_DB))
    fc.append("[mu][key]sidechaincompress=threshold=0.05:ratio=4:attack=120:release=600:makeup=1[duck]")
    fc.append("[duck][vo]amix=inputs=2:normalize=0:dropout_transition=0,alimiter=limit=0.84:level=disabled,"
              "atrim=end=%g,afade=t=out:st=%g:d=%g[a]" % (TOTAL, TOTAL - FADE_OUT, FADE_OUT))
    return ";".join(fc), "[a]"


def audio_inputs():
    a = ["-i", os.path.join(SND, "音樂.wav")]
    for k, _ in ORDER:
        a += ["-i", os.path.join(SND, "旁白_%s.wav" % k)]
    return a


def check_voice():
    """旁白放得進去嗎：每段最後一個字要在片長之內，而且不能壓到下一段的第一個字。"""
    T = json.load(open(os.path.join(SND, "旁白時間.json"), encoding="utf-8")); st = starts(); rows = []; prev_end = -1.0
    for k, sec in ORDER:
        a = st[k] + LEAD[k] + T[k]["lines"][0][0]; b = st[k] + LEAD[k] + T[k]["lines"][-1][1]
        assert a - prev_end >= 0.4, "%s 的旁白離上一段太近（%.2f 秒）" % (k, a - prev_end)
        assert b <= TOTAL - 0.5, "%s 的旁白太晚結束（%.2f）" % (k, b)
        rows.append((k, a, b, st[k] + sec - b)); prev_end = b
    return rows


def main():
    av = sys.argv[1:]; opt = lambda f, d=None: av[av.index(f) + 1] if f in av else d
    video = opt("--video"); crf = int(opt("--crf", "20")); t00 = time.time()
    rows = check_voice()
    for k, a, b, tail in rows:
        print("  %s 旁白 %6.2f–%6.2f 秒（離該段結束 %+.2f 秒）" % (k, a, b, tail))

    if "--audio-only" in av:
        out = opt("--out", os.path.join(SND, "旁白加音樂_%ds.m4a" % TOTAL)); g, lab = audio_graph(0)
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-threads", "4"] + audio_inputs() +
            ["-filter_complex", g, "-map", lab, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out])
        print("混音：%s（%.1f 秒做完）" % (out, time.time() - t00)); return

    # 1. 字卡和字幕（時間照配音）
    os.makedirs(OVD, exist_ok=True)
    run([sys.executable, "-I", os.path.join(HERE, "做字卡.py"), R.name, OVD, "final", os.path.join(SND, "旁白時間.json")])
    items = json.load(open(os.path.join(OVD, "final_overlays.json"), encoding="utf-8"))["items"]

    # 2. 畫面來源
    a = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-threads", "6"]
    if video:
        a += ["-i", video]; pre = "[0:v]fps=%d,scale=%d:%d:flags=bicubic,setsar=1[bg]" % (FPS, W, H)
    else:
        parts = [os.path.join(FIN, "seg_%s.mp4" % k) for k, _ in ORDER]
        miss = [p for p in parts if not os.path.exists(p)]
        if miss:
            sys.exit("還缺畫面：" + "、".join(os.path.basename(p) for p in miss))
        lst = os.path.join(FIN, "concat.txt"); open(lst, "w", encoding="utf-8").write("".join("file '%s'\n" % p for p in parts))
        a += ["-f", "concat", "-safe", "0", "-i", lst]; pre = "[0:v]setpts=PTS-STARTPTS[bg]"
    out = opt("--out", os.path.join(FIN, FILM_NAME + ".mp4"))

    # 3. 疊字：每張圖只在自己那幾秒有畫面（-loop 1 -t），挪到全片時間，淡入淡出做在透明度上
    fc = [pre]; cur = "bg"; n_in = 1
    for j, it in enumerate(items):
        t0, t1 = it["t0"], it["t1"]; d = t1 - t0; f = FADE_SUB if it["kind"] == "sub" else FADE_CARD
        fin = 0.0 if it.get("joined") else f          # 接在同一組前一張後面（只是多一行）：不淡入，免得前面幾行閃一下
        fout = 0.0 if it.get("chained") else f        # 後面緊接同一組的下一張：不淡出
        a += ["-loop", "1", "-framerate", str(FPS), "-t", "%.3f" % d, "-i", os.path.join(OVD, it["file"])]
        ch = "[%d:v]format=rgba" % n_in
        if fin:
            ch += ",fade=t=in:st=0:d=%g:alpha=1" % fin
        if fout:
            ch += ",fade=t=out:st=%.3f:d=%g:alpha=1" % (d - fout, fout)
        fc.append("%s,setpts=PTS-STARTPTS+%.3f/TB[p%d]" % (ch, t0, j))
        fc.append("[%s][p%d]overlay=0:0:format=auto:eof_action=pass[o%d]" % (cur, j, j)); cur = "o%d" % j; n_in += 1
    fc.append("[%s]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]" % cur)
    g, lab = audio_graph(n_in); a += audio_inputs()
    a += ["-filter_complex", ";".join(fc) + ";" + g, "-map", "[v]", "-map", lab, "-frames:v", str(int(TOTAL * FPS)),
          "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p",
          "-r", str(FPS), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
          "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out]
    run(a, timeout=3000)
    p = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                        "stream=codec_name,width,height,r_frame_rate,nb_read_frames,pix_fmt,sample_rate,channels:format=duration,size",
                        "-of", "default=nw=1", out], capture_output=True, text=True, timeout=600).stdout
    print(p.strip()); print("成片：%s（疊字 %d 張，%.0f 秒做完）" % (out, len(items), time.time() - t00))


if __name__ == "__main__":
    main()
