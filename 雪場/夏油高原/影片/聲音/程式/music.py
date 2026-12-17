# 自製配樂：numpy 合成，D 大調，96 BPM，冬天開闊感
import numpy as np
from scipy.signal import fftconvolve, butter, sosfilt
from scipy.io import wavfile
SR=48000; DUR=98.0; N=int(SR*DUR)
L=np.zeros(N); R=np.zeros(N)
BPM=96; B=60/BPM; BAR=4*B
rng=np.random.default_rng(7)
def f(m): return 440*2**((m-69)/12)
# I vi IV V 循環（D Bm G A），每和弦 2 小節
chords=[[50,62,66,69],[47,62,66,71],[43,62,67,71],[45,61,64,69]]
def env(n,a,r):
    e=np.ones(n); ai=min(int(a*SR),n); e[:ai]=np.linspace(0,1,ai)
    ri=min(int(r*SR),n); e[-ri:]*=np.linspace(1,0,ri); return e
def add(sig,t,gain,pan=0.0):
    i=int(t*SR); j=min(N,i+len(sig)); s=sig[:j-i]*gain
    L[i:j]+=s*np.sqrt(0.5*(1-pan)); R[i:j]+=s*np.sqrt(0.5*(1+pan))
def pad(freq,dur):
    n=int(dur*SR); t=np.arange(n)/SR; s=np.zeros(n)
    for d in (-0.12,0,0.12):
        ff=freq*2**(d/12)
        for h,a in ((1,1),(2,.35),(3,.15),(4,.07)): s+=a*np.sin(2*np.pi*ff*h*t+rng.random()*6)
    return s*env(n,1.2,1.5)/6
def bell(freq,dur=2.2):
    n=int(dur*SR); t=np.arange(n)/SR
    s=np.sin(2*np.pi*freq*t)+.4*np.sin(2*np.pi*freq*2.01*t)*np.exp(-t*6)+.2*np.sin(2*np.pi*freq*3*t)*np.exp(-t*9)
    return s*np.exp(-t*2.2)*env(n,.004,.05)
def pluck(freq,dur=.6):
    n=int(dur*SR); t=np.arange(n)/SR
    s=np.sin(2*np.pi*freq*t)+.5*np.sin(2*np.pi*freq*2*t)*np.exp(-t*10)
    return s*np.exp(-t*7)*env(n,.003,.05)
def kick():
    n=int(.35*SR); t=np.arange(n)/SR; fr=50+90*np.exp(-t*30)
    return np.sin(2*np.pi*np.cumsum(fr)/SR)*np.exp(-t*9)
def shaker():
    n=int(.08*SR); s=rng.standard_normal(n)*np.exp(-np.arange(n)/SR*60)
    return sosfilt(butter(2,6000,'hp',fs=SR,output='sos'),s)
def bass(freq,dur):
    n=int(dur*SR); t=np.arange(n)/SR
    return (np.sin(2*np.pi*freq*t)+.3*np.sin(2*np.pi*freq*2*t))*env(n,.01,.2)*np.exp(-t*.6)
# 段落強度：0-8 開場、8-60 鋪底、60-78 高點、78-86 回落、86- 收尾
def section(t):
    if t<8: return 'intro'
    if t<60: return 'body'
    if t<78: return 'peak'
    if t<86: return 'down'
    return 'outro'
bar=0; t=0.0
while t<DUR-1:
    ch=chords[(bar//2)%4]; sec=section(t)
    if bar%2==0:
        for m in ch[1:]: add(pad(f(m),2*BAR+1.5),t,.55 if sec!='peak' else .7,pan=rng.uniform(-.4,.4))
        if sec=='peak':
            for m in ch[1:]: add(pad(f(m+12),2*BAR+1.5),t,.25,pan=rng.uniform(-.6,.6))
    # 鐘聲旋律
    if sec in('intro','outro'):
        add(bell(f(ch[-1]+12)),t,.18,pan=.3)
        if sec=='intro': add(bell(f(ch[2]+12)),t+2*B,.12,pan=-.3)
    # 琶音
    arp=[ch[1],ch[2],ch[3],ch[2]+12]
    if sec in('body','down','peak'):
        step=B/2 if sec=='peak' else B
        k=0; tt=t
        while tt<t+BAR-1e-6:
            m=arp[k%4]+(12 if sec=='peak' and k%8>=4 else 0)
            add(pluck(f(m+12)),tt,.11 if sec!='peak' else .14,pan=(-.5 if k%2 else .5))
            k+=1; tt+=step
    if sec=='body' and t>=18:
        for q in range(8): add(shaker(),t+q*B/2,.05 if q%2 else .03,pan=.2)
    if sec=='peak':
        for q in range(4): add(kick(),t+q*B,.45)
        for q in range(8): add(shaker(),t+q*B/2,.08 if q%2 else .05,pan=.2)
        add(bass(f(ch[0]-12+12),BAR),t,.35)
        add(bell(f(ch[-1]+24)),t,.10,pan=-.4)
    if sec=='down': add(bass(f(ch[0]),BAR),t,.18)
    bar+=1; t+=BAR
# 殘響
n=int(2.6*SR); tt=np.arange(n)/SR
irL=rng.standard_normal(n)*np.exp(-tt*2.4); irR=rng.standard_normal(n)*np.exp(-tt*2.4)
irL/=np.sqrt((irL**2).sum()); irR/=np.sqrt((irR**2).sum())
wl=fftconvolve(L,irL)[:N]; wr=fftconvolve(R,irR)[:N]
L2=L*.75+wl*.45; R2=R*.75+wr*.45
# 柔化高頻、整體淡入淡出
sos=butter(2,9000,'lp',fs=SR,output='sos'); L2=sosfilt(sos,L2); R2=sosfilt(sos,R2)
fade=np.ones(N); fade[:int(1.5*SR)]=np.linspace(0,1,int(1.5*SR)); fo=int(4*SR); fade[-fo:]=np.linspace(1,0,fo)
st=np.stack([L2*fade,R2*fade],1); st/=np.abs(st).max()/0.89
wavfile.write('music_raw.wav',SR,(st*32767).astype(np.int16))
print('ok')
