"""Comparative DC copper-only estimates from the zipped artwork.
Usage: python scripts/dc_paths.py [path to earlier release]
Ideal pad contacts. No solder, loads, GND return, temperature or AC model.
"""
from verify_fabrication import root,analyze
from pathlib import Path
import json,sys,math
import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix,csgraph
from scipy.sparse.linalg import spsolve
rho=1.724e-5 # assumed Cu resistivity Ohm mm
via_wall=.020 # assumed, not a fabrication promise
z={'gtl':0.,'g2':.6897,'g3':.8137}
t={'gtl':.035,'g2':.0152,'g3':.0152}
pairs={'/LX1':('U1.6 U1.7 U1.62','L1.2'),'/LX2':('U1.10 U1.11 U1.63','L1.1'),
       '/BAT':('P1.1','R4.2'),'/BAT_P':('R4.1','U1.64'),'/VIO_P':('U1.61','R2.2'),
       '/VIO':('R2.1','Q1.5 Q1.6 Q1.7 Q1.8 Q1.9'),'/VBUS':('J1.A4B9 J1.B4A9','Q1.1 Q1.2 Q1.3')}
def solve(r,n,dx):
    shapes=r['copper'][n]
    vs=[(x,y) for x,y,net,_ in r['vias'] if net==n]
    # Contract ideal contact nodes, including copper at each hole rim.
    edges=[];k=2;last={}
    for layer in z:
        if layer not in shapes:continue
        g=shapes[layer]
        x,y,u,v=g.bounds
        xs=(np.arange(math.floor(x/dx),math.ceil(u/dx))+.5)*dx
        ys=(np.arange(math.floor(y/dx),math.ceil(v/dx))+.5)*dx
        X,Y=np.meshgrid(xs,ys)
        mask=sh.contains_xy(g,X,Y)
        ix=np.full(X.shape,-1,dtype=np.int32)
        ix[mask]=np.arange(k,k+mask.sum())
        k+=int(mask.sum())
        if layer=='gtl':
            for side,pads in enumerate(pairs[n]):
                for pin in pads.split():
                    p=r['pads'][tuple(pin.split('.'))]
                    cm=mask & sh.contains_xy(p,X,Y)
                    assert cm.any(),(n,pin)
                    ix[cm]=side
        for m,(vx,vy) in enumerate(vs):
            j=np.where(np.abs(xs-vx)<.23)[0];i=np.where(np.abs(ys-vy)<.23)[0]
            W=np.ix_(i,j)
            ring=(np.hypot(X[W]-vx,Y[W]-vy)<=.15+dx*.85)&mask[W]
            assert ring.any(),(vx,vy,layer)
            part=ix[W];key=int(part[ring].min())
            part[ring]=key;ix[W]=part
            if m in last:
                prev,h=last[m]
                edges.append(([key],[prev],[math.pi*.30*via_wall/rho/(z[layer]-h)]))
            last[m]=(key,z[layer])
        for a,b in [(ix[:-1],ix[1:]),(ix[:,:-1],ix[:,1:])]:
            ok=(a>=0)&(b>=0)&(a!=b)
            edges.append((a[ok],b[ok],np.full(ok.sum(),t[layer]/rho)))
    a,b,c=[np.concatenate(v) for v in zip(*edges)]
    M=coo_matrix((c,(a,b)),shape=(k,k)).tocsr()
    M+=M.T
    k0,idx=csgraph.connected_components(M)
    assert idx[0]==idx[1]
    selection=np.flatnonzero(idx==idx[0])
    L=csgraph.laplacian(M).tocsr()[selection,:][:,selection]
    V=np.r_[1.,0.,spsolve(L[2:,2:],-L[2:,0].toarray().ravel())]
    P=L@V
    assert abs(P[0]+P[1])<1.e-6 and P[0]>0 and np.max(abs(P[2:]))<1.e-6
    return round(1000/P[0],5)
if __name__=='__main__':
    q=analyze(root)
    prior=analyze(Path(sys.argv[1])) if len(sys.argv)>1 else None
    report={'units':'mOhm','model':'DC square sheet mesh, ideal entire pad contacts and via rims, no return or components',
            'copper_ohm_mm':rho,'via_wall_assumption_mm':via_wall,'thickness_mm':t,'depth_mm':z,'contacts':pairs,'by_grid_mm':{}}
    for d in [.050,.035]:
        table={}
        for n in pairs:
            row={'current':solve(q,n,d)}
            if prior and n in ['/BAT','/LX1','/LX2']:
                old=solve(prior,n,d)
                row.update(previous=old,reduction_pct=round((1-row['current']/old)*100,2))
            table[n]=row
            print(d,n,row,flush=True)
        report['by_grid_mm'][str(d)]=table
    if prior:report['previous_directory']=Path(sys.argv[1]).name
    (root/'reports/DC_estimates.json').write_text(json.dumps(report,indent=2),encoding='utf8')
