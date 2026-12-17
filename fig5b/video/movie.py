from grid import *
import subprocess,sys
from imageio_ffmpeg import get_ffmpeg_exe
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib import rcParams
from maps import korean
rcParams.update({'font.family':korean,'axes.unicode_minus':False,'text.color':'#ebfafc','axes.labelcolor':'#bfdee7','axes.edgecolor':'#547a8a','xtick.color':'#c1dce2','ytick.color':'#c1dce2','font.size':16})
ff=get_ffmpeg_exe()
def frames():
    d=np.load(A/'adaptive-300-0.npz')
    pts=np.loadtxt(R/'shot0.txt')
    j=np.floor(pts[:,0]*RATE).astype(int)
    a=np.column_stack([d['track'][j],np.zeros((len(j),3))])
    raw=trace(scene(),a)
    assert np.max(np.linalg.norm(pts[:,1:]-a[:,:3],axis=1))<.081
    o,u=rays(a);p=o[:,None]+u*raw[:,:,None]
    p[~measured_surface(x,y,valid,p[:,:,:2])]=np.nan
    print('pings',j.min(),j.max(),np.nanpercentile(-p[:,:,2],[0,50,95,100]),flush=True)
    fig=Figure(figsize=(9.6,7.68),dpi=100,facecolor='#072637');canvas=FigureCanvasAgg(fig)
    fig.text(.055,.921,'상향 소나로 본 얼음 밑면',size=23,weight='bold')
    clock=fig.text(.948,.92,'',size=19,color='#a7e5e0',ha='right')
    ax=fig.add_axes([.126,.614,.827,.216]);fan=fig.add_axes([.126,.117,.827,.328])
    fig.text(.127,.853,'얼음 밑면의 흘수  (m)',color='#b8dce6',size=16)
    fig.text(.127,.47,'수면 아래 깊이  (m)',color='#b8dce6',size=16)
    fig.text(.955,.47,'한 번에 480방향  ·  120°',color='#b8dce6',ha='right',size=16)
    for b,dep in [(ax,12),(fan,22)]:
        b.set(xlim=(-36,36),ylim=(dep,0),xticks=np.arange(-30,31,10),yticks=([0,4,8,12] if dep==12 else [0,10,20]),facecolor='#072637')
        for side in ('bottom','right','top','left'):b.spines[side].set_visible(False)
        b.grid(color='#315263',lw=.9);b.tick_params(length=0,pad=6)
    fan.set_xlabel('소나에서 좌우로 떨어진 거리  (m)',labelpad=8)
    beam=LineCollection([],linewidth=.9,colors='#3bd3df',alpha=.24)
    fan.add_collection(beam)
    src,=fan.plot([0],[20],marker='o',markersize=10,color='#e6fff8')
    clouds=[b.scatter([],[],s=22 if b==ax else 14,linewidths=0,color='#ffca62',zorder=3) for b in (ax,fan)]
    for i,k in enumerate(j):
        vals=np.c_[p[i,:,1]-o[i,1],-p[i,:,2]]
        clock.set_text('측량 시작 후   %02d분 %02d초'%(k/RATE//60,k/RATE%60))
        for c in clouds:c.set_offsets(np.ma.masked_invalid(vals))
        src.set_data([0],[-o[i,2]])
        lines=np.stack((np.broadcast_to([0,-o[i,2]],vals.shape),vals),axis=1)
        beam.set_segments(lines)
        canvas.draw()
        yield np.asarray(canvas.buffer_rgba())[:,:,:3]
def make(shot,smoke):
    raw=np.memmap(R/f'cam{shot}.rgb',dtype=np.uint8,mode='r').reshape(-1,768,960,3)
    n=len(raw);assert n==[288,240][shot]
    stem=['Sonar','Return'][shot]
    if not smoke:
        enc=subprocess.Popen([ff,'-loglevel','error','-y','-f','rawvideo','-s',('960' if shot else '1920')+'x768','-pix_fmt','rgb24','-r','24','-i','-','-an','-c:v','libx264','-crf','15','-threads','3','-pix_fmt','yuv420p','-movflags','+faststart',str(D/f'MOSAiC-{stem}.mp4')],stdin=subprocess.PIPE)
    if not shot:f=frames()
    for i,c in enumerate(raw):
        if smoke and shot and i!=84:continue
        frame=c if shot else np.concatenate([c,next(f)],axis=1)
        if i==[115,84][shot] or smoke:
            subprocess.run([ff,'-v','error','-y','-f','rawvideo','-s',str(frame.shape[1])+'x768','-pix_fmt','rgb24','-i','-','-frames:v','1',str(D/(stem+'.png'))],input=frame.tobytes(),check=True)
            if smoke:break
        enc.stdin.write(frame.tobytes())
    if not smoke:enc.stdin.close();assert enc.wait()==0
for s in [1,0]:make(s,len(sys.argv)>1)
