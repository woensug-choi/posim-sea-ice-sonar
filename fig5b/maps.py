from grid import *
from plot import BLUE,ERROR,Figure,FigureCanvasAgg,patheffects
from matplotlib.colors import ListedColormap
from matplotlib import rcParams
from matplotlib.font_manager import fontManager
korean = next((name for name in ("Apple SD Gothic Neo", "NanumGothic", "Noto Sans CJK KR", "Malgun Gothic")
               if name in fontManager.get_font_names()), None)
if korean is None:
    raise SystemExit("Install a Korean font (e.g. fonts-nanum) and refresh the Matplotlib font cache.")
rcParams.update({'font.family':korean,'axes.unicode_minus':False,'text.color':'#143650','axes.labelcolor':'#143650','axes.edgecolor':'#97ACB7','xtick.color':'#39586A','ytick.color':'#39586A'})
def trend(ax,d,ad=False):
    xy=d['est' if ad else 'track'][:,:2].copy()
    xy[np.r_[np.diff(d['tm'])>1,False]]=np.nan
    ax.plot(*xy.T,color='#ffcf56',lw=1.25,path_effects=[patheffects.withStroke(linewidth=1.95,foreground='#3a3747')])
    ax.scatter(0,0,s=95,edgecolors='white',linewidth=1.6,color='#e5233e',zorder=3)
def maps(tag,mode):
    data=np.load(A/(tag+'.npz'))
    fig=Figure(figsize=(6.72,6.68),dpi=190)
    FigureCanvasAgg(fig)
    ax=fig.add_axes([.065,.105,.919,.885])
    def raster(a,cmap=BLUE,vmin=0,vmax=4,alpha=1):
        return ax.pcolormesh(x,y,a,cmap=cmap,vmin=vmin,vmax=vmax,shading='nearest',antialiased=False,alpha=alpha)
    if mode=='filled':
        im=raster(np.load(A/'supplement.npz')['draft'])
    elif mode=='locations':
        rec=np.isfinite(np.load(A/'record.npz')['arrival'])
        new=np.isfinite(data['arrival'])
        levels=np.full(z.shape,np.nan);levels[rec&new]=0;levels[rec&~new]=1;levels[~rec&new]=2
        im=raster(levels,ListedColormap(['#c7d9e2','#f04411','#0052d6']),0,2)
    elif mode=='res':
        im=raster(data['draft']-z,ERROR,-.5,.5)
    elif mode=='gap':
        im=raster(np.where(valid,~np.isfinite(data['arrival']),np.nan),ListedColormap(['#b4d0d8','#ed4014']),0,1)
    else:
        if mode=='remap':
            raster(z,alpha=.28)
            im=raster(data['draft'])
        else:im=raster(z)
        if mode!='clean':trend(ax,data,tag!='record' and mode=='remap')
    ax.set(aspect='equal',xlim=(-330,350),ylim=(-320,320),xticks=[-300,-200,-100,0,100,200,300],yticks=[-300,-200,-100,0,100,200,300])
    ax.tick_params(labelsize=13,length=2,pad=2)
    if mode not in ['gap','route','locations']:
        cb=fig.colorbar(im,cax=fig.add_axes([.22,.042,.61,.021]),orientation='horizontal',
                        ticks=[-.5,-.25,0,.25,.5] if mode=='res' else [0,1,2,3,4],extend='both' if mode=='res' else 'max')
        cb.ax.tick_params(labelsize=13,length=2,pad=1)
    fig.savefig(D/(tag+'-'+mode+'.png'),facecolor='white')
    fig.clear()
if __name__=='__main__':
    for tag in ('record','constant-300-0','adaptive-300-0','adaptive-310-0'):
        for mode in (['track','filled'] if tag=='record' else [])+(['remap','res','route','gap'] if tag!='adaptive-310-0' else ['gap']):
            maps(tag,mode)
    maps('adaptive-300-0','locations')
