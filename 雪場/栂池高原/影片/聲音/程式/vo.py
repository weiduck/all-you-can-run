import subprocess, json, os, sys, wave, hashlib
# 栂池高原旁白（2026-12-16，改自夏油 vo.py）：栂送「梅」、Eve 送「伊芙」；用法 python3 vo.py [語速] [S1,S2…]
OUT='/Users/jerry/Projects/all-you-can-run/雪場/栂池高原/影片/聲音'
W='/Users/jerry/.openmausbot/task-workspaces/9e32bec3-1cb9-409d-b684-fafb76ef49dd/029f0d1d-b851-4ad6-9cdd-840f6ca4fbde/work'; os.makedirs(W,exist_ok=True)
L={
'S1':["日本長野縣，小谷村。","標高差超過九百公尺的雪場：梅池高原。"],
'S2':["山頂一千七百零四公尺，山腳八百，","落差九百零四公尺。","十二條滑道，最長可以滑五公里。"],
'S3':["箱型纜車伊芙全長四千一百二十公尺。","模型裡另外畫了十四條吊椅，","其中兩條本季休止。"],
'S4':["搭伊芙上山。","從山麓的梅池高原站出發，","中途經過白樺站，","終點是山上的梅之森站。"],
'S5':["最陡的是冠軍滑道，","平均二十六度、最大三十五度；","另一條上級道馬之背，最大三十二度。"],
'S6':["山麓這一片都是初級道。","鐘鳴之丘平均八度，","落葉松和親之原平均只有七度。"],
'S7':["想滑最久，官方說最長可以滑五千公尺。","現在飛的是中級的榛木滑道，","一條就有三千公尺。"],
'S8':["山麓是梅池高原的旅館街，","箱型纜車的山麓站就在旁邊。"],
'S9':["地形來自國土地理院，路線來自 OpenStreetMap，","用 Blender 重建。這不是官方影片。"],
}
LIM={'S1':7,'S2':9,'S3':9,'S4':11,'S5':9,'S6':9,'S7':9,'S8':7,'S9':7}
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
