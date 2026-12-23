"""KiCad 10.0.9. Run after gen_pcb.py. Requires kiutils. Does not upload."""
from pathlib import Path
import subprocess,tempfile,zipfile,os,sys,csv,json,math,re
from collections import defaultdict
from kiutils.utils.sexpr import parse_sexp
root=Path(__file__).resolve().parents[1]
os.chdir(root)
cli=sys.argv[1] if len(sys.argv)>1 else "kicad-cli"
name="ip2369_45w_charger"
pcb=name+"_frame.kicad_pcb"
part=name+".kicad_pcb"
sch=name+".kicad_sch"
out=Path('production')
rep=Path('reports')
out.mkdir(exist_ok=True)
rep.mkdir(exist_ok=True)
def run(*args):
    subprocess.run([cli,*args],check=True)
def children(e,k):
    return [z for z in e if isinstance(z,list) and z and z[0]==k]
def child(e,k):
    return children(e,k)[0]
def attr(e,k):return child(e,k)[1]
def nat(r):return re.match(r'[A-Z]+',r)[0],int(re.search(r'\d+',r)[0])
def write_csv(path,cols,rows):
    with path.open("w",encoding="ascii",newline="") as fh:
        w=csv.writer(fh);w.writerow(cols);w.writerows(rows)
def check(x,msg):
    if not x:raise ValueError(msg)
run('pcb','drc','--refill-zones','--save-board','--schematic-parity','--all-track-errors','--format','json','--severity-all','--exit-code-violations','-o','drc_report.json',part)
run('pcb','drc','--refill-zones','--save-board','--schematic-parity','--all-track-errors','--format','json','--severity-all','--exit-code-violations','-o','reports/drc_frame.json',pcb)
run('sch','erc','--format','json','--severity-all','-o','erc_report.json',sch)
erc=json.loads(Path("erc_report.json").read_text(encoding="utf8"))
check(not any(v['severity']=='error' for p in erc['sheets'] for v in p['violations']),"ERC errors")
run("pcb","export","pos","--use-drill-file-origin","--format","csv","--units","mm","--side","both","-o",rep/"kicad_positions.csv",pcb)
board=parse_sexp(Path(pcb).read_text(encoding='utf8'))
net=parse_sexp(Path(name+'.net').read_text(encoding='utf8'))
netparts={attr(c,'ref'):c for c in children(child(net,'components'),'comp')}
nomount={'JP1','P1','P2',*(f'TP{i}' for i in range(1,6))}
pos=list(csv.DictReader((rep/"kicad_positions.csv").open(encoding='utf-8-sig')))
pr={row['Ref']:row for row in pos}
check(len(pos)==len(pr)==57 and set(pr)==set(netparts)-nomount,"CPL refs")
groups=defaultdict(list);placements=[];pads={};mounted={}
# The local footprints use the native LCSC / EasyEDA land-pattern axes.
# No stock KiCad package rotation rule applied. Verify equipment zero in factory DFM.
axes={"U2":(270,0),"U1":(90,0),"Q1":(270,0),"J1":(270,0),"J2":(0,0),"SW1":(0,0),"SW2":(0,0),
      **{f'D{n}':(90,0) for n in range(1,5)}}
for fp in children(board,'footprint'):
    prop={x[1]:x[2] for x in children(fp,'property')}
    r=prop['Reference']
    if r=='MH1':continue
    cn=prop['LCSC Part']
    check(attr(fp,'layer')=='F.Cu',r+" side")
    comp=netparts[r]
    fields={attr(t,'name'):t[2] for t in children(child(comp,'fields'),'field') if len(t)>2}
    check(cn==fields.get('LCSC Part',''),r+' netlist LCSC')
    check(fp[1]==attr(comp,"footprint") and prop['Value']==attr(comp,"value"),r+" schematic")
    if r in nomount:
        check(not cn and not children(fp,'model'),r);continue
    check(re.fullmatch(r'C\d+',cn) and len(children(fp,'model'))==1,r+" assembly fields")
    row=pr[r];x,y=float(row["PosX"]),float(row["PosY"])
    at=child(fp,'at');rot=int(float(row["Rot"]))%360
    check(row['Side']=='top' and abs(at[1]+17.6-x)<1e-5 and abs(at[2]+y-49.25)<1e-5 and rot==(at[3] if len(at)>3 else 0)%360,r+" origin or angle")
    if r in axes:check(rot==axes[r][0],r+' expected angle')
    angle=(rot+axes.get(r,(rot,0))[1])%360
    placements.append([r,f'{x:.3f}mm',f'{y:.3f}mm','Top',angle])
    groups[cn].append(r);mounted[r]=(prop['Value'],row['Package'],prop['MPN'])
    a=math.radians(rot)
    for pad in children(fp,'pad'):
        if not pad[1]:continue
        u,v=child(pad,'at')[1:3]
        pads[r+'.'+str(pad[1])]=(round(x+math.cos(a)*u+math.sin(a)*v,4),round(y+math.sin(a)*u-math.cos(a)*v,4),attr(pad,'net'))
# absolute landmarks in file coordinates, with USB to the left
for key,point in {
 "U2.1":(24.81,5.86,"/BAT"),"U2.5":(24.81,3.66,"/KEY_3V3"),"U1.1":(13.3,11.14,"/VIO_P"),"U1.65":(16.1,15.6,"GND"),"Q1.1":(8.1,23.14,"/VBUS"),
 "Q1.4":(8.1,21.2,"/VBUSG"),"J1.A5":(6.47,14.95,"/CC1"),"J1.B5":(6.47,11.95,"/CC2"),
 "J2.1":(28.75,4.75,"/NTC"),"J2.2":(29.99,4.75,"GND"),"SW1.1":(27.98,12.85,"/BAT_NUM"),
 "SW1.8":(36.87,12.85,"/VSET"),"SW2.1":(1.22,6.33,"/KEY_3V3"),
}.items():check(pads[key]==(round(point[0]+17.6,4),round(point[1]+24.75,4),point[2]),(key,pads[key]))
for i in range(1,5):
    check((pads[f'D{i}.1'][1],pads[f'D{i}.2'][1])==(28.01,26.41),"LED polarity")
bom=[]
for code,rs in groups.items():
    rs.sort(key=nat)
    v,p,m=mounted[rs[0]]
    check(all(mounted[r][1:]==(p,m) for r in rs),code)
    comment={"C25804":"10k 1%","C49234124":"HX 3x4x2-2P-1.6N","C2290":"KT-0603W White","C3029359":"WAFER-MX1.25-2PWB","C2847561":"MDA1050-4R7M 4.7uH","C316225":"RLM12FTCMR005 5mR 1%"}.get(code,v)
    bom.append([comment,','.join(rs),p,code])
check(len(bom)==27 and len(mounted)==57,'BOM count')
write_csv(out/'JLCPCB_BOM.csv',['Comment','Designator','Footprint','LCSC Part #'],sorted(bom,key=lambda r:nat(r[1].split(',')[0])))
write_csv(out/'JLCPCB_CPL.csv',['Designator','Mid X','Mid Y','Layer','Rotation'],sorted(placements,key=lambda r:nat(r[0])))
write_csv(rep/'landmarks.csv',['Pad','X_mm','Y_mm','Net'],[[k,*v] for k,v in sorted(pads.items())])
for layer in ('In1.Cu','In4.Cu','B.Cu'):
    zones=[z for z in children(board,'zone') if attr(z,'layer')==layer]
    check(len(zones)==1 and attr(zones[0],'net')=='GND' and len(children(zones[0],'filled_polygon'))==1,layer)
    check(not any(attr(s,'layer')==layer for s in children(board,'segment')),layer)
vias=children(board,'via')
check(len(vias)==150 and all(attr(v,'capping')=='yes' and attr(v,'filling')=='yes' and attr(v,'drill')==.3 for v in vias),'VIP')
with tempfile.TemporaryDirectory(dir=rep) as folder:
    ger=Path(folder)
    run('pcb','export','gerbers','--check-zones','--use-drill-file-origin','--subtract-soldermask','--layers','F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu,F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts','-o',str(ger)+os.sep,pcb)
    run('pcb','export','drill','--format','excellon','--drill-origin','plot','--excellon-units','mm','--excellon-zeros-format','decimal','--excellon-oval-format','route','--excellon-separate-th','-o',str(ger)+os.sep,pcb)
    paths=sorted(f for f in ger.iterdir() if f.suffix!='.gbrjob')
    check(len(paths)==14 and len(list(ger.glob('*.drl')))==2,[p.name for p in paths])
    with zipfile.ZipFile(out/'gerbers.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in paths:z.write(f,f.name)
if '--skip-step' not in sys.argv:
    run('pcb','export','step','--force','--include-pads','--include-tracks','--include-zones','--include-soldermask','--fill-all-vias','--drill-origin','-o',out/(name+'.step'),part)
print("Checked 57 top placements, 27 MPNs, 150 capped vias and three connected GND planes.")
