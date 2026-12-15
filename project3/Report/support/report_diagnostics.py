"""Report-only postprocessing of already committed CSV snapshots.
Run from any directory: python support/report_diagnostics.py
No simulation or training is performed and no original algorithm figure is modified.
"""
from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FixedFormatter, NullLocator

root = Path(__file__).resolve().parent.parent
src = root / 'support'
def rows(name):
    with (src/name).open(newline='',encoding='utf-8') as stream:
        return list(csv.DictReader(stream))
def fit(x, y):
    x=np.log(np.array(x,dtype=float)); y=np.log(np.array(y,dtype=float))
    A=np.column_stack([x,np.ones(len(x))])
    p,b=np.linalg.lstsq(A,y,rcond=None)[0]
    s2=np.sum((y-A@np.array([p,b]))**2)/(len(x)-2)
    se=np.sqrt(s2/np.sum((x-x.mean())**2))
    return p,se
study=rows('separated_core.csv')
primary=rows('core_errors.csv')
aggregate=[]
for kind,profile,norm in [('Coupled','smooth','L2'),('Coupled','square','L1')]:
    for method in ('upwind','lax_wendroff'):
        g=[r for r in primary if r['profile']==profile and r['method']==method]
        p,se=fit([r['h'] for r in g],[r[norm] for r in g])
        aggregate.append([kind+' '+profile,method,norm,p,se,len(g),float(g[-1]['order_'+norm])])
for exp,norm,col in [('space','L2','space_L2'),('time','L2','time_L2')]:
    for method in ('upwind','lax_wendroff'):
        g=[r for r in study if r['study']==exp and r['method']==method]
        p,se=fit([r['h' if exp=='space' else 'dt'] for r in g],[r[col] for r in g])
        aggregate.append([exp.capitalize()+' (indep.)',method,norm,p,se,len(g),float(g[-1]['order'])])
with (src/'fitted_orders.csv').open('w',newline='') as stream:
    w=csv.writer(stream); w.writerow(['study','method','norm','slope','slope_standard_error','n','fine_pair_order']);w.writerows(aggregate)
out=[r'\begin{tabular}{llcrrr}',r'\toprule',r'Study & Scheme & Norm & $p_{\mathrm{fit}}\pm\mathrm{SE}$ & Points & Last pair \\',r'\midrule']
for kind,method,norm,p,se,n,last in aggregate:
    out.append(f'{kind} & '+('Upwind' if method=='upwind' else 'Lax--Wendroff')+r' & $L^'+('2' if norm=='L2' else '1')+f'$ & ${p:.3f}\\pm{se:.3f}$ & {n} & {last:.3f} '+r'\\')
out += [r'\bottomrule',r'\end{tabular}']
(root/'tables'/'fitted_orders.tex').write_text('\n'.join(out)+'\n')

# Cell-average mass per stored full step, including the periodic seam exactly once.
history=rows('core_pulse_history.csv')
frames={}
for r in history:
    frames.setdefault(int(r['step']),[]).append(r)
times=[]; mass={c:[] for c in ('reference','upwind','lax_wendroff')}
for step, rr in sorted(frames.items()):
    assert len(rr)==200 and len({r['x'] for r in rr})==200
    times.append(float(rr[0]['time']))
    for c in mass: mass[c].append(float(np.mean([float(r[c]) for r in rr])))
assert len(times)==101
fig,axs=plt.subplots(1,2,figsize=(10,3.35),layout='constrained')
styles={'reference':('Exact','#303030','-'),'upwind':('Upwind','#206eb3','--'),'lax_wendroff':('Lax–Wendroff','#d66a12',':')}
drifts={}
for name,m in mass.items():
    m=np.array(m); ratio=m/m[0]
    drifts[name]=float(np.max(np.abs(m-m[0])))
    label,color,ls=styles[name]
    for ax in axs:
        ax.plot(times,ratio,label=label,color=color,ls=ls,lw=1.7)
for i,ax in enumerate(axs):
    ax.set_xlabel('Time $t$ (dimensionless)')
    ax.set_ylabel('$M_h(t)/M_h(0)$')
    ax.set_xlim(0,.25); ax.set_ylim(.99,1.01)
    ax.grid(alpha=.25)
    if i:
        ax.set_yscale('log'); ax.set_ylim(.99,1.01)
        ax.yaxis.set_major_locator(FixedLocator([.99,1.,1.01]));ax.yaxis.set_major_formatter(FixedFormatter(['0.99','1.00','1.01']));ax.yaxis.set_minor_locator(NullLocator())
    else:
        ax.set_yticks([.99,1.,1.01])
        ax.legend(loc='upper center',ncol=3,fontsize=8,frameon=False)
axs[0].set_title('(a) Mass ratio (linear)')
axs[1].set_title('(b) Mass ratio (log)')
text='Maximum absolute drift:\n'+'\n'.join(f'{styles[k][0]}: {v:.2e}' for k,v in drifts.items())
axs[1].text(.013,.9907,text,fontsize=8,va='bottom',ha='left',bbox={'facecolor':'white','edgecolor':'none','alpha':.87})
fig.suptitle('Both schemes preserve the transported pulse mass to roundoff',fontweight='semibold',fontsize=11)
fig.savefig(root/'figures'/'fig10_core_mass_drift.pdf',bbox_inches='tight')
plt.close(fig)
with (src/'mass_drift.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['time']+list(mass));w.writerows(zip(times,*mass.values()))
print('Fitted orders (slope, standard error, last pair):')
for a in aggregate:print(a)
print('Maximum absolute mass drift:',drifts)

# Guide-compliant log-log fitted slopes, without editing the source figures.
fig, axes = plt.subplots(2, 2, figsize=(9,6.5), layout='constrained')
specs = [
    (primary,'profile','smooth','h','L2','(a) Smooth coupled','Grid width $h$','$L^2$ error'),
    (primary,'profile','square','h','L1','(b) Square pulse coupled','Grid width $h$','$L^1$ error'),
    (study,'study','space','h','space_L2','(c) Independent space','Grid width $h$','$L^2$ space error'),
    (study,'study','time','dt','time_L2','(d) Independent time',r'Time step $\Delta t$','$L^2$ time error'),
]
for ax,(data,group,value,xcol,ycol,title,xlabel,ylabel) in zip(axes.flat,specs):
    for meth,mark in [('upwind','o'),('lax_wendroff','s')]:
        g=[r for r in data if r[group]==value and r['method']==meth]
        x=np.asarray([float(r[xcol]) for r in g])
        y=np.asarray([float(r[ycol]) for r in g])
        p,se=fit(x,y)
        b=(np.log(y)-p*np.log(x)).mean()
        label,color,ls=styles[meth]
        ax.loglog(x,y,marker=mark,linestyle='none',color=color,ms=4,
                  label=f'{label}: p={p:.3f} ± {se:.3f}')
        xx=np.geomspace(x.min(),x.max(),80)
        ax.loglog(xx,np.exp(b)*xx**p,linestyle=ls,color=color,lw=1.1)
    ax.set_title(title,loc='left',fontsize=10,fontweight='semibold')
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True,which='both',alpha=.22)
    ax.legend(fontsize=8,loc='upper left',frameon=False,handletextpad=.4)
fig.suptitle('Smooth coupled accuracy differs from fixed-grid time order',fontsize=12,fontweight='semibold')
fig.savefig(root/'figures'/'fig11_fitted_refinement.pdf',bbox_inches='tight')
plt.close(fig)
