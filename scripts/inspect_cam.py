"""Read the ZIP back, check drill, stencil and mask, and plot CAM previews. Requires gerbonara and pymupdf."""
import csv,tempfile,os,zipfile,json,math,re,ast
from pathlib import Path
from gerbonara.utils import MM,Tag
from gerbonara import GerberFile,ExcellonFile
import pymupdf as fitz
root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=Path('renders');out.mkdir(exist_ok=True)
prod=Path('production')
with tempfile.TemporaryDirectory(dir="reports") as d:
    z=zipfile.ZipFile(prod/'gerbers.zip')
    assert z.testzip() is None and len(z.namelist())==14
    assert all(Path(n).name==n for n in z.namelist())
    z.extractall(d)
    layers={f.suffix[1:]:GerberFile.open(f) for f in Path(d).iterdir() if f.suffix!='.drl'}
    dr={k:ExcellonFile.open(next(Path(d).glob('*-'+k+'.drl'))) for k in ['PTH','NPTH']}
assert set(layers)=={'gtl','g1','g2','g3','g4','gbl','gts','gbs','gto','gbo','gtp','gm1'}
assert len(dr['PTH'].objects)==154 and len(dr['NPTH'].objects)==26
assert len(layers['gbs'].objects)==35
assert len(layers['gm1'].objects)==36
for o in [*layers.values(),*dr.values()]:o.offset(-17.6,-24.75,unit=MM)
assert ((13.275,14.025),(18.925,17.175)) in [tuple(tuple(round(x,5) for x in p) for p in o.bounding_box()) for o in layers['gbs'].objects]
assert all(sum(1 for obj in layers[k].objects if type(obj).__name__=='Region')==1 for k in ['g1','g4','gbl'])
vi=[o for o in dr['PTH'].objects if type(o).__name__=='Flash']
assert len(vi)==150 and all(abs(o.tool.diameter-.3)<1e-5 for o in vi)
assert sum(13.3<=o.x<=18.9 and 14.05<=o.y<=17.15 for o in vi)==15
paste=[tuple(tuple(round(x,5) for x in p) for p in o.bounding_box()) for o in layers['gtp'].objects]
assert sum(x>13.25 and y>13.85 and u<18.95 and v<17.35 for (x,y),(u,v) in paste)==15
assert sum(x>9.03 and y>20.77 and u<10.91 and v<23.57 for (x,y),(u,v) in paste)==4
assert len(paste)==230
pos=list(csv.DictReader((prod/'JLCPCB_CPL.csv').open()))
bom=list(csv.DictReader((prod/'JLCPCB_BOM.csv').open()))
for p in pos:
    for a,t in [('Mid X',17.6),('Mid Y',24.75)]:p[a]=f"{float(p[a][:-2])-t:.4f}mm"
refs={r['Designator'] for r in pos}
assert len(refs)==len(pos)==57 and len(bom)==27
assert sorted(refs)==sorted(j for r in bom for j in r["Designator"].split(','))
assert all(r['Layer']=='Top' and 0<float(r['Mid X'][:-2])<38.8 and 0<float(r['Mid Y'][:-2])<24.5 for r in pos)
def layer(k,fg,bg):
    if k in ('gbo','gto'): layers[k].objects=[obj for obj in layers[k].objects if obj.polarity_dark]
    return '\n'.join(str(x) for x in layers[k].svg_objects(fg=fg,bg=bg))
def holes():
    o=[]
    for key,d in dr.items():
        for j in d.objects:
            if j in vi:continue
            for p in j.to_primitives(unit=MM):o.append(str(p.to_svg('#10272d','#10272d',tag=Tag)))
    return ''.join(o)
def preview(file,body,flip=False):
    t='translate(38.8 24.5) scale(-1 -1)' if flip else 'translate(0 24.5) scale(1 -1)'
    s=f'<svg xmlns="http://www.w3.org/2000/svg" width="38.8mm" height="24.5mm" viewBox="0 0 38.8 24.5"><g transform="{t}">{body}</g></svg>'
    (out/(file+'.svg')).write_text(s,encoding='utf8')
    doc=fitz.open(stream=s.encode('utf8'),filetype='svg')
    doc[0].get_pixmap(matrix=fitz.Matrix(18,18),alpha=True).save(out/(file+'.png'))
board='<rect width="38.8" height="24.5" rx="1" fill="#093535"/>'
for side,key in [('top','t'),('bottom','b')]:
    a=board+layer('g'+key+'l','#19534b','#093535')+layer('g'+key+'s','#edbf68','#19534b')
    a+=holes()+layer('g'+key+'o','#ffffff','#19534b')
    preview('2D_'+side,a,side=='bottom')
preview('2D_In2',board+layer('g2','#e6ad64','#093535')+holes())
preview('2D_In1',board+layer('g1','#d8a567','#093535')+holes())
preview('2D_In3',board+layer('g3','#e6ad64','#093535')+holes())
preview('2D_In4',board+layer('g4','#d8a567','#093535')+holes())
def rect(x,y,w,h,ang,color):
    return f'<rect x="{x-w/2}" y="{y-h/2}" width="{w}" height="{h}" rx=".08" transform="rotate({ang} {x} {y})" stroke="{color}" fill="#16373c" stroke-width=".042"/>'
def label(x,y,txt,size,ang=0):
    return f'<text transform="translate({x} {y}) rotate({ang}) scale(1 -1)" x="0" y="{size*.34}" fill="#ffffff" font-family="Helvetica" font-weight="bold" font-size="{size}" text-anchor="middle">{txt}</text>'
a=board+layer('gts','#b38d50','#093535')+holes()
for p in pos:
    r=p['Designator'];x=float(p['Mid X'][:-2]);y=float(p['Mid Y'][:-2]);ang=int(p['Rotation'])
    w,h={'SW1':(11.74,5.4),'SW2':(4,3),'J1':(8.94,6.3),'J2':(7.5,3.56),'L1':(11,10),'U2':(1.6,2.9),'U1':(7,7),'Q1':(3.3,3.3),'D5':(4.6,3.6)}.get(r,(3.2,1.6) if r in ('R2','R4') or (r.startswith('C') and p['Designator'] in ['C4','C5','C6','C7','C8','C9','C10','C11','C14']) else (1.6,.80))
    if r=='J1':x=3.18
    if r=='J2':y-=1.0
    a+=rect(x,y,w,h,ang,"#9fdbbe")
    a+=label(x,y,r,min(h*.55,w/len(r)*1.22,1.23),90 if ang in (90,270) and w<=3.21 else 0)
for x,y in [(13.47,10.58),(7.23,23.83),(27.19,12.64),(28.06,5.02),(25.52,6.14)]:
    a+=f'<circle cx="{x}" cy="{y}" r=".18" fill="#ff6655"/>'
for x in [1.1,2.7,4.3,5.9]:
    a+=f'<path d="M {x-.37} 1.07 h .74" stroke="#ff6655" stroke-width=".135"/>'
for r,x,y in [('B+',36.94,9.28),('B-',36.94,2.79),('JP1',31.93,6.11),('T',34.33,1.54),('G',34.33,4.14),('SCL',25.67,23.46),('SDA',25.67,21.85),('INT',25.67,20.24)]:
    a+=label(x,y,r,.48 if len(r)==3 else .85)
preview('Assembly_top',a)
checks={'gerber_layers':len(layers),'PTH_slots':4,'PTH_via_diameter_mm':.30,'vias':len(vi),'NPTH':26,'frame':[74,74],'unit':[38.8,24.5],'origin_shift':[17.6,24.75],'GND_EP_vias':15,'GND_plane_regions':{'g1':1,'g4':1,'gbl':1},'B.Mask_window_mm':[5.65,3.15],'top_paste_apertures':len(paste),'U1_EP_windows':15,'Q1_EP_windows':4,'BOM_rows':len(bom),'top_placements':len(refs),'bottom_placements':0}
print(checks)
Path('reports/CAM.json').write_text(json.dumps(checks,indent=2),encoding='utf8')
