from grid import *
from plot import Figure,FigureCanvasAgg
from matplotlib import rcParams
from matplotlib.collections import LineCollection
from matplotlib.font_manager import fontManager
korean = next((name for name in ("Apple SD Gothic Neo", "NanumGothic", "Noto Sans CJK KR", "Malgun Gothic")
               if name in fontManager.get_font_names()), None)
if korean is None:
    raise SystemExit("Install a Korean font (e.g. fonts-nanum) and refresh the Matplotlib font cache.")
rcParams.update({'font.family':korean,'axes.unicode_minus':False,'text.color':'#143650','axes.labelcolor':'#143650','axes.edgecolor':'#97ACB7','xtick.color':'#39586A','ytick.color':'#39586A'})
reports={}
sim=scene()
for tag in ['constant-300-0','adaptive-300-0']:
    # The full-map model keeps roll, pitch and yaw at zero. Re-trace just
    # the two displayed pings so archived XYZ tracks suffice for this plot.
    track=np.load(A/(tag+'.npz'))['track']
    legs=json.loads((A/(tag+'.json')).read_text())['legs']
    x0=100.
    idx=[]
    for lane in (1,2):
        _,_,_,_,end,n=next(leg for leg in legs if leg[0]==lane)
        idx.append(end-n+np.abs(track[end-n:end,0]-x0).argmin())
    a=np.column_stack([track[idx],np.zeros((2,3))])
    o,u=rays(a);p=o[:,None]+u*trace(sim,a)[:,:,None]
    take=measured_surface(x,y,valid,p[:,:,:2])
    p[~take]=np.nan
    low=np.nanmin(p[:,:,1],axis=1)
    high=np.nanmax(p[:,:,1],axis=1)
    reports[tag]={'ping':list(map(int,idx)),'o':o.tolist(),'low':low.tolist(),'high':high.tolist(),'supported':np.sum(take,axis=1).tolist(),'intersection':float(min(high)-max(low))}
    fig=Figure(figsize=(9,4.94),dpi=165)
    FigureCanvasAgg(fig)
    ax=fig.add_axes([.112,.18,.862,.78])
    prof=z[:,np.argmin(abs(x-x0))]
    ax.fill_between(y,prof,0,color='#c7d9e2')
    ax.plot(y,prof,lw=2.4,color='#102f46')
    for n,c in enumerate(['#007876','#cc4b12']):
        ends=p[n,:,1:3]*[1,-1];start=o[n,1:3]*[1,-1]
        lines=np.stack((np.broadcast_to(start,ends.shape),ends),axis=1)
        ax.add_collection(LineCollection(lines,colors=c,linewidths=.7,alpha=.135))
        ax.scatter(*ends.T,c=c,s=5,zorder=4)
        ax.scatter(*start,c=c,s=105,marker='o',zorder=5,edgecolors='white',linewidths=1.5)
    ax.set(xlim=(-12,102),ylim=(24,0),yticks=[0,5,10,15,20],xticks=[0,23,46,63,90],xlabel='투입구에서 위쪽으로 잰 거리 (m)',ylabel='수면 아래 깊이 (m)')
    ax.tick_params(labelsize=17,length=4,pad=3)
    ax.xaxis.label.set_size(17);ax.yaxis.label.set_size(17)
    for k in ['top','right']:ax.spines[k].set_visible(False)
    fig.savefig(D/(tag+'-section.png'),facecolor='white')
    fig.clear()
(D/'section.json').write_text(json.dumps(reports,indent=2));print(reports)
