import subprocess, json, os, sys, wave, hashlib
# 2026-12-15 返工：字母 A 改送「A.」、SAJ 改送「S.A.J」（不加尾句點，避免 J 後停頓），美佳才會念字母名（whisper 驗過）
OUT='/Users/jerry/Projects/all-you-can-run/雪場/夏油高原/影片/聲音'
W='/Users/jerry/.openmausbot/task-workspaces/9e32bec3-1cb9-409d-b684-fafb76ef49dd/546925ee-0867-4b00-932a-1f1ef073edc8/work'; os.makedirs(W,exist_ok=True)
L={
'S1':["日本東北，岩手縣北上市。","官網自稱 King of snow 的雪場：夏油高原。"],
'S2':["山頂標高一千零七十公尺，山腳六百四十，","落差四百三十公尺。","十四條滑道，五條纜車。"],
'S3':["兩條箱型纜車、一條四人吊椅、兩條雙人吊椅。","最長的第一箱型纜車一千七百四十公尺，直上山頂。"],
'S4':["先看 A. 區。","主滑道 A. 一全長兩千一百二十公尺，","是全場最長的一條，","平均坡度十一度，晚上還能夜滑。"],
'S5':["中間的 B 區比較兇。","B 三最大坡度三十六度，全場最陡；","B 二最大三十三度，不壓雪。"],
'S6':["北邊是 C 區。","C 四是一千五百七十公尺的初級道，","C 二是 S.A.J 公認滑道。"],
'S7':["想滑最久，從山頂走 A. 六全景道，","接 C 四一路繞回基地，","加起來將近三公里。"],
'S8':["山腳的基地有圓頂大廳、天然溫泉和住宿，","停車場三千個車位。"],
'S9':["地形來自國土地理院，路線來自 OpenStreetMap，","用 Blender 重建。這不是官方影片。"],
}
LIM={'S1':7,'S8':7,'S9':7,'S2':9,'S3':9,'S5':9,'S6':9,'S4':11,'S7':9}
GAP=0.22; HEAD=0.08
def dur(p):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]))
def gen(seg,rate):
    parts=[]
    for i,t in enumerate(L[seg]):
        h=hashlib.md5(t.encode()).hexdigest()[:8]; a=f'{W}/{seg}_{i}_{rate}_{h}.aiff'; w=f'{W}/{seg}_{i}_{rate}_{h}.wav'
        if not os.path.exists(a): subprocess.run(['say','-v','Meijia','-r',str(rate),'-o',a,t],check=True)
        subprocess.run(['ffmpeg','-loglevel','error','-y','-threads','2','-i',a,'-af',
          'silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse',
          '-ar','48000','-ac','1','-c:a','pcm_s16le',w],check=True)
        parts.append(w)
    return parts
base=int(sys.argv[1]) if len(sys.argv)>1 else 180
ONLY=sys.argv[2].split(',') if len(sys.argv)>2 else list(L)
JP=f'{OUT}/旁白時間.json'
res=json.load(open(JP)) if os.path.exists(JP) else {}; report=[]
for seg in ONLY:
    for rate in [base, int(base*1.05), int(base*1.1)]:
        parts=gen(seg,rate)
        ds=[dur(p) for p in parts]
        total=HEAD*2+sum(ds)+GAP*(len(ds)-1)
        if total<=LIM[seg]: break
    t=HEAD; lines=[]
    for d in ds:
        lines.append([round(t,2),round(t+d,2)]); t+=d+GAP
    # build file
    sil=f'{W}/sil_gap.wav'; hd=f'{W}/sil_head.wav'
    for f,s in [(sil,GAP),(hd,HEAD)]:
        subprocess.run(['ffmpeg','-loglevel','error','-y','-f','lavfi','-i',f'anullsrc=r=48000:cl=mono','-t',str(s),'-c:a','pcm_s16le',f],check=True)
    seq=[hd]
    for i,p in enumerate(parts):
        seq.append(p); seq.append(sil if i<len(parts)-1 else hd)
    lst=f'{W}/{seg}.txt'; open(lst,'w').write(''.join(f"file '{os.path.abspath(x)}'\n" for x in seq))
    out=f'{OUT}/旁白_{seg}.wav'
    subprocess.run(['ffmpeg','-loglevel','error','-y','-f','concat','-safe','0','-i',lst,'-af','loudnorm=I=-18:TP=-2:LRA=7','-ar','48000','-ac','1','-c:a','pcm_s16le',out],check=True)
    sec=round(dur(out),2)
    res[seg]={'sec':sec,'lines':lines}
    report.append(f'{seg} rate={rate} sec={sec} lim={LIM[seg]} {"OVER" if sec>LIM[seg] else "ok"}')
res={k:res[k] for k in L if k in res}
json.dump(res,open(JP,'w'),ensure_ascii=False,indent=1)
print('\n'.join(report))
