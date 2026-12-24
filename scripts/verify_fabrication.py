"""Audit physical CAM connectivity independent of KiCad fill data.
Run with numpy, shapely 2, kiutils, gerbonara. All internal distances in mm.
Optional DC sheet model requires SciPy. Only use with this exact 1-up frame.
"""
import sys,math,json,zipfile,csv,tempfile,itertools
from pathlib import Path
from collections import defaultdict, Counter
import numpy as np
import shapely as sh
from gerbonara import GerberFile,ExcellonFile
from gerbonara.utils import MM
from kiutils.utils.sexpr import parse_sexp
from math import hypot
from shapely import Point,box,LineString,Polygon,union_all
from shapely.affinity import rotate
from functools import lru_cache

root=Path(__file__).resolve().parents[1]
name='ip2369_45w_charger'
def subs(s,k):return [x for x in s if type(x)==list and x and x[0]==k]
def get(s,k):return subs(s,k)[0]
def readcam(root):
    with tempfile.TemporaryDirectory() as td:
        z=zipfile.ZipFile(root/'production/gerbers.zip')
        assert z.testzip() is None and all(Path(p).name==p for p in z.namelist())
        z.extractall(td)
        ger={f.suffix[1:]:GerberFile.open(f) for f in Path(td).iterdir() if f.suffix!='.drl'}
        dr={k:ExcellonFile.open(next(Path(td).glob('*-'+k+'.drl'))) for k in ['PTH','NPTH']}
    for o in [*ger.values(),*dr.values()]:o.offset(-17.6,-24.75,unit=MM)
    return ger,dr
def shape(o):
    ty=type(o).__name__
    if ty=='Region':
        assert not any(o.arc_centers)
        return Polygon(o.outline).buffer(0)
    if ty=='Line':return LineString([(o.x1,o.y1),(o.x2,o.y2)]).buffer(o.aperture.diameter/2,quad_segs=24)
    assert ty=='Flash',ty
    ap=type(o.aperture).__name__
    if ap in ['ExcellonTool','CircleAperture']:return Point(o.x,o.y).buffer(o.aperture.diameter/2,quad_segs=24)
    if ap=='RectangleAperture':return box(*sum(o.bounding_box(),()))
    if ap=='ObroundAperture':
        (x,y),(u,v)=o.bounding_box()
        r=min(u-x,v-y)/2
        return LineString([(x+r,y+r),(u-r,v-r)]).buffer(r,quad_segs=24)
    assert ap=='ApertureMacroInstance'
    parts=[]
    for p in o.to_primitives(unit=MM):
        assert p.polarity_dark
        if type(p).__name__=='ArcPoly': parts.append(Polygon(p.outline))
        elif type(p).__name__=='Circle':parts.append(Point(p.x,p.y).buffer(p.r,quad_segs=24))
        elif type(p).__name__=='Rectangle':parts.append(rotate(box(p.x-p.w/2,p.y-p.h/2,p.x+p.w/2,p.y+p.h/2),p.rotation,use_radians=True))
        else:raise ValueError(p)
    return union_all(parts)
layers=['gtl','g1','g2','g3','g4','gbl']
def analyze(root):
    ger,dr=readcam(root)
    nl=parse_sexp((root/(name+'.net')).read_text(encoding='utf8'))
    nets={(get(p,'ref')[1],str(get(p,'pin')[1])):get(n,'name')[1] for n in subs(get(nl,'nets'),'net') for p in subs(n,'node')}
    parent={}
    def find(x):
        if x not in parent:parent[x]=x
        if parent[x]!=x:parent[x]=find(parent[x])
        return parent[x]
    def merge(x,y):
        parent[find(x)]=find(y)
    drills={k:[shape(o) for o in v.objects] for k,v in dr.items()}
    holes=union_all(drills['PTH']+drills['NPTH'])
    pad={};layer_islands=[];plate=[];geoms=[]
    for k in layers:
        shapes=[]
        for o in ger[k].objects:
            assert o.polarity_dark
            if type(o).__name__=='Arc':
                assert o.x1<0 or o.x1>38.8 # frame fiducials
                continue
            poly=shape(o)
            if not poly.intersects(box(0,0,38.8,24.5)):continue
            shapes.append(poly)
            if k=='gtl' and type(o).__name__=='Flash' and '.P' in o.attrs:
                pair=tuple(o.attrs['.P'][:2])
                assert pair not in pad
                pad[pair]=poly
        copper=union_all(shapes).difference(holes)
        islands=[p for p in sh.get_parts(copper) if p.area>1.e-7]
        geoms.append(copper)
        tree=sh.STRtree(islands)
        for i,d in enumerate(drills['PTH']):
            hits=tree.query(d.buffer(.005),predicate='intersects')
            assert len(hits)==1,(k,i,len(hits))
            merge(('drill',i),(k,int(hits[0])))
        if k=='gtl':
            for r,d in pad.items():
                hits=tree.query(d,predicate='intersects')
                assert len(hits)==1,(r,hits)
                merge(('pad',r),('gtl',int(hits[0])))
        layer_islands.append(islands)
    assert set(pad)==set(nets),[set(pad)-set(nets),set(nets)-set(pad)]
    groups=defaultdict(set);ids=defaultdict(set)
    for r,n in nets.items():
        idx=find(('pad',r))
        groups[idx].add(n);ids[n].add(idx)
    assert all(len(v)==1 for v in ids.values()),'open circuit'
    assert [s for s in groups.values() if len(s)>1]==[{'/NTC','Net-(JP1-A)'}],groups
    names={idx:sorted(s)[0] for idx,s in groups.items()}
    per_net=defaultdict(dict)
    floats=[]
    for k,iss in zip(layers,layer_islands):
        for i,o in enumerate(iss):
            idx=find((k,i))
            if idx not in names:
                floats.append((k,round(o.area,7),o.bounds))
                continue
            n=names[idx]
            per_net[n][k]=per_net[n].get(k,Polygon()).union(o)
    assert not floats, floats[:3]
    for k in ['g1','g4','gbl']:
        assert per_net['GND'][k].geom_type=='Polygon'
    vias=[];slots=[];jnp=[];panel=[]
    for i,o in enumerate(dr['PTH'].objects):
        if type(o).__name__=='Flash':
            vias.append((o.x,o.y,names[find(('drill',i))],drills['PTH'][i]))
        else:slots.append(drills['PTH'][i])
    for g in drills['NPTH']:
        if .2<g.centroid.y<24.3 and 0<g.centroid.x<38.8:jnp.append(g)
        else:panel.append(g)
    assert len(slots)==4 and len(jnp)==2 and len(panel)==24
    def minspace(a,b=None):
        return round(float(np.min(sh.STRtree(a).query_nearest(a if b is None else b, exclusive=b is None,return_distance=True)[1])),5)
    masks=[shape(x) for x in ger['gts'].objects]
    mask=union_all(masks)
    mask_web=minspace(list(sh.get_parts(mask)))
    paste=[shape(x) for x in ger['gtp'].objects]
    smear=[(i,round(x.difference(mask).area,5)) for i,x in enumerate(paste) if x.difference(mask).area>1.e-5]
    assert not smear,smear
    tree=sh.STRtree(list(pad.values()))
    windows=defaultdict(list)
    for i,x in enumerate(paste):
        hit=[j for j in tree.query(x,predicate='intersects') if x.difference(pad[list(pad)[j]]).area<.00001]
        assert len(hit)==1,(i,hit)
        r=list(pad)[hit[0]]
        assert x.difference(pad[r]).area<.00001,(i,r)
        windows[r].append(x)
    placed={r['Designator'] for r in csv.DictReader((root/'production/JLCPCB_CPL.csv').open())}
    assert {ref for ref,pin in windows}==placed
    missing={r for r in pad if r[0] in placed and r not in windows}
    assert missing=={('J1',str(j)) for j in range(1,5)},missing
    dvia=[q[-1] for q in vias]
    qa=dict(copper_layers=6,pads=len(nets),logical_nets=len(ids),physical_networks=len(groups),expected_tie='JP1 /NTC + Net-(JP1-A)',unexpected_shorts=0,opens=0,floating_copper=0,plated_vias=len(vias),J1_PTH=len(slots),J1_NPTH=len(jnp),min_via_to_J1_slot_mm=minspace(dvia,slots),min_via_to_J1_NPTH_mm=minspace(dvia,jnp),min_via_to_rail_NPTH_mm=minspace(dvia,panel),min_via_via_mm=minspace(dvia),stencil_windows=len(paste),pasted_parts=len(placed),min_stencil_web_mm=minspace(paste),u1_ground_ep_paste_pct=round(100*sum(q.area for q in windows['U1','65'])/pad['U1','65'].area,2))
    stree=sh.STRtree(paste)
    overlaps=[paste[i].intersection(paste[j]) for i,j in stree.query(paste,predicate='intersects').T if i<j and paste[i].intersection(paste[j]).area>1e-7]
    def pct(ref,ns):
        copper=union_all([pad[ref,str(j)] for j in ns])
        paste_area=union_all([a for j in ns for a in windows[ref,str(j)]])
        return round(100*paste_area.area/copper.area,2)
    qa.update(paste_overlaps=len(overlaps),paste_overlap_mm2=round(sum(x.area for x in overlaps),6),
        u1_ep_pct={n:pct('U1',[n]) for n in range(61,66)},
        u1_ep_windows={n:len(windows['U1',str(n)]) for n in range(61,66)},
        q1_drain_group_pct=pct('Q1',range(5,10)),
        q1_web_mm=minspace([a for j in range(5,10) for a in windows['Q1',str(j)]]),
        min_top_mask_different_openings_mm=mask_web)
    print(qa,flush=True)
    return dict(qa=qa,vias=vias,copper=per_net,pads=pad,windows=windows)
if __name__=='__main__':
    r=analyze(root)
    q=r['qa']
    assert q['min_via_to_J1_slot_mm']>1 and q['min_via_to_J1_NPTH_mm']>1
    assert not q['paste_overlaps'] and q['min_stencil_web_mm']>=.10
    assert all(50<=x<=70 for x in q['u1_ep_pct'].values()) and 50<=q['q1_drain_group_pct']<=70
    (root/'reports/fabrication.json').write_text(json.dumps(r['qa'],indent=2),encoding='utf8')
