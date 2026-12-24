"""Compare native library axes transformed by CPL against actual Gerber pad centers."""
from verify_fabrication import root,readcam,get,subs,parse_sexp,name
import math,csv,json
from pathlib import Path
def readrows(p):
    with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
if __name__=='__main__':
    pcb=root/'production'
    ger,_=readcam(root)
    nets=parse_sexp((root/(name+'.net')).read_text(encoding='utf8'))
    gl={(get(p,'ref')[1],str(get(p,'pin')[1])):get(n,'name')[1] for n in subs(get(nets,'nets'),'net') for p in subs(n,'node')}
    pads={tuple(o.attrs['.P'][:2]):(o.x+17.60,o.y+24.75) for o in ger['gtl'].objects if type(o).__name__=='Flash' and '.P' in o.attrs}
    assert len(pads)==226 and pads.keys()==gl.keys()
    refs={d:(r['Footprint'],r['LCSC Part #']) for r in readrows(pcb/'JLCPCB_BOM.csv') for d in r['Designator'].split(',')}
    cpl=readrows(pcb/'JLCPCB_CPL.csv')
    assert {p['Designator'] for p in cpl}==set(refs) and len(refs)==len(cpl)==57
    rows=[];errors=[];used=set()
    for p in cpl:
        ref=p['Designator']
        pkg,lcsc=refs[ref]
        fp=parse_sexp((root/'libs/ip2369_parts.pretty'/(pkg+'.kicad_mod')).read_text(encoding='utf8'))
        x,y=(float(p['Mid '+c].removesuffix('mm')) for c in 'XY')
        assert p['Layer']=='Top'
        ang=math.radians(float(p['Rotation']))
        for pin in subs(fp,'pad'):
            if str(pin[1])=='':continue
            i=ref,str(pin[1]);used.add(i)
            u,v=get(pin,'at')[1:3]
            a=x+math.cos(ang)*u+math.sin(ang)*v
            b=y+math.sin(ang)*u-math.cos(ang)*v
            d=math.dist((a,b),pads[i])
            assert d<.0002,(i,d)
            rows.append([ref,i[1],lcsc,p['Rotation'],round(a,5),round(b,5),*(round(c,5) for c in pads[i]),round(d,7),gl[i]])
            errors.append(d)
    assert {i[0] for i in set(pads)-used}=={'JP1','TP1','TP2','TP3','TP4','TP5','P1','P2'}
    print(len(rows),len(used),round(max(errors),7))
    with (root/'reports/CPL_to_Gerber.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['Part','Pin','LCSC','CPL_deg','CPL_pad_X_mm','CPL_pad_Y_mm','Gerber_X_mm','Gerber_Y_mm','delta_mm','Net'])
        w.writerows(rows)
    with (root/'reports/pads_all.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(['Part','Pin','Gerber_X_mm','Gerber_Y_mm','Net'])
        for i,(a,b) in sorted(pads.items()):w.writerow([*i,round(a,5),round(b,5),gl[i]])
