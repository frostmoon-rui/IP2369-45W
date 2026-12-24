"""Draw an inspection view of top stencil from gerbers.zip. Not a production layer.
Optional argument: directory of Rev1.3 to include the comparison.
"""
from verify_fabrication import analyze,root,Path,sh,sys
import pymupdf as fitz
import itertools
current=analyze(root)
columns=[('REV 1.4',current)]
if len(sys.argv)>1:columns.insert(0,('REV 1.3',analyze(Path(sys.argv[1]))))
w=690*len(columns)+40;h=1160
s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">']
def rect(x,y,a,b,c):
    s.append(f'<rect x="{x:.3f}" y="{y:.3f}" width="{a:.3f}" height="{b:.3f}" fill="{c}"/>')
def txt(x,y,t,size=20,c='#203847',bold=False):
    weight='bold' if bold else 'normal'
    s.append(f'<text x="{x}" y="{y}" font-family="Helvetica" font-weight="{weight}" font-size="{size}" fill="{c}">{t}</text>')
rect(0,0,w,h,'#eff3f5')
rect(0,0,w,108,'#142d3e')
txt(40,44,'IP2369   /   Top stencil inspection',30,'white',True)
for j,(color,label) in enumerate([('#edbe6b','Copper land'),('#83ece1','Aperture'),('#f6544d','Overlap')]):
    rect(42+j*204,69,16,16,color);txt(68+j*204,84,label,19,'#e2eef1')
for i,(title,data) in enumerate(columns):
    x=35+690*i;q=data['qa']
    txt(x,153,title+'    /    '+str(q['stencil_windows'])+' apertures',23,'#142d3e',True)
    for ref,y,scale,comment in [('Q1',185,91,'Q1   /   DFN-8     +     drain land'),('U1',630,45,'U1   /   QFN-60     +     5 exposed lands')]:
        rect(x,y,650,360,'#133642')
        pads=[a for a in data['pads'] if a[0]==ref]
        x1,y1,x2,y2=sh.union_all([data['pads'][a] for a in pads]).bounds
        def plot(g,col):
            a,b,c,d=g.bounds
            assert abs(g.area-(c-a)*(d-b))<.0001
            rect(x+325+(a-(x1+x2)/2)*scale,y+180-(d-(y1+y2)/2)*scale,(c-a)*scale,(d-b)*scale,col)
        windows=[o for r in pads for o in data['windows'][r]]
        for r in pads:plot(data['pads'][r],'#edbe6b')
        for g in windows:plot(g,'#83ece1')
        for a,b in itertools.combinations(windows,2):
            if a.intersection(b).area>1e-6:plot(a.intersection(b),'#f6544d')
        txt(x+15,y+30,ref,20,'#ffffff',True)
        rect(x+20,y+320,scale,3,'#eef8ff');txt(x+20,y+345,'1 mm',15,'#eef8ff')
        txt(x,y+390,comment,21,'#183745',True)
        if ref=='Q1':
            txt(x,y+419,f"Drain coverage {q['q1_drain_group_pct']:.1f}%     /     web {q['q1_web_mm']:.2f} mm     /     {q['paste_overlaps']} overlaps",20)
        else:
            pct=q['u1_ep_pct']
            txt(x,y+419,'Area by land    '+'   '.join(f'{n}  {pct[n]:.1f}%' for n in pct),18)
rect(0,h-75,w,75,'#d9e5e8')
txt(35,h-44,'Top view from Gerber data   /   USB-C faces left',19,'#183745',True)
txt(35,h-17,'Inspection only. Use the .gtp artwork in gerbers.zip for the stencil.',18)
s.append('</svg>')
st='Stencil_compare' if len(columns)==2 else 'Stencil_detail'
svg=''.join(s)
(root/f'renders/{st}.svg').write_text(svg,encoding='utf8')
with fitz.open(stream=svg.encode(),filetype='svg') as doc:
    doc[0].get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False).save(root/f'renders/{st}.png')
