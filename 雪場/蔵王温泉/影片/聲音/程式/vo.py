import subprocess, json, os, sys, wave, hashlib
# 蔵王温泉旁白（2026-12-16，改自栂池 vo.py）；用法 python3 vo.py [語速] [S1,S2…]
OUT='/Users/jerry/Projects/all-you-can-run/雪場/蔵王温泉/影片/聲音'
W='/Users/jerry/.openmausbot/task-workspaces/9e32bec3-1cb9-409d-b684-fafb76ef49dd/029f0d1d-b851-4ad6-9cdd-840f6ca4fbde/work_zao'; os.makedirs(W,exist_ok=True)
# 念法對照（字幕照腳本.py 原文，這裡是送給美佳念的字）：
# 蔵王→藏王（測過「藏王」與「葬王」輸出相同＝念ㄗㄤˋ）、樹氷→樹冰、地蔵→地藏、ザンゲ坂→懺悔坂、ユートピア→烏托邦、
# 百万人→百萬人、横倉のカベ→橫倉之壁、ハーネンカム→哈嫩卡姆、竜山→龍山、上の台→上之台、パラダイス→天堂、
# ダイヤモンドバレー→鑽石谷、黒姫→黑姬、黒姫スーパージャイアント→黑姬超級大迴轉；數字念國字；字母 A 送「A.」美佳才念字母名
L={
'S1':["日本山形縣，山形市。","山腳就是溫泉街的大雪場：藏王溫泉。"],
'S2':["山頂標高一千六百六十一公尺。","十四片雪面，十二條滑道，","最長能滑大約十公里。"],
'S3':["官方數字：纜車三條、箱型纜車一條，","吊椅二十六條。","並排的 A.、B 線，模型裡只畫一條。"],
'S4':["搭藏王纜車上山。","第一段是山麓線，","從藏王山麓站到樹冰高原站。"],
'S4B':["在樹冰高原站換山頂線，","終點是地藏山頂站，","整座雪場最高的地方。"],
'S7':["從山頂往下滑。","先走中級的懺悔坂，","再接樹冰原滑道。"],
'S7B':["接著是烏托邦、百萬人兩片雪面。","官方說，全山最長可以滑大約十公里。"],
'S7C':["最後從橫倉雪面，","滑回山麓的纜車站。"],
'S5':["這面牆叫橫倉之壁，","官方標示三十八度。","另一條上級道：哈嫩卡姆 A.、B。"],
'S6':["溫泉街旁邊是龍山、上之台、中森幾片雪面。","官方說，全山有四成是初級。"],
'S6B':["往上是中央、天堂、菖蒲沼，","還有鑽石谷。"],
'S6C':["南邊是黑姬和大森，","黑姬超級大迴轉滑道就在這裡。"],
'S8':["山腳就是藏王溫泉的溫泉街，","纜車站和旅館都在這裡。"],
'S9':["地形來自國土地理院，路線來自 OpenStreetMap，","用 Blender 重建。這不是官方影片。"],
}
LIM={'S1':7,'S2':9,'S3':11,'S4':9,'S4B':9,'S7':9,'S7B':9,'S7C':9,'S5':9,'S6':8,'S6B':8,'S6C':8,'S8':7,'S9':8}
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
