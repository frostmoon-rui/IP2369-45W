import os, math, uuid, copy, time, json

from kiutils.footprint import Footprint
from kiutils.items.common import Position, Net
from kiutils.utils import sexpr

t0 = time.time()
proj = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pretty = os.path.join(proj, "libs", "ip2369_parts.pretty")
net_path = os.path.join(proj, "ip2369_45w_charger.net")
pcb_path = os.path.join(proj, "ip2369_45w_charger.kicad_pcb")
pro_path = os.path.join(proj, "ip2369_45w_charger.kicad_pro")

with open(pro_path, "r", encoding="utf-8") as f:
    pro_data = json.load(f)
pro_data["board"]["design_settings"]["rules"]["min_clearance"] = 0.127
pro_data["board"]["design_settings"]["rules"]["min_track_width"] = 0.127
pro_data["board"]["design_settings"]["rules"]["min_hole_clearance"] = 0.25
pro_data["board"]["design_settings"]["rules"]["min_hole_to_hole"] = 0.25
pro_data["board"]["design_settings"]["rules"]["solder_mask_min_width"] = 0.05
pro_data["board"]["design_settings"]["rules"]["min_text_height"] = 0.55
pro_data["board"]["design_settings"]["rules"]["min_text_thickness"] = 0.11
pro_data["board"]["design_settings"]["rule_severities"]["lib_footprint_issues"] = "warning"
pro_data["board"]["design_settings"]["rule_severities"]["lib_footprint_mismatch"] = "warning"
pro_data["board"]["design_settings"]["rule_severities"]["silk_over_copper"] = "warning"
pro_data["board"]["design_settings"]["rule_severities"]["silk_overlap"] = "warning"
for nc_cls in pro_data["net_settings"]["classes"]:
    if nc_cls["name"] == "Default":
        nc_cls["clearance"] = 0.13
        nc_cls["track_width"] = 0.18
    elif nc_cls["name"] == "Power":
        nc_cls["clearance"] = 0.15
        nc_cls["track_width"] = 0.60
with open(pro_path, "w", encoding="utf-8") as f:
    json.dump(pro_data, f, indent=2)

# Ultra-clean 38.8 x 24.5 mm 6-layer single-sided flat-bottom board
# Layout uses the same electrical netlist for the product and SMT frame.
W, H, CR = 38.8, 24.5, 1.0

from itertools import count
_seq = count()
def uid():
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "ip2369-v1.1/"+str(next(_seq))))

def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'

def fmt(v):
    return f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) > 1e-6 else "0"

def rot_pt(x, y, rot):
    rad = math.radians(rot)
    c, s = round(math.cos(rad)), round(math.sin(rad))
    return (x * c + y * s, -x * s + y * c)

# ==============================================================================
# 1. PARSE NETLIST (100% SCHEMATIC PARITY)
# ==============================================================================
with open(net_path, "r", encoding="utf-8") as f:
    tree = sexpr.parse_sexp(f.read())

def find_child(node, tag):
    for ch in node:
        if isinstance(ch, list) and ch and ch[0] == tag:
            return ch
    return None

def find_all(node, tag):
    return [ch for ch in node if isinstance(ch, list) and ch and ch[0] == tag]

comps = {}
for c in find_all(find_child(tree, "components"), "comp"):
    ref = find_child(c, "ref")[1]
    val = find_child(c, "value")[1]
    fp_full = find_child(c, "footprint")[1]
    fp_lib, fp_name = fp_full.split(":")
    ds = find_child(c, "datasheet")[1] if find_child(c, "datasheet") else ""
    sp = find_child(c, "sheetpath")
    tst = find_child(sp, "tstamps")[1] if sp and find_child(sp, "tstamps") else ""
    fields = {}
    fl = find_child(c, "fields")
    if fl:
        for fd in find_all(fl, "field"):
            fields[find_child(fd, "name")[1]] = fd[2] if len(fd) > 2 else ""
    comps[ref] = {
        "ref": ref, "val": val, "fp_full": fp_full, "fp_lib": fp_lib,
        "fp_name": fp_name, "ds": ds, "fields": fields, "tstamp": tst
    }

nets = {0: ""}
net_code_by_name = {"": 0}
pad_to_net = {}
net_pins = {}

for n in find_all(find_child(tree, "nets"), "net"):
    code = int(find_child(n, "code")[1])
    name = find_child(n, "name")[1]
    nets[code] = name
    net_code_by_name[name] = code
    net_pins[code] = []
    for nd in find_all(n, "node"):
        r = find_child(nd, "ref")[1]
        p = str(find_child(nd, "pin")[1])
        pad_to_net[(r, p)] = (code, name)
        net_pins[code].append((r, p))

GND_CODE = net_code_by_name["GND"]
BAT_CODE = net_code_by_name["/BAT"]
VIO_CODE = net_code_by_name["/VIO"]
VIOP_CODE = net_code_by_name["/VIO_P"]
BATP_CODE = net_code_by_name["/BAT_P"]
VBUS_CODE = net_code_by_name["/VBUS"]
LX1_CODE = net_code_by_name["/LX1"]
LX2_CODE = net_code_by_name["/LX2"]

# ==============================================================================
# 2. Top-only placement, mm, positive rotation counterclockwise.
PLACE = {
 "J1":(4,10.8,270), "D5":(3.94,2.2,0),"R10":(1.95,4.95,0),"C3":(5.3,4.95,0),
 "Q1":(9.53,2.33,270),"C12":(10.1,5,0),"C1":(8.45,6.85,270),"R1":(10.1,12.27,0),
 "R2":(10.07,9.55,270), "C16":(11.13,13.41,180),
 "SW2":(3.38,18.17,0),"R34":(8.10,16.15,0),"R35":(8.10,17.47,0),
 "D1":(1.10,22.04,90),"D2":(2.70,22.04,90),"D3":(4.3,22.04,90),"D4":(5.9,22.04,90),
 "R11":(8.2,19.38,0),"R12":(8.2,20.72,0),"R13":(8.2,22.06,0),
 **{'C'+str(i+4):(12.69+2.1*i,2.74,270) for i in range(4)},
 "U1":(16.1,9.95,90),"L1":(15.94,19.06,180),
 "C17":(21.18,13.41,180),"C25":(21.96,10.83,90),"C26":(21.96,8.25,270),
 "R4":(23.52,9.55,90),"C13":(23.3,6.46,0),
 "R3":(25.12,10.84,270),"C2":(25.12,8.27,90),
 "C22":(20.53,4.28,270),"R24":(20.92,1.66,90),
 "TP3":(25.67,1.04,0),"TP4":(25.67,2.65,0),"TP5":(25.67,4.26,0),
 "R32":(22.97,1.1,0),"R33":(22.97,2.42,0),"R6":(22.97,4.32,0),
 "SW1":(32.42,7.84,0),
 **{'R'+str(i+16):(round(27.975+i*1.27,3),1.63,90) for i in range(8)},
 **{k:(25.32+2.11*i,15.22,90) for i,k in enumerate(['C8','C9','C10','C11','C14'])},
 "P1":(36.94,15.22,0),"P2":(36.94,21.71,0),
 "J2":(29.37,21.0,0),"JP1":(31.93,18.38,0),"R25":(28.03,18.23,0),
 "TP1":(34.33,22.96,0),"TP2":(34.33,20.36,0),
 "U2":(23.86,19.74,270),"C27":(23.19,16.48,0),"C28":(23.54,22.17,0),
}
# 3. LOAD FOOTPRINTS & WORLD PADS
# ==============================================================================
fp_templates = {}
for fn in os.listdir(pretty):
    if fn.endswith(".kicad_mod"):
        fp_templates[fn[:-10]] = Footprint.from_file(os.path.join(pretty, fn))

world_pads = []
pad_lookup = {}
for ref, (cx, cy, rot) in PLACE.items():
    fp = fp_templates[comps[ref]["fp_name"]]
    for p in fp.pads:
        pnum = str(p.number)
        rx, ry = rot_pt(p.position.X, p.position.Y, rot)
        wx, wy = round(cx + rx, 4), round(cy + ry, 4)
        lsx, lsy = p.size.X, p.size.Y
        tot_a = math.radians((p.position.angle or 0) + rot)
        sx = abs(lsx * math.cos(tot_a)) + abs(lsy * math.sin(tot_a))
        sy = abs(lsx * math.sin(tot_a)) + abs(lsy * math.cos(tot_a))
        nc, nn = pad_to_net.get((ref, pnum), (0, ""))
        d = {
            "ref": ref, "pin": pnum, "net_code": nc, "net_name": nn,
            "wx": wx, "wy": wy, "sx": sx, "sy": sy, "ptype": p.type, "layers": list(p.layers)
        }
        world_pads.append(d)
        pad_lookup.setdefault((ref, pnum), []).append(d)

def pad_xy(ref, pin):
    p = pad_lookup[(ref, str(pin))][0]
    return (p["wx"], p["wy"])

# ==============================================================================
# 4. THERMAL & POWER VIAS + EXPLICIT HIGH-CURRENT POWER BUSES
# ==============================================================================
tracks = []
vias = []
zones = []

def add_seg(p1, p2, w, layer, net_code):
    if math.hypot(p1[0]-p2[0], p1[1]-p2[1]) < 1e-4:
        return
    tracks.append((round(p1[0], 4), round(p1[1], 4), round(p2[0], 4), round(p2[1], 4), w, layer, net_code))

def add_via(p, net_code, size=0.46, drill=0.30):
    px, py = round(p[0], 4), round(p[1], 4)
    for vx, vy, _, dr, _ in vias:
        if math.hypot(px - vx, py - vy) < (drill + dr) / 2.0 + 0.255:
            return False
    vias.append((px, py, size, drill, net_code))
    return True

def add_zone(net_code, layer, pts, priority=0, clearance=0.18, min_thickness=0.18, solid=False):
    zones.append({
        "net_code": net_code, "net_name": nets[net_code], "layer": layer,
        "pts": pts, "priority": priority, "clearance": clearance,
        "min_thickness": min_thickness, "solid": solid
    })

# Power conductors and EP vias.
def trace(n,w,*pts,layer="F.Cu"):
    for a,b in zip(pts,pts[1:]):add_seg(a,b,w,layer,n)
def via(n,pt,size=.50):
    if not add_via(pt,n,size,.30):raise ValueError((nets[n],pt,[q for q in vias if math.dist(q[:2],pt)<.56]))
def P(r,i):return pad_xy(r,str(i))
def patch(net,layer,poly):
    add_zone(net,layer,poly,priority=2,clearance=.18,min_thickness=.2,solid=True)
def bus(net,layer,x1,y1,x2,y2):patch(net,layer,[(x1,y1),(x2,y1),(x2,y2),(x1,y2)])
def U(x,y):return round(x-2.1,4),round(y-1.65,4)
for vx in (16.0,17.1,18.2,19.3,20.4):
    for vy in (9.55,10.55,11.55):via(GND_CODE,U(vx,vy))
for r,n in [('P1',BAT_CODE),('P2',GND_CODE)]:
    x,y=P(r,1)
    for dx in (-.8,.8):
        for dy in (-1.32,0,1.32):via(n,(x+dx,y+dy),.55)
for ref in ('C4','C5','C6','C7','C8','C9','C10','C11','C14'):
    for pin in ('1','2'):
        n=pad_to_net[ref,pin][0];via(n,P(ref,pin))
for r,pins,n in [('R4',[1,2],0),('R2',[1,2],0),('U1',[61,64],0)]:
    for pin in pins:
        x,y=P(r,pin);n=pad_to_net[r,str(pin)][0]
        for dy in [-.32,.32]:via(n,(x,y+dy),.48)
        if r!='U1':via(n,(x+(.56 if r=='R4' else -.56),y),.48)
# VBUS: high-current paths on top and In3.
for pin in ('A4B9','B4A9'):
    x,y=P("J1",pin);trace(VBUS_CODE,.42,(x,y),(7.62,y))
    for vx in [6.69,7.52]:via(VBUS_CODE,(vx,y),.48)
trace(VBUS_CODE,.35,P("Q1",1),P("Q1",3))
trace(VBUS_CODE,.77,P("D5",2),(7.37,2.2),(7.72,2.2))
trace(VBUS_CODE,.4,(7.72,2.2),P("Q1",2))
for pt in [(6.15,2.2),(6.87,2.2)]:via(VBUS_CODE,pt)
trace(VBUS_CODE,.62,P("D5",2),(6.33,4.95),P("C3",2))
trace(VBUS_CODE,.45,(6.33,4.95),(7.52,6.14),(7.52,8.4))
bus(VBUS_CODE,'In3.Cu',5.45,1.1,8.56,13.94)
bus(VBUS_CODE,'F.Cu',5.72,1.32,8.34,3.03)
# VIO
for pt in [(9.73,1.69),(9.73,2.93),(10.44,2.32)]:via(VIO_CODE,pt)
trace(VIO_CODE,.52,P('Q1',5),P('Q1',8))
trace(VIO_CODE,.80,(10.75,3.24),(11.84,4.33),P("C7",2))
trace(VIO_CODE,.55,P("C12",2),(10.8,4.48),(11.42,3.86))
trace(VIO_CODE,.2,P("C12",2),(10.8,5.82),(11.07,6.09),(11.07,7.32),(10.32,8.07),P("R2",1))
trace(VIO_CODE,.2,P('U1',50),P('U1',51))
bus(VIO_CODE,"In3.Cu",9.04,.87,19.6,8.9)
bus(VIO_CODE,"F.Cu",11.72,3.65,19.78,5.08)
# In2/In3 parallel current paths on both sides of the shunts
for r,ep,n in [('R2',61,VIOP_CODE),('R4',64,BATP_CODE)]:
    a=P(r,2 if r=='R2' else 1);b=P('U1',ep)
    x1=min(a[0],b[0]);x2=max(a[0],b[0])
    bus(n,'In3.Cu',x1-.86,10.16,x2+.86,12.99)
    bus(n,'In2.Cu',x1-.70,10.42,x2+.70,12.87)
r2_2=P("R2",2)
add_seg(pad_xy("U1", "1"), U(15.40,13.77), 0.20, "F.Cu", VIOP_CODE)
add_seg(pad_xy("U1", "2"), U(15.80,13.77), 0.20, "F.Cu", VIOP_CODE)
add_seg(pad_xy("U1", "57"), (round(15.85-2.1,3), pad_xy("U1", "57")[1]), 0.20, "F.Cu", VIOP_CODE)
trace(VIOP_CODE,.16,P("U1",55),(11.8,10.75),(11.51,11.04),r2_2)
# LX1
u1_62 = pad_xy("U1", "62")
l1_2 = pad_xy("L1", "2")
add_seg(pad_xy("U1", "6"), U(17.40,16.80), 0.20, "F.Cu", LX1_CODE)
add_seg(pad_xy("U1", "7"), U(17.80,16.80), 0.20, "F.Cu", LX1_CODE)
add_seg(U(17.60,13.60), U(17.60,17.60), 0.60, "F.Cu", LX1_CODE)
add_seg(U(17.60,17.60), U(13.725,17.60), 1.40, "F.Cu", LX1_CODE)
add_seg(U(13.725,17.60), l1_2, 2.20, "F.Cu", LX1_CODE)
add_seg(pad_xy("U1", "56"), (round(17.38-2.1,3), pad_xy("U1", "56")[1]), 0.16, "F.Cu", LX1_CODE)
add_seg((round(17.38-2.1,3), pad_xy("U1", "56")[1]), u1_62, 0.25, "F.Cu", LX1_CODE)

# LX2
u1_63 = pad_xy("U1", "63")
l1_1 = pad_xy("L1", "1")
add_seg(pad_xy("U1", "10"), U(19.00,16.80), 0.20, "F.Cu", LX2_CODE)
add_seg(pad_xy("U1", "11"), U(19.40,16.80), 0.20, "F.Cu", LX2_CODE)
add_seg(U(19.20,13.60), U(19.20,17.60), 0.60, "F.Cu", LX2_CODE)
add_seg(U(19.20,17.60), U(22.675,17.60), 1.40, "F.Cu", LX2_CODE)
add_seg(U(22.675,17.60), l1_1, 2.20, "F.Cu", LX2_CODE)
add_seg(pad_xy("U1", "20"), (round(19.02-2.1,3), pad_xy("U1", "20")[1]), 0.16, "F.Cu", LX2_CODE)
add_seg((round(19.02-2.1,3), pad_xy("U1", "20")[1]), u1_63, 0.25, "F.Cu", LX2_CODE)

u1_64=P("U1",64)
add_seg(pad_xy("U1", "13"), U(20.20,13.77), 0.20, "F.Cu", BATP_CODE)
add_seg(pad_xy("U1", "14"), U(20.60,13.77), 0.20, "F.Cu", BATP_CODE)
add_seg(pad_xy("U1", "15"), U(21.00,13.77), 0.20, "F.Cu", BATP_CODE)
add_seg(pad_xy("U1", "16"), (round(20.55-2.1,3), pad_xy("U1", "16")[1]), 0.18, "F.Cu", BATP_CODE)
add_seg((round(20.55-2.1,3), pad_xy("U1", "16")[1]), u1_64, 0.25, "F.Cu", BATP_CODE)
add_seg(pad_xy("U1", "19"), (round(20.55-2.1,3), pad_xy("U1", "19")[1]), 0.18, "F.Cu", BATP_CODE)
add_seg((round(20.55-2.1,3), pad_xy("U1", "19")[1]), u1_64, 0.25, "F.Cu", BATP_CODE)

# U1 GND perimeter pins (3,4,5, 8,9, 22, 54)
add_seg(pad_xy("U1", "3"), U(16.20,15.60), 0.16, "F.Cu", GND_CODE)
add_seg(pad_xy("U1", "4"), U(16.60,15.60), 0.16, "F.Cu", GND_CODE)
add_seg(pad_xy("U1", "5"), U(17.00,15.60), 0.16, "F.Cu", GND_CODE)
add_seg(U(16.20,15.60), U(17.00,15.60), 0.18, "F.Cu", GND_CODE)
add_seg(U(16.40,15.60), U(16.40,16.10), 0.22, "F.Cu", GND_CODE)
add_via(U(16.40,16.10), GND_CODE, 0.46, 0.30)
add_seg(pad_xy("U1", "8"), U(18.20,15.60), 0.16, "F.Cu", GND_CODE)
add_seg(pad_xy("U1", "9"), U(18.60,15.60), 0.16, "F.Cu", GND_CODE)
add_seg(U(18.20,15.60), U(18.60,15.60), 0.18, "F.Cu", GND_CODE)
add_seg(U(18.40,15.60), U(18.40,16.10), 0.22, "F.Cu", GND_CODE)
add_via(U(18.40,16.10), GND_CODE, 0.46, 0.30)
add_seg(pad_xy("U1", "22"), (round(20.40-2.1,3), pad_xy("U1", "22")[1]), 0.18, "F.Cu", GND_CODE)
add_seg(pad_xy("U1", "54"), (round(16.00-2.1,3), pad_xy("U1", "54")[1]), 0.18, "F.Cu", GND_CODE)

patch(LX1_CODE,"F.Cu",[(10.21,14.98),(15.87,14.98),(15.87,16.97),(13.13,16.97),(13.13,20.58),(10.21,20.58)])
patch(LX2_CODE,"F.Cu",[(16.75,14.98),(22,14.98),(22,20.58),(19,20.58),(19,16.97),(16.75,16.97)])
trace(BAT_CODE,1.1,P("C8",2),P("C14",2),(36.94,13.63),P("P1",1))
bus(BAT_CODE,"F.Cu",24.48,12.9,38.27,14.34)
for layer in ("In2.Cu","In3.Cu"):
    patch(BAT_CODE,layer,[(22.31,7.21),(26.2,7.21),(26.2,12.82),(38.4,12.82),(38.4,17.34),(35.33,17.34),(35.33,14.92),(24.37,14.92),(24.37,9.44),(22.31,9.44)])
trace(BAT_CODE,.28,P('C27',2),(23.88,17.45),(24.81,18.38),P("U2",1))
via(BAT_CODE,P("C27",2))
trace(BAT_CODE,.36,P('C27',2),(25.32,14.65),P("C8",2),layer="In3.Cu")
key=net_code_by_name["/KEY_3V3"]
trace(key,.26,P("U2",5),(24.81,21.6),(24.24,22.17))
via(key,P("C28",2));via(key,P("SW2",1))
trace(key,.23,P("C28",2),(22.97,23.44),(11.35,23.44),(6.08,18.17),P("SW2",1),layer="In3.Cu")
for pin,shell in [('A1B12',4),('B1A12',1)]:
    trace(GND_CODE,.36,P("J1",pin),(6.47,P("J1",shell)[1]),P("J1",shell))
# Direct SW1 bus bridges
add_seg(pad_xy("SW1", "1"), pad_xy("SW1", "5"), 0.40, "F.Cu", net_code_by_name["/BAT_NUM"])
add_seg(pad_xy("SW1", "6"), pad_xy("SW1", "8"), 0.40, "F.Cu", net_code_by_name["/VSET"])


for i in range(8):trace(net_code_by_name[f'Net-(SW1-B{i+1})'],.18,P('SW1',16-i),P(f'R{i+16}',1))
# Direct USB-C DP/DN bridges (J1 centered at Y=10.8)
a6, b6 = pad_xy("J1", "A6"), pad_xy("J1", "B6")
a7, b7 = pad_xy("J1", "A7"), pad_xy("J1", "B7")
add_seg(a6, (7.70, a6[1]), 0.14, "F.Cu", net_code_by_name["/DPC"])
add_seg(b6, (7.25, b6[1]), 0.14, "F.Cu", net_code_by_name["/DPC"])
add_seg((7.25, b6[1]), (7.50, b6[1] + 0.25), 0.14, "F.Cu", net_code_by_name["/DPC"])
add_seg((7.50, b6[1] + 0.25), (7.70, b6[1] + 0.25), 0.14, "F.Cu", net_code_by_name["/DPC"])
add_via((7.70, a6[1]), net_code_by_name["/DPC"], 0.46, 0.30)
add_via((7.70, b6[1] + 0.25), net_code_by_name["/DPC"], 0.46, 0.30)
add_seg((7.70, a6[1]), (7.70, b6[1] + 0.25), 0.16, "In2.Cu", net_code_by_name["/DPC"])

add_seg(b7, (7.15, b7[1]), 0.14, "F.Cu", net_code_by_name["/DMC"])
add_seg((7.15, b7[1]), (7.30, b7[1] - 0.15), 0.14, "F.Cu", net_code_by_name["/DMC"])
add_seg((7.30, b7[1] - 0.15), (8.35, b7[1] - 0.15), 0.14, "F.Cu", net_code_by_name["/DMC"])
add_seg(a7, (7.15, a7[1]), 0.14, "F.Cu", net_code_by_name["/DMC"])
add_seg((7.15, a7[1]), (7.30, a7[1] + 0.15), 0.14, "F.Cu", net_code_by_name["/DMC"])
add_seg((7.30, a7[1] + 0.15), (8.35, a7[1] + 0.15), 0.14, "F.Cu", net_code_by_name["/DMC"])
add_seg((8.35, b7[1] - 0.15), (8.35, a7[1] + 0.15), 0.15, "F.Cu", net_code_by_name["/DMC"])

for jp in ("A5", "B5"):
    pp = pad_xy("J1", jp)
    ep = (pp[0] + 0.85, pp[1])
    add_seg(pp, ep, 0.14, "F.Cu", pad_to_net[("J1", jp)][0])

# ==============================================================================


# ==============================================================================
U1_FANOUT = {}  # pin_str -> (escape_xy, start_layer)

def fan_pin(pstr, pts, drop_via=False):
    nc = pad_to_net[("U1", pstr)][0]
    prev = pad_xy("U1", pstr)
    for local_pt in pts:
        pt=U(*local_pt)
        add_seg(prev, pt, 0.14, "F.Cu", nc)
        prev = pt
    if drop_via:
        ok = add_via(prev, nc, 0.46, 0.30)
        assert ok, f"Fanout via collision on U1.{pstr} at {prev}"
        U1_FANOUT[pstr] = (prev, 1)
    else:
        U1_FANOUT[pstr] = (prev, 0)

# Escape signals around 0.4 mm QFN, layer changes through capped vias.
def fan(i,pts,v=False):
    fan_pin(str(i),[(x+2.1,y+1.65) for x,y in pts],v)
fan(17,[(20.3,12.35)])
fan(18,[(20.3,11.95)])
fan(21,[(20.3,10.75)])
fan(30,[(20,7.15),(20.75,6.4)],True)
fan(29,[(20.12,7.55),(20.65,7.02)])
fan(28,[(20.28,7.95),(20.68,7.55),(21,7.55)],True)
fan(27,[(20.44,8.35),(20.69,8.10),(21.0,8.1)])
fan(26,[(20.69,8.75)],True)
fan(25,[(20.25,9.15),(20.64,9.54)],True)
fan(24,[(19.95,9.55),(20.47,10.07),(21,10.07)])
fan(23,[(19.95,9.95),(20.30,10.4)])
fan(31,[(18.9,6.37),(19.75,5.52)])
fan(32,[(18.5,6.17),(19.03,5.64),(19.03,5.51)],True)
fan(33,[(18.1,6.10),(18.38,5.82),(18.38,5.51)],True)
fan(34,[(17.7,5.51)],True)
fan(35,[(17.3,6.10),(17.02,5.82),(17.02,5.51)],True)
fan(36,[(16.9,6.17),(16.37,5.64),(16.37,5.49)],True)
fan(37,[(16.5,6.17),(16.2,5.96),(15.65,5.96),(15.4,5.71)])
fan(43,[(14.1,5.95),(14.45,5.6)])
fan(44,[(13.7,5.95),(13.40,5.65),(13.4,5.5)],True)
# Legacy QFN local coordinates converted by U().
fan_pin("48", [(14.10,  9.60), (13.80,  9.30)])
fan_pin("49", [(14.10, 10.00), (13.55, 10.00)], drop_via=True)
fan_pin("51", [(14.15, 10.80)])
fan_pin("52", [(14.10, 11.20)])
fan_pin("53", [(14.10, 11.60), (13.55, 11.60)], drop_via=True)
fan_pin("60", [(14.10, 14.40)])

# BOTTOM BST2 pin 12
fan_pin("12", [(19.80, 15.55)])

trace(BAT_CODE,.17,(20.30,10.75),(20.65,11.10),(20.65,11.60),(20.30,11.95))
via(BAT_CODE,(20.65,11.34))
trace(BAT_CODE,.25,(20.65,11.34),(21.42,10.57),(21.42,9.46),(22.81,8.07),(23.52,8.07),layer="In3.Cu")
board_inset=[(.35,.62),(W-.35,.62),(W-.35,H-.62),(.35,H-.62)]
add_zone(GND_CODE, "In1.Cu", board_inset, priority=0, clearance=0.18, min_thickness=0.18)
add_zone(GND_CODE, "In4.Cu", board_inset, priority=0, clearance=0.18, min_thickness=0.18)
add_zone(GND_CODE, "B.Cu", board_inset, priority=0, clearance=0.18, min_thickness=0.18)

# ==============================================================================
# 5. Signals
LAYERS=["F.Cu","In2.Cu"]

def pin_endpoint(ref, pin):
    if ref == "U1" and pin in U1_FANOUT:
        return U1_FANOUT[pin]
    if ref == "J1" and pin in ("A5", "B5", "A6", "B6", "A7", "B7"):
        if pin in ("A6", "B6"):
            return ((7.70, pad_xy("J1", "A6")[1]), 1)
        if pin in ("A7", "B7"):
            return ((8.35, pad_xy("J1", "B7")[1] - 0.15), 0)
        ep = (pad_xy("J1", pin)[0] + 0.85, pad_xy("J1", pin)[1])
        return (ep, 0)
    return (pad_xy(ref, pin), 0)

ROUTE_LIST = [
    # Critical Bootstrap & Kelvin first
    (net_code_by_name["Net-(U1-BST1)"], ("U1", "60"), ("C16", "1"), 0.15),
    (LX1_CODE, ("C16", "2"), ("L1", "2"), 0.25),
    (net_code_by_name["Net-(U1-BST2)"], ("U1", "12"), ("C17", "2"), 0.15),
    (LX2_CODE, ("C17", "1"), ("L1", "1"), 0.25),

    (VIO_CODE, ("R2", "1"), ("C1", "1"), 0.18),
    (VIO_CODE, ("R2", "1"), ("U1", "52"), 0.14),
    (VIO_CODE, ("C12", "2"), ("U1", "51"), 0.15),
    (VIOP_CODE, ("R2", "2"), ("R1", "2"), 0.18),
    (net_code_by_name["/CSN1"], ("R1", "1"), ("C1", "2"), 0.18),
    (net_code_by_name["/CSN1"], ("R1", "1"), ("U1", "53"), 0.14),

    (BATP_CODE, ("R4", "1"), ("R3", "2"), 0.18),
    (net_code_by_name["/CSN2"], ("R3", "1"), ("C2", "1"), 0.18),
    (net_code_by_name["/CSN2"], ("R3", "1"), ("U1", "17"), 0.14),
    (BAT_CODE, ("R4", "2"), ("C2", "2"), 0.18),
    (BAT_CODE, ("R4", "2"), ("C13", "2"), 0.20),
    (VBUS_CODE, ("D5", "2"), ("R10", "2"), 0.20),
    (VBUS_CODE, ("Q1", "3"), ("U1", "48"), 0.15),
    (net_code_by_name["/VBUSG"], ("Q1", "4"), ("U1", "49"), 0.15),


    (net_code_by_name["Net-(U1-VCC5V)"], ("U1", "23"), ("C25", "2"), 0.14),
    (net_code_by_name["/VCCIO"],   ("U1", "24"), ("C26", "2"), 0.14),
    (net_code_by_name["/VCCIO"],   ("C26", "2"), ("R32", "2"), 0.18),
    (net_code_by_name["/VCCIO"],   ("R32", "2"), ("R33", "2"), 0.18),
    (net_code_by_name["/I2C_SCL"], ("U1", "27"), ("R32", "1"), 0.14),
    (net_code_by_name["/I2C_SCL"], ("R32", "1"), ("TP3", "1"), 0.18),
    (net_code_by_name["/I2C_SDA"], ("U1", "29"), ("R33", "1"), 0.14),
    (net_code_by_name["/I2C_SDA"], ("R33", "1"), ("TP4", "1"), 0.18),
    (net_code_by_name["/I2C_INT"], ("U1", "30"), ("R6", "2"),  0.14),
    (net_code_by_name["/I2C_INT"], ("R6", "2"),  ("TP5", "1"), 0.18),
    (net_code_by_name["/BAT_NUM"], ("U1", "26"), ("SW1", "1"), 0.14),
    (net_code_by_name["/VSET"],    ("U1", "28"), ("SW1", "6"), 0.14),


    (net_code_by_name["/PSET"], ("U1", "31"), ("R24", "1"), 0.14),
    (net_code_by_name["/CC1"],  ("J1", "A5"), ("U1", "37"), 0.14),
    (net_code_by_name["/CC2"],  ("J1", "B5"), ("U1", "34"), 0.14),
    (net_code_by_name["/DPC"],  ("J1", "A6"), ("U1", "35"), 0.14),
    (net_code_by_name["/DMC"],  ("J1", "A7"), ("U1", "36"), 0.14),

    # Dual NTC
    (net_code_by_name["/NTC"], ("C22", "2"), ("J2", "1"),  0.20),
    (net_code_by_name["/NTC"], ("J2", "1"),  ("JP1", "2"), 0.20),
    (net_code_by_name["/NTC"], ("JP1", "2"), ("TP1", "1"), 0.20),
    (net_code_by_name["Net-(JP1-A)"], ("JP1", "1"), ("R25", "2"), 0.20),
    (net_code_by_name["/NTC"], ("U1", "32"), ("C22", "2"), 0.14),

    # EN button & BAT tap
    (net_code_by_name["Net-(R34-Pad1)"], ("SW2", "2"), ("R34", "1"), 0.18),
    (net_code_by_name["/EN"], ("R34", "2"), ("R35", "2"), 0.18),
    (net_code_by_name["/EN"], ("R34", "2"), ("U1", "33"), 0.14),

    # 4-LED Charlieplex
    (net_code_by_name["Net-(D1-A)"], ("R11", "2"), ("D1", "1"), 0.18),
    (net_code_by_name["Net-(D1-A)"], ("D1", "1"),  ("D2", "2"), 0.18),
    (net_code_by_name["Net-(D3-A)"], ("R12", "2"), ("D3", "1"), 0.18),
    (net_code_by_name["Net-(D3-A)"], ("D3", "1"),  ("D4", "2"), 0.18),
    (net_code_by_name["Net-(D1-K)"], ("R13", "2"), ("D4", "1"), 0.18),
    (net_code_by_name["Net-(D1-K)"], ("D4", "1"),  ("D3", "2"), 0.18),
    (net_code_by_name["Net-(D1-K)"], ("D3", "2"),  ("D2", "1"), 0.18),
    (net_code_by_name["Net-(D1-K)"], ("D2", "1"),  ("D1", "2"), 0.18),
    (net_code_by_name["/LED1"], ("U1", "43"), ("R11", "1"), 0.14),
    (net_code_by_name["/LED2"], ("U1", "44"), ("R12", "1"), 0.14),
    (net_code_by_name["/LED3"], ("U1", "25"), ("R13", "1"), 0.14),
]


for pd in world_pads:
    if pd["net_code"] != GND_CODE or pd["ptype"] != "smd":continue
    if pd["ref"] in ("U1","P2","J1","C4","C5","C6","C7","C8","C9","C10","C11","C14"):continue
    if not add_via((pd["wx"],pd["wy"]), GND_CODE, .5,.30):raise ValueError(pd)

# F.Cu = 0, In2.Cu = 1. Fixed routes in mm for this placement.
paths = [
    [[0, 12.0, 12.75], [0, 12.0, 13.25], [0, 11.85, 13.4]],
    [[0, 10.45, 13.4], [0, 10.45, 18.05], [0, 11.45, 19.05]],
    [[0, 17.7, 13.9], [0, 17.9, 13.9], [0, 17.95, 13.95], [0, 19.95, 13.95], [0, 20.5, 13.4]],
    [[0, 21.9, 13.4], [0, 20.4, 14.9], [0, 20.4, 19.05]],
    [[0, 10.05, 8.05], [0, 9.15, 7.15], [0, 9.15, 6.85], [0, 8.45, 6.15]],
    [[0, 10.05, 8.05], [0, 11.45, 9.45], [0, 11.9, 9.45], [0, 12.0, 9.55]],
    [[0, 10.8, 5.0], [0, 10.8, 5.82], [0, 11.07, 6.09], [0, 11.07, 7.32], [0, 10.95, 7.44], [0, 10.95, 8.55], [0, 11.55, 9.15]],
    [[0, 10.05, 11.05], [0, 10.85, 11.85], [0, 10.85, 12.25]],
    [[0, 9.35, 12.25], [0, 8.65, 11.55], [0, 8.65, 8.9], [0, 8.75, 8.8], [0, 8.75, 7.85], [0, 8.45, 7.55]],
    [[0, 9.35, 12.25], [0, 9.0, 12.6], [1, 9.0, 12.6], [1, 9.0, 10.85], [1, 9.65, 10.2], [1, 11.2, 10.2], [1, 11.45, 9.95]],
    [[0, 23.5, 11.05], [0, 24.55, 11.05], [0, 25.1, 11.6]],
    [[0, 25.1, 10.1], [0, 25.1, 8.95]],
    [[0, 25.1, 10.1], [0, 25.1, 10.4], [0, 25.8, 11.1], [0, 25.8, 12.1], [0, 25.55, 12.35], [0, 20.3, 12.35]],
    [[0, 23.5, 8.05], [0, 24.6, 8.05], [0, 25.1, 7.55]],
    [[0, 23.5, 8.05], [0, 23.5, 6.95], [0, 24.0, 6.45]],
    [[0, 6.35, 2.2], [0, 4.3, 4.25], [0, 3.4, 4.25], [0, 2.7, 4.95]],
    [[0, 8.1, 2.65], [0, 7.9, 2.85], [0, 7.5, 2.85], [0, 7.35, 3.0], [0, 7.35, 3.6], [0, 8.15, 4.4], [0, 8.6, 4.4], [1, 8.6, 4.4], [1, 8.7, 4.5], [1, 9.6, 4.5], [1, 10.9, 5.8], [1, 11.55, 5.8], [0, 11.55, 5.8], [0, 11.55, 7.5], [0, 11.7, 7.65]],
    [[0, 8.1, 3.3], [1, 8.1, 3.3], [1, 8.1, 5.0], [1, 9.65, 6.55], [1, 10.0, 6.55], [1, 11.45, 8.0], [1, 11.45, 8.35]],
    [[0, 20.3, 10.4], [0, 21.7, 10.4], [0, 21.95, 10.15]],
    [[0, 21.0, 10.05], [0, 21.25, 9.8], [0, 21.25, 9.65], [0, 21.95, 8.95]],
    [[0, 21.95, 8.95], [0, 21.95, 8.65], [0, 21.7, 8.4], [1, 21.7, 8.4], [1, 22.05, 8.05], [1, 22.15, 8.05], [1, 22.7, 7.5], [1, 22.7, 7.05], [1, 23.7, 6.05], [1, 23.7, 3.15], [0, 23.7, 3.15], [0, 23.7, 1.1]],
    [[0, 23.7, 1.1], [0, 23.7, 2.4]],
    [[0, 21.0, 8.1], [0, 21.05, 8.15], [0, 21.05, 8.2], [1, 21.05, 8.2], [1, 20.9, 8.05], [1, 20.8, 8.05], [1, 20.25, 7.5], [1, 20.25, 5.9], [1, 21.7, 4.45], [1, 21.7, 1.55], [0, 21.7, 1.55], [0, 22.15, 1.1], [0, 22.2, 1.1]],
    [[0, 22.2, 1.1], [0, 22.55, 1.1], [0, 23.25, 0.4], [0, 25.0, 0.4], [0, 25.65, 1.05]],
    [[0, 20.65, 7.0], [0, 20.75, 6.9], [0, 20.95, 6.9], [0, 21.6, 6.25], [0, 21.6, 5.6], [1, 21.6, 5.6], [1, 22.45, 4.75], [1, 22.5, 4.75], [1, 22.7, 4.55], [1, 22.7, 3.6], [1, 22.55, 3.45], [0, 22.55, 3.45], [0, 22.55, 2.75], [0, 22.2, 2.4]],
    [[0, 22.2, 2.4], [0, 23.45, 3.65], [0, 24.65, 3.65], [0, 25.65, 2.65]],
    [[1, 20.75, 6.4], [1, 21.5, 6.4], [1, 22.7, 5.2], [1, 22.7, 5.05], [1, 23.2, 4.55], [0, 23.2, 4.55], [0, 23.45, 4.3], [0, 23.7, 4.3]],
    [[0, 23.7, 4.3], [0, 25.6, 4.3], [0, 25.65, 4.25]],
    [[1, 20.7, 8.75], [1, 21.35, 8.75], [1, 21.5, 8.9], [1, 21.9, 8.9], [1, 23.0, 7.8], [1, 23.0, 7.55], [1, 23.3, 7.25], [1, 25.5, 7.25], [1, 26.35, 8.1], [0, 26.35, 8.1], [0, 28.0, 9.75], [0, 28.0, 11.65]],
    [[1, 21.0, 7.55], [1, 22.1, 6.45], [1, 22.1, 6.25], [1, 23.1, 5.25], [1, 23.2, 5.25], [0, 23.2, 5.25], [0, 27.9, 5.25], [0, 33.4, 10.75], [0, 33.5, 10.75], [0, 34.3, 11.55], [0, 34.3, 11.65]],
    [[0, 19.75, 5.5], [0, 19.7, 5.55], [1, 19.7, 5.55], [1, 20.35, 4.9], [1, 20.5, 4.9], [1, 21.05, 4.35], [1, 21.05, 2.75], [0, 21.05, 2.75], [0, 21.05, 2.55], [0, 20.9, 2.4]],
    [[0, 7.3, 9.55], [0, 8.25, 8.6], [1, 8.25, 8.6], [1, 9.8, 7.05], [0, 9.8, 7.05], [0, 10.55, 6.3], [1, 10.55, 6.3], [1, 11.9, 6.3], [1, 13.2, 5.0], [1, 14.7, 5.0], [1, 15.2, 5.5], [0, 15.2, 5.5], [0, 15.4, 5.7]],
    [[0, 7.3, 12.55], [0, 7.35, 12.55], [1, 7.35, 12.55], [1, 5.65, 10.85], [1, 5.2, 10.85], [1, 3.8, 9.45], [1, 3.8, 3.85], [1, 5.95, 1.7], [1, 8.1, 1.7], [1, 8.9, 0.9], [1, 12.25, 0.9], [1, 12.5, 0.65], [1, 12.9, 0.65], [1, 16.1, 3.85], [1, 17.1, 3.85], [1, 17.7, 4.45], [1, 17.7, 5.5]],
    [[1, 7.7, 10.55], [1, 5.85, 8.7], [1, 4.7, 8.7], [1, 4.1, 8.1], [1, 4.1, 4.75], [1, 6.15, 2.7], [1, 7.55, 2.7], [1, 9.05, 1.2], [1, 12.05, 1.2], [1, 14.4, 3.55], [1, 15.15, 3.55], [1, 17.0, 5.4], [1, 17.0, 5.5]],
    [[0, 8.35, 9.9], [0, 8.15, 9.7], [1, 8.15, 9.7], [1, 7.35, 8.9], [1, 6.5, 8.9], [1, 6.2, 8.6], [1, 6.2, 8.2], [1, 6.85, 7.55], [1, 6.95, 7.55], [1, 7.6, 6.9], [1, 7.6, 3.1], [1, 7.9, 2.8], [1, 8.9, 2.8], [1, 10.15, 4.05], [1, 12.25, 4.05], [1, 12.45, 3.85], [1, 15.0, 3.85], [1, 16.35, 5.2], [1, 16.35, 5.5]],
    [[0, 20.55, 5.0], [0, 20.65, 5.1], [0, 22.35, 5.1], [0, 23.0, 5.75], [0, 24.5, 5.75], [0, 25.85, 7.1], [0, 25.85, 10.7], [0, 26.1, 10.95], [0, 26.1, 12.25], [0, 25.7, 12.65], [0, 24.35, 12.65], [0, 24.2, 12.8], [0, 24.2, 14.45], [0, 25.4, 15.65], [1, 25.4, 15.65], [1, 28.75, 19.0], [1, 28.75, 19.25], [0, 28.75, 19.25], [0, 28.75, 19.75]],
    [[0, 28.75, 19.75], [0, 29.4, 20.4], [0, 29.4, 20.7], [0, 29.55, 20.85], [0, 30.45, 20.85], [0, 32.7, 18.6], [0, 32.7, 18.4]],
    [[0, 32.7, 18.4], [0, 32.7, 20.55], [1, 32.7, 20.55], [1, 34.05, 21.9], [0, 34.05, 21.9], [0, 34.05, 22.65], [0, 34.35, 22.95]],
    [[0, 31.2, 18.4], [0, 28.95, 18.4], [0, 28.8, 18.25]],
    [[1, 19.05, 5.5], [1, 20.15, 4.4], [1, 20.3, 4.4], [0, 20.3, 4.4], [0, 20.3, 4.75], [0, 20.55, 5.0]],
    [[0, 5.55, 18.15], [0, 6.7, 17.0], [0, 6.7, 16.8], [0, 7.35, 16.15]],
    [[0, 8.85, 16.15], [0, 8.85, 17.45]],
    [[0, 8.85, 16.15], [0, 9.2, 15.8], [1, 9.2, 15.8], [1, 11.4, 13.6], [1, 14.1, 13.6], [1, 16.7, 11.0], [1, 16.7, 7.2], [1, 18.4, 5.5]],
    [[0, 8.95, 19.4], [0, 8.3, 20.05], [0, 2.3, 20.05], [0, 1.1, 21.25]],
    [[0, 1.1, 21.25], [0, 1.1, 21.7], [0, 0.45, 22.35], [0, 0.45, 23.35], [0, 0.6, 23.5], [0, 2.05, 23.5], [0, 2.7, 22.85]],
    [[0, 8.95, 20.7], [0, 8.25, 21.4], [0, 6.95, 21.4], [0, 6.55, 21.0], [0, 6.55, 20.75], [0, 6.4, 20.6], [0, 4.95, 20.6], [0, 4.3, 21.25]],
    [[0, 4.3, 21.25], [0, 5.9, 22.85]],
    [[0, 8.95, 22.05], [0, 8.65, 22.05], [0, 7.95, 22.75], [0, 6.95, 22.75], [0, 5.9, 21.7], [0, 5.9, 21.25]],
    [[0, 5.9, 21.25], [0, 5.9, 21.7], [0, 6.55, 22.35], [0, 6.55, 23.35], [0, 6.4, 23.5], [0, 4.95, 23.5], [0, 4.3, 22.85]],
    [[0, 4.3, 22.85], [0, 2.7, 21.25]],
    [[0, 2.7, 21.25], [0, 1.1, 22.85]],
    [[0, 14.45, 5.6], [0, 14.45, 5.8], [1, 14.45, 5.8], [1, 14.45, 10.3], [1, 14.7, 10.55], [1, 14.7, 12.55], [1, 13.95, 13.3], [1, 11.25, 13.3], [1, 9.25, 15.3], [1, 9.0, 15.3], [1, 8.2, 16.1], [1, 8.2, 18.2], [1, 8.35, 18.35], [0, 8.35, 18.35], [0, 7.45, 19.25], [0, 7.45, 19.4]],
    [[1, 13.4, 5.5], [1, 11.95, 6.95], [1, 11.95, 8.55], [1, 10.6, 9.9], [1, 9.5, 9.9], [1, 8.2, 11.2], [1, 8.2, 15.65], [1, 7.85, 16.0], [1, 7.85, 20.3], [1, 7.6, 20.55], [0, 7.6, 20.55], [0, 7.45, 20.7]],
    [[1, 20.65, 9.55], [1, 19.8, 10.4], [1, 17.9, 10.4], [1, 14.8, 13.5], [1, 14.8, 14.7], [1, 7.6, 21.9], [0, 7.6, 21.9], [0, 7.45, 22.05]],
]
if len(paths)!=len(ROUTE_LIST):raise ValueError('routes')
for (nc,a,b,tw),pts in zip(ROUTE_LIST,paths):
    p,l=pin_endpoint(*a);q1,h=pin_endpoint(*b)
    tw=.14
    for lay,x,y in pts:
        if l!=lay:via(nc,(x,y),.5)
        else:add_seg(p,(x,y),tw,LAYERS[l],nc)
        p=(x,y);l=lay
    add_seg(p,q1,tw,LAYERS[l],nc)

# 6. SERIALIZE COMPLETE KICAD 10 6-LAYER .kicad_pcb FILE
# ==============================================================================
def rounded_rect_edge(w, h, r):
    lines = []
    for (x1, y1), (x2, y2) in [((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))]:
        lines.append(f'  (gr_line (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid {q(uid())}))')
    k = r * (1.0 - math.sqrt(0.5))
    for (x1, y1), (xm, ym), (x2, y2) in [
        ((w - r, 0), (w - k, k), (w, r)),
        ((w, h - r), (w - k, h - k), (w - r, h)),
        ((r, h), (k, h - k), (0, h - r)),
        ((0, r), (k, k), (r, 0)),
    ]:
        lines.append(f'  (gr_arc (start {fmt(x1)} {fmt(y1)}) (mid {fmt(xm)} {fmt(ym)}) (end {fmt(x2)} {fmt(y2)}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid {q(uid())}))')
    return "\n".join(lines)

fp_sexprs = []
for ref, (cx, cy, rot) in PLACE.items():
    info = comps[ref]
    fp = copy.deepcopy(fp_templates[info["fp_name"]])
    fp.description = str(info["val"])
    fp.libId = None
    fp.entryName = info["fp_full"]
    fp.layer = "F.Cu"
    fp.position = Position(X=cx, Y=cy, angle=rot)
    fp.tstamp = info["tstamp"] or uid()
    fp.path = f"/{info['tstamp']}" if info["tstamp"] else ""
    new_graphics = []
    for g in fp.graphicItems:
        if hasattr(g, "type"):
            if g.type == "reference":
                g.text = ref
                g.layer = "F.Fab"
                g.position.X = g.position.Y = 0
                g.effects.font.height = g.effects.font.width = .45 if ref[0] in "CRD" else .68
                g.effects.font.thickness = .08 if ref[0] in "CRD" else .12
                g.hide = False
            elif g.type == "value":
                g.text = info["val"]
                g.layer = "F.Fab"
                g.hide = True
            elif g.type == "user" and g.layer == "F.Fab":
                g.hide = True
        if ref == "J1" and getattr(g, "layer", "") == "F.SilkS" and hasattr(g, "start") and hasattr(g, "end"):
            if g.start.Y > 3.6 or g.end.Y > 3.6:
                g.layer = "F.Fab"
        new_graphics.append(g)
    fp.graphicItems = new_graphics
    for p in fp.pads:
        p.position.angle = ((p.position.angle or 0) + rot) % 360
        pnum = str(p.number)
        nc, nn = pad_to_net.get((ref, pnum), (0, ""))
        if nc > 0:
            p.net = Net(number=nc, name=nn)
    fp.properties["LCSC Part"] = info["fields"].get("LCSC Part", "")
    fp.properties["MPN"] = info["fields"].get("MPN", "")
    fp.properties["Datasheet"] = info["ds"]
    fp_sexprs.append(fp.to_sexpr(indent=2))

gr_texts = []
def add_silk(txt, x, y, layer="F.SilkS", size=0.8, thick=0.14, rot=0, justify=""):
    parts = []
    if justify:
        parts.append(justify)
    if layer == "B.SilkS":
        parts.append("mirror")
    j_str = f" (justify {' '.join(parts)})" if parts else ""
    gr_texts.append(f"""  (gr_text {q(txt)} (at {fmt(x)} {fmt(y)} {rot}) (layer {q(layer)}) (uuid {q(uid())})
    (effects (font (size {fmt(size)} {fmt(size)}) (thickness {fmt(thick)})){j_str})
  )""")

def silkline(x,y,X,Y,ly='F.SilkS',width=.14):
    gr_texts.append(f'  (gr_line (start {x} {y}) (end {X} {Y}) (stroke (width {width}) (type solid)) (layer "{ly}") (uuid {q(uid())}))')
def dot(x,y,r=.17):
    gr_texts.append(f'  (gr_circle (center {x} {y}) (end {x+r} {y}) (stroke (width .12) (type solid)) (fill solid) (layer "F.SilkS") (uuid {q(uid())}))')
def top(txt,x,y,s=.68,t=.13,a=0):
    add_silk(txt,x,y,'F.SilkS',s,t,a)
top('B+',37.19,18.45,.68,.13)
top('B-',35.02,18.45,.68,.13)
# Keep polarity explicit despite adjacent NTC terminals.
for x,sign in [(36.04,1),(38.21,-1)]:
    y=18.45+.57*sign
    silkline(x,18.45-.48*sign,x,y,width=.135)
    for dx in [-.21,.21]:silkline(x,y,x+dx,y-sign*.29,width=.135)
top('G',33.64,18.45,.59,.11)
top('JP1',31.95,19.72,.57,.11)
top('NTC',23.69,23.59,.64,.12)
top('EN',1.38,16.26,.63,.13)
top('45W',8.20,23.61,.66,.12)
for x,v in zip([1.1,2.7,4.3,5.9],['1','2','3','4']):
    top(v,x,23.84,.58,.11)
dot(13.47,13.92,.12)
dot(7.23,.67,.12)
dot(27.19,11.86,.145)
dot(28.06,19.48,.13)
dot(25.52,18.36,.115)

def back(txt,x,y,s=.85,t=.155):
    add_silk(txt,W-x,y,'B.SilkS',s,t)
def rule(x,y,X,Y,width=.14):
    silkline(round(W-x,3),y,round(W-X,3),Y,'B.SilkS',width)
back('IP2369',5.25,1.98,1.28,.23)
back('45W  /  USB-C PD',19.4,1.98,.96,.17)
back('2S - 6S',33.65,1.98,.96,.17)
rule(1.1,3.64,37.7,3.64,.2)
back('SW1   /   POWER OFF',10.05,5.25,.89,.16)
back('ONE ON IN EACH GROUP',10.05,6.91,.66,.125)
rule(1.1,8.0,18.94,8.)
for i in range(5):
    x=2.97+3.54*i
    back(str(i+1),x,9.29,.80,.15)
    back(str(i+2)+'S',x,11.24,.90,.16)
rule(1.1,12.63,18.94,12.63)
for i,label in enumerate(['3.65V','4.20V','4.35V']):
    x=4.03+6.02*i
    back(str(i+6),x,14,.81,.15)
    back(label,x,15.9,.78,.145)
rule(1.1,17.13,18.94,17.13)
back('6 = LiFePO4',10,18.74,.76,.14)
rule(19.41,4.49,19.41,19.31)
back('GND',22.7,6.1,.74,.14)
back('THERMAL',22.7,11.66,.63,.12)
back('TP3-5   SCL   SDA   INT',28.26,4.72,.57,.11)
back('USB-C',30.26,10.72,.85,.16)
back('PD',35.9,10.72,.88,.16)
back('NTC   /   10K B3380',26.59,14,.73,.14)
back('CUT JP1 FOR PROBE',28.55,16.91,.68,.13)
back('T = TP1    GND = TP2',28.55,18.7,.65,.12)
rule(1.1,20.29,37.7,20.29,.2)
back('BMS REQUIRED',9.87,22.4,.87,.16)
back('REV 1.3',33.5,22.4,.85,.15)
bmask_window = f'  (gr_rect (start 13.3 7.35) (end 18.9 10.45) (stroke (width 0.05) (type solid)) (fill solid) (layer "B.Mask") (uuid {q(uid())}))'

net_lines = [f'  (net {code} {q(name)})' for code, name in sorted(nets.items())]
seg_lines = [f'  (segment (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) (width {fmt(w)}) (layer {q(layer)}) (net {nc}) (uuid {q(uid())}))'
             for x1, y1, x2, y2, w, layer, nc in tracks]
via_lines = [f'  (via (at {fmt(x)} {fmt(y)}) (size {fmt(sz)}) (drill {fmt(dr)}) (layers "F.Cu" "B.Cu") (capping yes) (filling yes) (net {nc}) (uuid {q(uid())}))'
             for x, y, sz, dr, nc in vias]

zone_lines = []
for z in zones:
    pts_s = " ".join(f"(xy {fmt(x)} {fmt(y)})" for x, y in z["pts"])
    conn = " (connect_pads yes (clearance 0.2))" if z["solid"] else f' (connect_pads (clearance {fmt(z["clearance"])}))'
    zone_lines.append(f"""  (zone (net {z["net_code"]}) (net_name {q(z["net_name"])}) (layer {q(z["layer"])}) (uuid {q(uid())}) (hatch edge 0.5)
    (priority {z["priority"]})
    {conn}
    (min_thickness {fmt(z["min_thickness"])})
    (filled_areas_thickness no)
    (fill yes (thermal_gap 0.22) (thermal_bridge_width 0.30))
    (polygon (pts {pts_s}))
  )""")

native_edge = rounded_rect_edge(W,H,CR)
pcb_content = f"""(kicad_pcb
  (version 20240108)
  (generator "ip2369_gen")
  (generator_version "1.3")
  (general
    (thickness 1.6)
    (legacy_teardrops no)
  )
  (paper "A4")
  (title_block
    (title "IP2369 45W Bidirectional USB-C Charger (6-Layer Flat-Bottom)")
    (date "2026-12-23")
    (rev "V1.3")
    (company "Antigravity Hardware Design")
  )
  (layers
    (0 "F.Cu" signal)
    (1 "In1.Cu" power)
    (2 "In2.Cu" signal)
    (3 "In3.Cu" power)
    (4 "In4.Cu" power)
    (31 "B.Cu" power)
    (32 "B.Adhes" user "B.Adhesive")
    (33 "F.Adhes" user "F.Adhesive")
    (34 "B.Paste" user)
    (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user)
    (39 "F.Mask" user)
    (40 "Dwgs.User" user "User.Drawings")
    (41 "Cmts.User" user "User.Comments")
    (42 "Eco1.User" user "User.Eco1")
    (43 "Eco2.User" user "User.Eco2")
    (44 "Edge.Cuts" user)
    (45 "Margin" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user)
    (49 "F.Fab" user)
  )
  (setup
    (stackup
      (layer "F.SilkS" (type "Top Silk Screen"))
      (layer "F.Paste" (type "Top Solder Paste"))
      (layer "F.Mask" (type "Top Solder Mask") (color "Green") (thickness 0.01))
      (layer "F.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 1" (type "prepreg") (thickness 0.0994) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
      (layer "In1.Cu" (type "copper") (thickness 0.0152))
      (layer "dielectric 2" (type "core") (thickness 0.55) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
      (layer "In2.Cu" (type "copper") (thickness 0.0152))
      (layer "dielectric 3" (type "prepreg") (thickness 0.1088) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
      (layer "In3.Cu" (type "copper") (thickness 0.0152))
      (layer "dielectric 4" (type "core") (thickness 0.55) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
      (layer "In4.Cu" (type "copper") (thickness 0.0152))
      (layer "dielectric 5" (type "prepreg") (thickness 0.0994) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
      (layer "B.Cu" (type "copper") (thickness 0.035))
      (layer "B.Mask" (type "Bottom Solder Mask") (color "Green") (thickness 0.01))
      (layer "B.Paste" (type "Bottom Solder Paste"))
      (layer "B.SilkS" (type "Bottom Silk Screen"))
      (copper_finish "ENIG")
      (dielectric_constraints no)
    )
    (aux_axis_origin 0 24.5)
    (capping yes)
    (filling yes)
    (pad_to_mask_clearance 0.025)
    (solder_mask_min_width 0.05)
    (allow_soldermask_bridges_in_footprints no)
  )
{chr(10).join(net_lines)}
{native_edge}
{bmask_window}
{chr(10).join(gr_texts)}
{chr(10).join(fp_sexprs)}
{chr(10).join(seg_lines)}
{chr(10).join(via_lines)}
{chr(10).join(zone_lines)}
)
"""

with open(pcb_path, "w", encoding="utf-8") as f:
    f.write(pcb_content)
print(f"Wrote 6-layer PCB: {pcb_path} ({os.path.getsize(pcb_path)} bytes), segs={len(tracks)}, vias={len(vias)}, zones={len(zones)}, total={time.time()-t0:.2f}s")

from frame import make_frame
make_frame(proj,pcb_content,native_edge)
