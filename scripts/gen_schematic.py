import os, uuid, math
from kiutils.symbol import SymbolLib

proj = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sym_lib_path = os.path.join(proj, "libs", "ip2369_parts.kicad_sym")
sch_path = os.path.join(proj, "ip2369_45w_charger.kicad_sch")

slib = SymbolLib.from_file(sym_lib_path)
sym_map = {s.entryName: s for s in slib.symbols}

def uid():
    return str(uuid.uuid4())

def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'

def fmt(v):
    # snap cleanly to 2 decimal places (or exact 1.27 grid)
    return f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0"

# Helper: compute world pin position in KiCad schematic coordinates!
# IMPORTANT: In KiCad schematics, Y increases DOWNWARD on the page,
# whereas in symbol definitions (lib_symbols), Y increases UPWARD!
# So for a symbol placed at (sx, sy) with rotation `rot` (CCW in symbol space = CCW on screen? Let's be exact!):
# In KiCad sch:
#   px_rot = px * cos(a) - py * sin(a)
#   py_rot = px * sin(a) + py * cos(a)
#   world_x = sx + px_rot
#   world_y = sy - py_rot
# Let's double check with KiCad ERC right after generating!
def pin_world_pos(sym_name, pin_num, sx, sy, rot=0, mirror=None):
    sym = sym_map[sym_name]
    for u in sym.units:
        for p in u.pins:
            if str(p.number) == str(pin_num):
                px, py = p.position.X, p.position.Y
                # KiCad order: rotate first in symbol space, then mirror in world space!
                rad = math.radians(rot)
                c, s = round(math.cos(rad)), round(math.sin(rad))
                rx = px * c - py * s
                ry = px * s + py * c
                if mirror == "x":
                    ry = -ry
                elif mirror == "y":
                    rx = -rx
                wx = round(sx + rx, 4)
                wy = round(sy - ry, 4)
                return (wx, wy)
    raise KeyError(f"Pin {pin_num} not found on {sym_name}")

# Build embedded lib_symbols text directly from ip2369_parts.kicad_sym + GND/PWR_FLAG power symbols
# Strip outer (kicad_symbol_lib ...) and prefix each symbol name with "ip2369_parts:"
with open(sym_lib_path, "r", encoding="utf-8") as f:
    raw_lib = f.read()

# Use kiutils to serialize each symbol cleanly with lib prefix
# Also fix all EasyEDA symbol pins to passive in the library itself so schematic & lib match 100%!
lib_changed = False
for sym in slib.symbols:
    for u in sym.units:
        for p in u.pins:
            if p.electricalType != "passive":
                p.electricalType = "passive"
                lib_changed = True
if lib_changed:
    slib.to_file(sym_lib_path)

def serialize_lib_symbol(sym, lib_prefix="ip2369_parts"):
    import copy
    sc = copy.deepcopy(sym)
    sc.entryName = f"{lib_prefix}:{sym.entryName}"
    return sc.to_sexpr(indent=4)

gnd_sym = """    (symbol "power:GND" (power) (pin_names (offset 0)) (in_bom yes) (on_board yes)
      (property "Reference" "#PWR" (at 0 -6.35 0) (effects (font (size 1.27 1.27)) hide))
      (property "Value" "GND" (at 0 -3.81 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "GND_0_1"
        (polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27) (xy 0 -1.27))
          (stroke (width 0) (type default)) (fill (type none)))
      )
      (symbol "GND_1_1"
        (pin power_in line (at 0 0 270) (length 0) hide
          (name "GND" (effects (font (size 1.27 1.27))))
          (number "1" (effects (font (size 1.27 1.27))))
        )
      )
    )"""

pwr_flag_sym = """    (symbol "power:PWR_FLAG" (power) (pin_names (offset 0)) (in_bom yes) (on_board yes)
      (property "Reference" "#FLG" (at 0 1.905 0) (effects (font (size 1.27 1.27)) hide))
      (property "Value" "PWR_FLAG" (at 0 3.81 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "PWR_FLAG_0_1"
        (pin power_out line (at 0 0 90) (length 0)
          (name "pwr" (effects (font (size 1.27 1.27))))
          (number "1" (effects (font (size 1.27 1.27))))
        )
      )
      (symbol "PWR_FLAG_1_1"
        (polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27))
          (stroke (width 0) (type default)) (fill (type none)))
      )
    )"""

# Schematic collectors
symbols_sexpr = []
wires = []
junctions = []
labels = []
no_connects = []
texts = []
boxes = []

placed_pins = {}  # (ref, pin_num) -> (x, y)
pwr_counter = [1]
flg_counter = [1]
root_uuid = uid()

def add_wire(p1, p2):
    if abs(p1[0] - p2[0]) < 1e-4 and abs(p1[1] - p2[1]) < 1e-4:
        return
    wires.append(f"  (wire (pts (xy {fmt(p1[0])} {fmt(p1[1])}) (xy {fmt(p2[0])} {fmt(p2[1])})) (stroke (width 0) (type default)) (uuid {q(uid())}))")

def add_ortho(p1, p2, mid_x=None, mid_y=None):
    if abs(p1[0] - p2[0]) < 1e-4 or abs(p1[1] - p2[1]) < 1e-4:
        add_wire(p1, p2)
    elif mid_x is not None:
        add_wire(p1, (mid_x, p1[1]))
        add_wire((mid_x, p1[1]), (mid_x, p2[1]))
        add_wire((mid_x, p2[1]), p2)
    elif mid_y is not None:
        add_wire(p1, (p1[0], mid_y))
        add_wire((p1[0], mid_y), (p2[0], mid_y))
        add_wire((p2[0], mid_y), p2)
    else:
        add_wire(p1, (p2[0], p1[1]))
        add_wire((p2[0], p1[1]), p2)

def add_junc(p):
    junctions.append(f"  (junction (at {fmt(p[0])} {fmt(p[1])}) (diameter 0) (color 0 0 0 0) (uuid {q(uid())}))")

def add_label(name, p, rot=0, justify="left"):
    labels.append(f"  (label {q(name)} (at {fmt(p[0])} {fmt(p[1])} {rot}) (fields_autoplaced) (effects (font (size 1.27 1.27)) (justify {justify} bottom)) (uuid {q(uid())}))")

def add_nc(p):
    no_connects.append(f"  (no_connect (at {fmt(p[0])} {fmt(p[1])}) (uuid {q(uid())}))")

def add_box(x1, y1, x2, y2, title):
    boxes.append(f"""  (polyline (pts (xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)}) (xy {fmt(x1)} {fmt(y2)}) (xy {fmt(x1)} {fmt(y1)}))
    (stroke (width 0.254) (type dash) (color 60 110 180 1)) (fill (type none)) (uuid {q(uid())}))""")
    texts.append(f"""  (text {q(title)} (exclude_from_sim no) (at {fmt(x1 + 2.54)} {fmt(y1 + 3.81)} 0)
    (effects (font (size 2.0 2.0) bold) (justify left)) (uuid {q(uid())}))""")

def add_note(x, y, txt, size=1.4):
    texts.append(f"""  (text {q(txt)} (exclude_from_sim no) (at {fmt(x)} {fmt(y)} 0)
    (effects (font (size {size} {size})) (justify left top)) (uuid {q(uid())}))""")

def add_gnd(p):
    ref = f"#PWR{pwr_counter[0]:03d}"
    pwr_counter[0] += 1
    u = uid()
    symbols_sexpr.append(f"""  (symbol (lib_id "power:GND") (at {fmt(p[0])} {fmt(p[1])} 0) (unit 1)
    (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid {q(u)})
    (property "Reference" {q(ref)} (at {fmt(p[0])} {fmt(p[1]+6.35)} 0) (effects (font (size 1.27 1.27)) hide))
    (property "Value" "GND" (at {fmt(p[0])} {fmt(p[1]+3.81)} 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "" (at {fmt(p[0])} {fmt(p[1])} 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (at {fmt(p[0])} {fmt(p[1])} 0) (effects (font (size 1.27 1.27)) hide))
    (pin "1" (uuid {q(uid())}))
    (instances (project "ip2369_45w_charger" (path "/{root_uuid}" (reference {q(ref)}) (unit 1))))
  )""")

def add_pwr_flag(p):
    ref = f"#FLG{flg_counter[0]:03d}"
    flg_counter[0] += 1
    u = uid()
    symbols_sexpr.append(f"""  (symbol (lib_id "power:PWR_FLAG") (at {fmt(p[0])} {fmt(p[1])} 0) (unit 1)
    (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid {q(u)})
    (property "Reference" {q(ref)} (at {fmt(p[0])} {fmt(p[1]-1.905)} 0) (effects (font (size 1.27 1.27)) hide))
    (property "Value" "PWR_FLAG" (at {fmt(p[0])} {fmt(p[1]-3.81)} 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "" (at {fmt(p[0])} {fmt(p[1])} 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (at {fmt(p[0])} {fmt(p[1])} 0) (effects (font (size 1.27 1.27)) hide))
    (pin "1" (uuid {q(uid())}))
    (instances (project "ip2369_45w_charger" (path "/{root_uuid}" (reference {q(ref)}) (unit 1))))
  )""")

def place(sym_name, ref, val, x, y, rot=0, mirror=None, fp=None, lcsc="", mpn="", in_bom=True, ref_off=(0, -3.81), val_off=(0, 3.81)):
    sym = sym_map[sym_name]
    props = {p.key: p.value for p in sym.properties}
    fp_val = fp if fp is not None else props.get("Footprint", "")
    ds_val = props.get("Datasheet", "")
    u = uid()
    pin_lines = []
    for unit in sym.units:
        for p in unit.pins:
            pnum = str(p.number)
            pin_lines.append(f'    (pin {q(pnum)} (uuid {q(uid())}))')
            placed_pins[(ref, pnum)] = pin_world_pos(sym_name, pnum, x, y, rot, mirror)
    mir_str = f" (mirror {mirror})" if mirror else ""
    in_bom_s = "yes" if in_bom else "no"
    symbols_sexpr.append(f"""  (symbol (lib_id {q("ip2369_parts:" + sym_name)}) (at {fmt(x)} {fmt(y)} {rot}){mir_str} (unit 1)
    (exclude_from_sim no) (in_bom {in_bom_s}) (on_board yes) (dnp no) (uuid {q(u)})
    (property "Reference" {q(ref)} (at {fmt(x + ref_off[0])} {fmt(y + ref_off[1])} 0) (effects (font (size 1.27 1.27))))
    (property "Value" {q(val)} (at {fmt(x + val_off[0])} {fmt(y + val_off[1])} 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" {q(fp_val)} (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" {q(ds_val)} (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) hide))
    (property "LCSC Part" {q(lcsc)} (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) hide))
    (property "MPN" {q(mpn)} (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) hide))
{chr(10).join(pin_lines)}
    (instances (project "ip2369_45w_charger" (path "/{root_uuid}" (reference {q(ref)}) (unit 1))))
  )""")

def P(ref, pin):
    return placed_pins[(ref, str(pin))]

# ==============================================================================
# SHEET LAYOUT: A2 Landscape (594 x 420 mm) -> Clean spacious grid on 2.54 mm!
# ==============================================================================
# Zone 1 (Top-Left): USB-C Input, TVS, Q1 VBUS Isolation FET, VIO Bulk Caps, R2 Shunt + Kelvin
add_box(15.24, 15.24, 241.30, 129.54, "1. USB-C 20V/5A INPUT, VBUS FET & VIO CURRENT SENSE")

# J1 USB-C (mirror y so pins A1B12..B1A12 face RIGHT towards Q1!)
place("TYPE-C-31-M-12", "J1", "TYPE-C-31-M-12", 40.64, 63.50, rot=0, mirror="y",
      lcsc="C165948", mpn="TYPE-C-31-M-12", ref_off=(0, -17.78), val_off=(0, 17.78))

# Wire J1 VBUS (A4B9, B4A9) -> VBUS rail
vbus_bus_x = 58.42
vbus_rail_y = 33.02
add_ortho(P("J1", "A4B9"), (vbus_bus_x, vbus_rail_y), mid_x=vbus_bus_x)
add_ortho(P("J1", "B4A9"), (vbus_bus_x, P("J1", "B4A9")[1]))
add_wire((vbus_bus_x, P("J1", "B4A9")[1]), (vbus_bus_x, vbus_rail_y))
add_junc((vbus_bus_x, P("J1", "A4B9")[1]))

# J1 GND + Shell (A1B12, B1A12, 1, 2, 3, 4) -> GND
gnd_left_x = 22.86
for sh in ("1", "2", "3", "4"):
    pt = P("J1", sh)
    add_wire(pt, (gnd_left_x, pt[1]))
    if sh != "4":
        add_junc((gnd_left_x, pt[1]))
add_wire((gnd_left_x, P("J1", "4")[1]), (gnd_left_x, 86.36))
add_gnd((gnd_left_x, 86.36))
add_pwr_flag((gnd_left_x, 86.36))
add_junc((gnd_left_x, 86.36))

# J1 A1B12 and B1A12 GND
add_wire(P("J1", "A1B12"), (53.34, P("J1", "A1B12")[1]))
add_wire((53.34, P("J1", "A1B12")[1]), (53.34, 43.18))
add_gnd((53.34, 43.18))
add_wire(P("J1", "B1A12"), (53.34, P("J1", "B1A12")[1]))
add_wire((53.34, P("J1", "B1A12")[1]), (53.34, 83.82))
add_gnd((53.34, 83.82))

# J1 CC1/CC2/DP/DN/SBU
add_nc(P("J1", "B8"))
add_nc(P("J1", "A8"))
add_wire(P("J1", "A5"), (66.04, P("J1", "A5")[1]))
add_label("CC1", (66.04, P("J1", "A5")[1]))
add_wire(P("J1", "B5"), (66.04, P("J1", "B5")[1]))
add_label("CC2", (66.04, P("J1", "B5")[1]))
# DP1 (A6) + DP2 (B6) tied -> DPC
dp_x = 63.50
add_wire(P("J1", "A6"), (dp_x, P("J1", "A6")[1]))
add_wire(P("J1", "B6"), (dp_x, P("J1", "B6")[1]))
add_wire((dp_x, P("J1", "A6")[1]), (dp_x, P("J1", "B6")[1]))
add_wire((dp_x, P("J1", "A6")[1]), (71.12, P("J1", "A6")[1]))
add_junc((dp_x, P("J1", "A6")[1]))
add_label("DPC", (71.12, P("J1", "A6")[1]))
# DN1 (A7) + DN2 (B7) tied -> DMC
dn_x = 60.96
add_wire(P("J1", "B7"), (dn_x, P("J1", "B7")[1]))
add_wire(P("J1", "A7"), (dn_x, P("J1", "A7")[1]))
add_wire((dn_x, P("J1", "B7")[1]), (dn_x, P("J1", "A7")[1]))
add_wire((dn_x, P("J1", "B7")[1]), (71.12, P("J1", "B7")[1]))
add_junc((dn_x, P("J1", "B7")[1]))
add_label("DMC", (71.12, P("J1", "B7")[1]))

# D5 SMBJ24CA, R10 10k, C3 100nF vertically from VBUS rail to GND
place("SMBJ24CA_C440290", "D5", "SMBJ24CA", 78.74, 48.26, rot=90,
      lcsc="C440290", mpn="SMBJ24CA", ref_off=(-3.81, -1.27), val_off=(3.81, -1.27))
place("0603WAF1002T5E", "R10", "10k", 93.98, 48.26, rot=90,
      lcsc="C25804", mpn="0603WAF1002T5E", ref_off=(-3.81, -1.27), val_off=(2.54, -1.27))
place("CC0603KRX7R9BB104", "C3", "100nF 50V", 109.22, 48.26, rot=90,
      lcsc="C14663", mpn="CC0603KRX7R9BB104", ref_off=(-3.81, -1.27), val_off=(2.54, -1.27))

# VBUS horizontal rail across D5, R10, C3 -> Q1 Source
for ref in ("D5", "R10", "C3"):
    p_top = P(ref, "2")
    p_bot = P(ref, "1")
    add_wire((p_top[0], vbus_rail_y), p_top)
    add_junc((p_top[0], vbus_rail_y))
    add_wire(p_bot, (p_bot[0], 58.42))
    add_gnd((p_bot[0], 58.42))

# Q1 ASDM30N55E rotated 270 deg (no mirror):
# S (py=-5.08) -> rx = -5.08 (LEFT!), D (py=+5.08) -> rx = +5.08 (RIGHT!), G (px=-8.89, py=0) -> ry = +8.89 -> wy = sy - 8.89 (UP)
# Wait: with rot=270, mirror="x": ry -> -ry so wy = sy + 8.89 (DOWN!), while rx stays S LEFT and D RIGHT!
place("ASDM30N55E", "Q1", "ASDM30N55E-R", 129.54, 33.02, rot=270, mirror="x",
      lcsc="C2758221", mpn="ASDM30N55E-R", ref_off=(0, -10.16), val_off=(0, -7.62))

# Connect VBUS rail to Q1 Source pins (1,2,3)
q1_s_x = P("Q1", "1")[0] - 2.54
s_ys = [P("Q1", sp)[1] for sp in ("1", "2", "3")]
add_wire((vbus_bus_x, vbus_rail_y), (q1_s_x, vbus_rail_y))
add_label("VBUS", (86.36, vbus_rail_y))
for sp in ("1", "2", "3"):
    pt = P("Q1", sp)
    add_wire((q1_s_x, pt[1]), pt)
add_wire((q1_s_x, min(s_ys + [vbus_rail_y])), (q1_s_x, max(s_ys + [vbus_rail_y])))
for yv in set(s_ys + [vbus_rail_y]):
    if yv not in (min(s_ys + [vbus_rail_y]), max(s_ys + [vbus_rail_y])):
        add_junc((q1_s_x, yv))

# Q1 Gate -> VBUSG
add_wire(P("Q1", "4"), (P("Q1", "4")[0], P("Q1", "4")[1] + 5.08))
add_label("VBUSG", (P("Q1", "4")[0], P("Q1", "4")[1] + 5.08))

# Q1 Drain pins (5,6,7,8,9) -> VIO rail
q1_d_x = P("Q1", "5")[0] + 2.54
d_ys = [P("Q1", dp)[1] for dp in ("5", "6", "7", "8", "9")]
for dp in ("5", "6", "7", "8", "9"):
    pt = P("Q1", dp)
    add_wire(pt, (q1_d_x, pt[1]))
add_wire((q1_d_x, min(d_ys + [vbus_rail_y])), (q1_d_x, max(d_ys + [vbus_rail_y])))
for yv in set(d_ys + [vbus_rail_y]):
    if yv not in (min(d_ys + [vbus_rail_y]), max(d_ys + [vbus_rail_y])):
        add_junc((q1_d_x, yv))

# VIO bulk capacitors: C4, C5, C6, C7 (4x 10uF 50V 1206) + C12 (1uF 50V 0603)
vio_caps = [
    ("C4", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 147.32),
    ("C5", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 157.48),
    ("C6", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 167.64),
    ("C7", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 177.80),
    ("C12", "CC0603KRX7R9BB104", "1uF 50V", "C15849", "CL10A105KB8NNNC", 187.96),
]
for ref, symn, val, lcsc, mpn, cx in vio_caps:
    place(symn, ref, val, cx, 48.26, rot=90, lcsc=lcsc, mpn=mpn, ref_off=(-2.54, -1.27), val_off=(2.54, -1.27))
    add_wire((cx, vbus_rail_y), P(ref, "2"))
    add_junc((cx, vbus_rail_y))
    add_wire(P(ref, "1"), (cx, 58.42))
    add_gnd((cx, 58.42))

# R2 5mOhm shunt (VIO -> VIO_P)
place("RLM12FTCMR005", "R2", "5mR 1% 1W", 208.28, vbus_rail_y, rot=0,
      lcsc="C316225", mpn="RLM12FTCMR005", ref_off=(0, -3.81), val_off=(0, -6.35))
add_wire((q1_d_x, vbus_rail_y), P("R2", "1"))
add_label("VIO", (162.56, vbus_rail_y))

# R2 right side -> VIO_P
add_wire(P("R2", "2"), (226.06, vbus_rail_y))
add_label("VIO_P", (226.06, vbus_rail_y))

# Kelvin sense for R2: CSP1 is electrically VIO (routed as Kelvin trace from R2 pin 1 on PCB),
# R1 (51R) from right pad to CSN1, C1 (470nF) across VIO(CSP1) and CSN1
place("0603WAF1002T5E", "R1", "51R 1%", 218.44, 53.34, rot=90,
      lcsc="C23197", mpn="0603WAF510JT5E", ref_off=(-2.54, 0), val_off=(2.54, 0))
place("CC0603KRX7R9BB104", "C1", "470nF 25V", 208.28, 66.04, rot=0,
      lcsc="C1623", mpn="CL10B474KA8NNNC", ref_off=(0, -2.54), val_off=(0, 3.81))

# Wire VIO (CSP1) from R2 pin 1 down to C1 pin 1
add_wire((P("R2", "1")[0], vbus_rail_y), (P("R2", "1")[0], 66.04))
add_junc((P("R2", "1")[0], vbus_rail_y))
add_wire((P("R2", "1")[0], 66.04), P("C1", "1"))

# Wire CSN1 via R1
add_wire((P("R2", "2")[0], vbus_rail_y), (P("R1", "2")[0], vbus_rail_y))
add_junc((P("R2", "2")[0], vbus_rail_y))
add_wire((P("R1", "2")[0], vbus_rail_y), P("R1", "2"))
add_wire(P("R1", "1"), (P("R1", "1")[0], 66.04))
add_wire(P("C1", "2"), (P("R1", "1")[0], 66.04))
add_junc((P("R1", "1")[0], 66.04))
add_wire((P("R1", "1")[0], 66.04), (P("R1", "1")[0], 78.74))
add_label("CSN1", (P("R1", "1")[0], 78.74))

# ==============================================================================
# Zone 2 (Center): IP2369 Main SoC, L1 4.7uH Power Inductor, Bootstrap & LDO Caps
# ==============================================================================
add_box(15.24, 134.62, 241.30, 396.24, "2. IP2369 45W BIDIRECTIONAL BUCK-BOOST SOC & POWER STAGE")

place("IP2369", "U1", "IP2369", 121.92, 261.62, rot=0,
      lcsc="C9900094066", mpn="IP2369", ref_off=(0, -48.26), val_off=(0, 48.26))

# Left-side pins of U1 (Pins 1..33): group neatly by function with orthogonal bus lines!
# Pins 1,2 = VIO_P
add_wire(P("U1", "1"), (91.44, P("U1", "1")[1]))
add_wire(P("U1", "2"), (96.52, P("U1", "2")[1]))
add_wire((96.52, P("U1", "2")[1]), (96.52, P("U1", "1")[1]))
add_junc((96.52, P("U1", "1")[1]))
add_label("VIO_P", (91.44, P("U1", "1")[1]), justify="right")

# Pins 3,4,5,8,9 = GND
gnd_u1_x = 99.06
for gp in ("3", "4", "5", "8", "9"):
    pt = P("U1", gp)
    add_wire(pt, (gnd_u1_x, pt[1]))
add_wire((gnd_u1_x, P("U1", "3")[1]), (gnd_u1_x, P("U1", "5")[1]))
add_junc((gnd_u1_x, P("U1", "4")[1]))
add_wire((gnd_u1_x, P("U1", "5")[1]), (93.98, P("U1", "5")[1]))
add_gnd((93.98, P("U1", "5")[1]))
add_wire((gnd_u1_x, P("U1", "8")[1]), (gnd_u1_x, P("U1", "9")[1]))
add_wire((gnd_u1_x, P("U1", "9")[1]), (93.98, P("U1", "9")[1]))
add_gnd((93.98, P("U1", "9")[1]))

# Pins 6,7 = LX1 -> connect to L1 Pin 1!
# Pins 10,11,20 = LX2 -> connect to L1 Pin 2!
# Place L1 right to the left of U1 pins 6..12!
place("MDA1050-4R7M", "L1", "4.7uH 15A", 53.34, 241.30, rot=90,
      lcsc="C2847561", mpn="MDA1050-4R7M", ref_off=(-5.08, -2.54), val_off=(-5.08, 2.54))

# L1 Pin 2 is top (y = 241.30 - 5.08 = 236.22), Pin 1 is bottom (y = 241.30 + 5.08 = 246.38)
lx1_y = P("U1", "6")[1]
add_wire(P("U1", "6"), (78.74, lx1_y))
add_wire(P("U1", "7"), (91.44, P("U1", "7")[1]))
add_wire((91.44, P("U1", "7")[1]), (91.44, lx1_y))
add_junc((91.44, lx1_y))
add_ortho((78.74, lx1_y), P("L1", "2"), mid_x=78.74)
add_label("LX1", (68.58, P("L1", "2")[1]))

lx2_y = P("U1", "10")[1]
add_wire(P("U1", "10"), (78.74, lx2_y))
add_wire(P("U1", "11"), (91.44, P("U1", "11")[1]))
add_wire((91.44, P("U1", "11")[1]), (91.44, lx2_y))
add_junc((91.44, lx2_y))
add_ortho((78.74, lx2_y), P("L1", "1"), mid_x=78.74)
add_label("LX2", (68.58, P("L1", "1")[1]))

# Pin 20 = LX2
add_wire(P("U1", "20"), (86.36, P("U1", "20")[1]))
add_label("LX2", (86.36, P("U1", "20")[1]), justify="right")

# Bootstrap caps C16 (BST1-LX1) and C17 (BST2-LX2)
place("CC0603KRX7R9BB104", "C17", "100nF 50V", 68.58, 251.46, rot=0,
      lcsc="C14663", mpn="CC0603KRX7R9BB104", ref_off=(0, 2.54), val_off=(0, 5.08))
add_ortho(P("U1", "12"), P("C17", "2"), mid_x=81.28)
add_ortho(P("C17", "1"), (53.34, P("L1", "1")[1]), mid_x=53.34)
add_junc((53.34, P("L1", "1")[1]))

# Pin 13,14,15,16(PCON),19 = BAT_P
batp_x = 96.52
for bp in ("13", "14", "15", "16"):
    pt = P("U1", bp)
    add_wire(pt, (batp_x, pt[1]))
add_wire((batp_x, P("U1", "13")[1]), (batp_x, P("U1", "16")[1]))
add_junc((batp_x, P("U1", "14")[1]))
add_junc((batp_x, P("U1", "15")[1]))
add_wire((batp_x, P("U1", "13")[1]), (86.36, P("U1", "13")[1]))
add_label("BAT_P", (86.36, P("U1", "13")[1]), justify="right")
add_wire(P("U1", "19"), (86.36, P("U1", "19")[1]))
add_label("BAT_P", (86.36, P("U1", "19")[1]), justify="right")

# Pin 17 CSN2, Pin 18 CSP2 (-> BAT Kelvin), Pin 21 BAT
for pn, lbl in [("17", "CSN2"), ("18", "BAT"), ("21", "BAT")]:
    pt = P("U1", pn)
    add_wire(pt, (86.36, pt[1]))
    add_label(lbl, (86.36, pt[1]), justify="right")

# Pin 22 AGND -> GND
add_wire(P("U1", "22"), (96.52, P("U1", "22")[1]))
add_gnd((96.52, P("U1", "22")[1]))

# Pin 23 VCC5V -> C25 2.2uF 16V to GND; Pin 24 VCCIO -> C26 2.2uF 16V to GND + label VCCIO
place("CC0603KRX7R9BB104", "C25", "2.2uF 16V", 63.50, 276.86, rot=0,
      lcsc="C23630", mpn="CL10A225KO8NNNC", ref_off=(0, -2.54), val_off=(0, -5.08))
place("CC0603KRX7R9BB104", "C26", "2.2uF 16V", 63.50, 281.94, rot=0,
      lcsc="C23630", mpn="CL10A225KO8NNNC", ref_off=(0, 2.54), val_off=(0, 5.08))
add_ortho(P("U1", "23"), P("C25", "2"), mid_x=78.74)
add_wire(P("C25", "1"), (50.80, P("C25", "1")[1]))
add_wire(P("C26", "1"), (50.80, P("C26", "1")[1]))
add_wire((50.80, P("C25", "1")[1]), (50.80, P("C26", "1")[1]))
add_junc((50.80, P("C26", "1")[1]))
add_wire((50.80, P("C26", "1")[1]), (50.80, 287.02))
add_gnd((50.80, 287.02))
add_ortho(P("U1", "24"), P("C26", "2"), mid_x=78.74)
add_label("VCCIO", (83.82, P("U1", "24")[1]), justify="right")

# Pins 25..33: LED3, BAT_NUM, I2C_SCL, VSET, I2C_SDA, I2C_INT, PSET, NTC, EN
left_sig = [
    ("25", "LED3"), ("26", "BAT_NUM"), ("27", "I2C_SCL"),
    ("28", "VSET"), ("29", "I2C_SDA"), ("30", "I2C_INT"),
    ("31", "PSET"), ("32", "NTC"), ("33", "EN")
]
for pn, lbl in left_sig:
    pt = P("U1", pn)
    add_wire(pt, (86.36, pt[1]))
    add_label(lbl, (86.36, pt[1]), justify="right")

# Right-side pins of U1 (Pins 34..65)
right_sig = [
    ("34", "CC2"), ("35", "DPC"), ("36", "DMC"), ("37", "CC1"),
    ("43", "LED1"), ("44", "LED2"),
    ("48", "VBUS"), ("49", "VBUSG"),
    ("50", "VIO"), ("51", "VIO"),
    ("52", "VIO"), ("53", "CSN1"),
    ("55", "VIO_P"), ("56", "LX1"), ("57", "VIO_P"),
    ("61", "VIO_P"), ("62", "LX1"), ("63", "LX2"), ("64", "BAT_P")
]
for pn, lbl in right_sig:
    pt = P("U1", pn)
    add_wire(pt, (157.48, pt[1]))
    add_label(lbl, (157.48, pt[1]))

# Pin 54 AGND & Pin 65 GND -> GND
for gp in ("54", "65"):
    pt = P("U1", gp)
    add_wire(pt, (152.40, pt[1]))
    add_gnd((152.40, pt[1]))

# Pin 60 BST1 -> C16 100nF to LX1
place("CC0603KRX7R9BB104", "C16", "100nF 50V", 172.72, P("U1", "60")[1], rot=0,
      lcsc="C14663", mpn="CC0603KRX7R9BB104", ref_off=(0, -2.54), val_off=(0, 3.81))
add_wire(P("U1", "60"), P("C16", "1"))
add_wire(P("C16", "2"), (187.96, P("C16", "2")[1]))
add_label("LX1", (187.96, P("C16", "2")[1]))

# Unused pins -> No Connect (38, 39, 40, 41, 42, 45, 46, 47, 58, 59)
for nc_pin in ("38", "39", "40", "41", "42", "45", "46", "47", "58", "59"):
    add_nc(P("U1", nc_pin))

# ==============================================================================
# Zone 3 (Top-Right): BAT Current Sense, Bulk Caps & Heavy Battery Pads
# ==============================================================================
add_box(248.92, 15.24, 576.58, 129.54, "3. BATTERY CURRENT SENSE (R4), BULK CAPS & POWER TERMINALS (B+/B-)")

bat_rail_y = 38.10
place("RLM12FTCMR005", "R4", "5mR 1% 1W", 287.02, bat_rail_y, rot=0,
      lcsc="C316225", mpn="RLM12FTCMR005", ref_off=(0, -3.81), val_off=(0, -6.35))
add_wire((264.16, bat_rail_y), P("R4", "1"))
add_label("BAT_P", (264.16, bat_rail_y))

# Kelvin sense for R4: R3 (10R) from BAT_P (left pad) to CSN2; CSP2 is BAT (right pad Kelvin); C2 (1uF 50V) across CSN2-BAT
place("0603WAF1002T5E", "R3", "10R 1%", 274.32, 58.42, rot=90,
      lcsc="C22859", mpn="0603WAF100JT5E", ref_off=(-3.81, 0), val_off=(2.54, 0))
place("CC0603KRX7R9BB104", "C2", "1uF 50V", 287.02, 71.12, rot=0,
      lcsc="C15849", mpn="CL10A105KB8NNNC", ref_off=(0, -2.54), val_off=(0, 3.81))

add_wire((P("R4", "1")[0], bat_rail_y), (P("R3", "2")[0], bat_rail_y))
add_junc((P("R4", "1")[0], bat_rail_y))
add_wire((P("R3", "2")[0], bat_rail_y), P("R3", "2"))
add_wire(P("R3", "1"), (P("R3", "1")[0], 71.12))
add_wire((P("R3", "1")[0], 71.12), P("C2", "1"))
add_junc((P("R3", "1")[0], 71.12))
add_wire((P("R3", "1")[0], 71.12), (P("R3", "1")[0], 83.82))
add_label("CSN2", (P("R3", "1")[0], 83.82))

add_wire((P("R4", "2")[0], bat_rail_y), (P("R4", "2")[0], 71.12))
add_junc((P("R4", "2")[0], bat_rail_y))
add_wire((P("R4", "2")[0], 71.12), P("C2", "2"))

# BAT Bulk Capacitors: C8, C9, C10, C11, C14 (5x 10uF 50V 1206) + C13 (1uF 50V 0603)
bat_caps = [
    ("C8", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 322.58),
    ("C9", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 335.28),
    ("C10", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 347.98),
    ("C11", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 360.68),
    ("C14", "CL31A106KBHNNNE", "10uF 50V", "C13585", "CL31A106KBHNNNE", 373.38),
    ("C13", "CC0603KRX7R9BB104", "1uF 50V", "C15849", "CL10A105KB8NNNC", 386.08),
]
for ref, symn, val, lcsc, mpn, cx in bat_caps:
    place(symn, ref, val, cx, 53.34, rot=90, lcsc=lcsc, mpn=mpn, ref_off=(-2.54, -1.27), val_off=(2.54, -1.27))
    add_wire((cx, bat_rail_y), P(ref, "2"))
    add_junc((cx, bat_rail_y))
    add_wire(P(ref, "1"), (cx, 66.04))
    add_gnd((cx, 66.04))

# Heavy Battery Solder Pads P1 (B+) and P2 (B-)
place("Pad_1P", "P1", "B+", 416.56, bat_rail_y, rot=0, fp="ip2369_parts:Pad_Power_3.0x4.5mm", in_bom=False, ref_off=(0, -3.81), val_off=(3.81, 0))
place("Pad_1P", "P2", "B-", 416.56, 66.04, rot=0, fp="ip2369_parts:Pad_Power_3.0x4.5mm", in_bom=False, ref_off=(0, -3.81), val_off=(3.81, 0))
add_wire(P("R4", "2"), P("P1", "1"))
add_label("BAT", (309.88, bat_rail_y))
add_wire(P("P2", "1"), (406.40, 66.04))
add_gnd((406.40, 66.04))

# ==============================================================================
# Zone 4 (Middle-Right): 8-Pos One-Hot DIP Switch (BAT_NUM + VSET) & Fixed PSET=45W
# ==============================================================================
add_box(248.92, 134.62, 436.88, 287.02, "4. ONE-HOT 8-POS DIP SWITCH (CELLS 2S-6S & VSET) + 45W PSET")

place("1.27-8PTPPT", "SW1", "1.27-8P TPPT", 289.56, 200.66, rot=0,
      lcsc="C6386921", mpn="1.27-8P TPPT", ref_off=(0, -13.97), val_off=(0, 13.97))

# Tie Pins 1..5 -> BAT_NUM
batnum_x = 271.78
for pn in ("1", "2", "3", "4", "5"):
    pt = P("SW1", pn)
    add_wire(pt, (batnum_x, pt[1]))
add_wire((batnum_x, P("SW1", "1")[1]), (batnum_x, P("SW1", "5")[1]))
for pn in ("2", "3", "4"):
    add_junc((batnum_x, P("SW1", pn)[1]))
add_wire((batnum_x, P("SW1", "1")[1]), (259.08, P("SW1", "1")[1]))
add_label("BAT_NUM", (259.08, P("SW1", "1")[1]), justify="right")

# Tie Pins 6..8 -> VSET
vset_x = 271.78
for pn in ("6", "7", "8"):
    pt = P("SW1", pn)
    add_wire(pt, (vset_x, pt[1]))
add_wire((vset_x, P("SW1", "6")[1]), (vset_x, P("SW1", "8")[1]))
add_junc((vset_x, P("SW1", "7")[1]))
add_wire((vset_x, P("SW1", "8")[1]), (259.08, P("SW1", "8")[1]))
add_label("VSET", (259.08, P("SW1", "8")[1]), justify="right")

# 8 precision 1% config resistors on pins 16..9 -> GND rail
dip_res = [
    ("16", "R16", "3.6k 1%", "C22980", "0603WAF3601T5E", "SW1-1: 2S"),
    ("15", "R17", "6.2k 1%", "C4260",  "0603WAF6201T5E", "SW1-2: 3S"),
    ("14", "R18", "9.1k 1%", "C23260", "0603WAF9101T5E", "SW1-3: 4S"),
    ("13", "R19", "13k 1%",  "C22797", "0603WAF1302T5E", "SW1-4: 5S"),
    ("12", "R20", "18k 1%",  "C25810", "0603WAF1802T5E", "SW1-5: 6S"),
    ("11", "R21", "3.6k 1%", "C22980", "0603WAF3601T5E", "SW1-6: 3.65V LiFePO4"),
    ("10", "R22", "9.1k 1%", "C23260", "0603WAF9101T5E", "SW1-7: 4.20V Li-ion"),
    ("9",  "R23", "18k 1%",  "C25810", "0603WAF1802T5E", "SW1-8: 4.35V HV"),
]
# Spread resistors vertically with 7.62 mm spacing so text never collides!
dip_gnd_x = 368.30
first_ry = 157.48
for idx, (sw_pin, rref, rval, rlcsc, rmpn, note) in enumerate(dip_res):
    ry = first_ry + idx * 10.16
    rx = 345.44
    place("0603WAF1002T5E", rref, rval, rx, ry, rot=0, lcsc=rlcsc, mpn=rmpn, ref_off=(0, -2.54), val_off=(0, 2.54))
    # Route orthogonally from SW1 pin to R pin 1 using staggered x channels
    chan_x = 307.34 + idx * 2.54
    add_ortho(P("SW1", sw_pin), P(rref, "1"), mid_x=chan_x)
    add_wire(P(rref, "2"), (dip_gnd_x, ry))
    if idx > 0:
        add_junc((dip_gnd_x, ry))
    add_note(dip_gnd_x + 3.81, ry - 1.27, note, size=1.3)
add_wire((dip_gnd_x, first_ry), (dip_gnd_x, first_ry + 7 * 10.16 + 7.62))
add_gnd((dip_gnd_x, first_ry + 7 * 10.16 + 7.62))

# Fixed PSET = 18k 1% (45W)
place("0603WAF1002T5E", "R24", "18k 1%", 289.56, 264.16, rot=0,
      lcsc="C25810", mpn="0603WAF1802T5E", ref_off=(0, -2.54), val_off=(0, 3.81))
add_wire(P("R24", "1"), (269.24, 264.16))
add_label("PSET", (269.24, 264.16), justify="right")
add_wire(P("R24", "2"), (304.80, 264.16))
add_gnd((304.80, 264.16))
add_note(309.88, 262.89, "PSET=18k -> Fixed 45W (PD 5/9/12/15/20V)", size=1.3)

# ==============================================================================
# Zone 5 (Far-Right Middle): 4-LED Charlieplexed Matrix
# ==============================================================================
add_box(441.96, 134.62, 576.58, 287.02, "5. 4-LED BATTERY INDICATOR (CHARLIEPLEX)")

# R11, R12, R13 (100R) on LED1, LED2, LED3
led_r_ys = [("R11", "LED1", 165.10), ("R12", "LED2", 205.74), ("R13", "LED3", 246.38)]
for rref, lbl, ry in led_r_ys:
    place("0603WAF1002T5E", rref, "100R", 472.44, ry, rot=0,
          lcsc="C22775", mpn="0603WAF1000T5E", ref_off=(0, -2.54), val_off=(0, 3.81))
    add_wire((452.12, ry), P(rref, "1"))
    add_label(lbl, (452.12, ry), justify="right")

# Bus verticals: LED_L1 (x=495.30), LED_L2 (x=502.92), LED_L3 (x=548.64)
l1_x, l2_x, l3_x = 495.30, 502.92, 548.64
add_wire(P("R11", "2"), (l1_x, 165.10))
add_wire(P("R12", "2"), (l2_x, 205.74))
add_wire(P("R13", "2"), (l3_x, 246.38))

# D1 (A=L1, K=L3), D2 (A=L3, K=L1), D3 (A=L2, K=L3), D4 (A=L3, K=L2)
# Recall 0603Whitelight_C2290: Pin 2 (K) is at (-5.08, -1.27), Pin 1 (A) is at (+5.08, -1.27).
# With rot=180: Pin 1 (A) is LEFT (-5.08, +1.27), Pin 2 (K) is RIGHT (+5.08, +1.27).
# With rot=0:   Pin 2 (K) is LEFT (-5.08, +1.27), Pin 1 (A) is RIGHT (+5.08, +1.27).
place("0603Whitelight_C2290", "D1", "White LED", 525.78, 163.83, rot=180, lcsc="C2290", mpn="KT-0603W", ref_off=(0, -3.81), val_off=(0, 3.81))
place("0603Whitelight_C2290", "D2", "White LED", 525.78, 184.15, rot=0,   lcsc="C2290", mpn="KT-0603W", ref_off=(0, -3.81), val_off=(0, 3.81))
place("0603Whitelight_C2290", "D3", "White LED", 525.78, 204.47, rot=180, lcsc="C2290", mpn="KT-0603W", ref_off=(0, -3.81), val_off=(0, 3.81))
place("0603Whitelight_C2290", "D4", "White LED", 525.78, 224.79, rot=0,   lcsc="C2290", mpn="KT-0603W", ref_off=(0, -3.81), val_off=(0, 3.81))

# Connect D1 (A=1 -> L1, K=2 -> L3)
add_ortho((l1_x, 165.10), P("D1", "1"), mid_x=l1_x)
add_ortho(P("D1", "2"), (l3_x, P("D1", "2")[1]))
# Connect D2 (K=2 -> L1, A=1 -> L3)
add_wire((l1_x, P("D1", "1")[1]), (l1_x, P("D2", "2")[1]))
add_junc((l1_x, P("D1", "1")[1]))
add_wire((l1_x, P("D2", "2")[1]), P("D2", "2"))
add_wire(P("D2", "1"), (l3_x, P("D2", "1")[1]))
# Connect D3 (A=1 -> L2, K=2 -> L3)
add_ortho((l2_x, 205.74), P("D3", "1"), mid_x=l2_x)
add_wire(P("D3", "2"), (l3_x, P("D3", "2")[1]))
# Connect D4 (K=2 -> L2, A=1 -> L3)
add_wire((l2_x, P("D3", "1")[1]), (l2_x, P("D4", "2")[1]))
add_junc((l2_x, P("D3", "1")[1]))
add_wire((l2_x, P("D4", "2")[1]), P("D4", "2"))
add_wire(P("D4", "1"), (l3_x, P("D4", "1")[1]))
# Connect L3 vertical spine from D1 to R13
add_wire((l3_x, P("D1", "2")[1]), (l3_x, 246.38))
add_junc((l3_x, P("D2", "1")[1]))
add_junc((l3_x, P("D3", "2")[1]))
add_junc((l3_x, P("D4", "1")[1]))

# ==============================================================================
# Zone 6 (Bottom-Right Left): Dual NTC Interface + Default 10k Cuttable Jumper
# ==============================================================================
add_box(248.92, 292.10, 411.48, 396.24, "6. DUAL NTC INTERFACE (MX1.25-2P + PADS + DEFAULT 10k)")

ntc_y = 320.04
add_wire((259.08, ntc_y), (355.60, ntc_y))
add_label("NTC", (259.08, ntc_y))

# C22 100nF close to Pin 32
place("CC0603KRX7R9BB104", "C22", "100nF 50V", 279.40, 335.28, rot=90,
      lcsc="C14663", mpn="CC0603KRX7R9BB104", ref_off=(-3.81, 0), val_off=(2.54, 0))
add_wire((279.40, ntc_y), P("C22", "2"))
add_junc((279.40, ntc_y))
add_wire(P("C22", "1"), (279.40, 347.98))
add_gnd((279.40, 347.98))

# JP1 cuttable solder jumper -> R25 (10k 1% default NTC) -> GND
place("SolderJumper_2_Bridged", "JP1", "CUT_FOR_EXT_NTC", 304.80, 332.74, rot=90, in_bom=False,
      ref_off=(-3.81, 0), val_off=(3.81, 0))
place("0603WAF1002T5E", "R25", "10k 1%", 304.80, 353.06, rot=90,
      lcsc="C25804", mpn="0603WAF1002T5E", ref_off=(-3.81, 0), val_off=(2.54, 0))
add_wire((304.80, ntc_y), P("JP1", "2"))
add_junc((304.80, ntc_y))
add_wire(P("JP1", "1"), P("R25", "2"))
add_wire(P("R25", "1"), (304.80, 365.76))
add_gnd((304.80, 365.76))

# J2 MX1.25-2P right-angle connector
place("WAFER-MX1.25-2PWB", "J2", "MX1.25-2P", 373.38, 321.31, rot=0,
      lcsc="C3029359", mpn="WAFER-MX1.25-2PWB", ref_off=(0, -8.89), val_off=(0, 8.89))
add_ortho((355.60, ntc_y), P("J2", "1"), mid_x=355.60)
add_wire(P("J2", "2"), (355.60, P("J2", "2")[1]))
add_wire((355.60, P("J2", "2")[1]), (355.60, 332.74))
add_gnd((355.60, 332.74))
# Mechanical shield tabs 3 & 4 -> GND
add_wire(P("J2", "3"), (P("J2", "3")[0], P("J2", "3")[1] + 5.08))
add_gnd((P("J2", "3")[0], P("J2", "3")[1] + 5.08))
add_wire(P("J2", "4"), (P("J2", "4")[0], P("J2", "4")[1] - 5.08))
add_gnd((P("J2", "4")[0], P("J2", "4")[1] - 5.08))

# Secondary Edge Solder Pads TP1 (NTC) and TP2 (GND)
place("Pad_1P", "TP1", "NTC_PAD", 365.76, 353.06, rot=0, fp="ip2369_parts:Pad_Edge_1.5x2.2mm", in_bom=False, ref_off=(0, -2.54), val_off=(5.08, 0))
place("Pad_1P", "TP2", "NTC_GND", 365.76, 368.30, rot=0, fp="ip2369_parts:Pad_Edge_1.5x2.2mm", in_bom=False, ref_off=(0, -2.54), val_off=(5.08, 0))
add_wire((340.36, ntc_y), (340.36, 353.06))
add_junc((340.36, ntc_y))
add_wire((340.36, 353.06), P("TP1", "1"))
add_wire(P("TP2", "1"), (355.60, 368.30))
add_gnd((355.60, 368.30))
add_note(254.00, 381.00, "JP1 closed connects a fixed 10k resistor. No cell temperature sensing.\nCut JP1 trace to attach 10k B=3380 NTC via J2 or TP1/TP2.", size=1.3)

# ==============================================================================
# Zone 7 (Bottom-Right Right): EN Key Wakeup & I2C Breakout
# ==============================================================================
add_box(416.56, 292.10, 576.58, 374.65, "7. EN WAKEUP BUTTON & I2C DEBUG BREAKOUT")

# EN button: KEY_3V3 -> SW2 -> R34 (3.6k) -> EN -> R35 (10k) -> GND
place("HX3X4X2-2P-1.6NTACTILESWITCH", "SW2", "EN KEY", 447.04, 317.50, rot=0,
      lcsc="C49234124", mpn="HX 3x4x2-2P-1.6N", ref_off=(0, -3.81), val_off=(0, 5.08))
place("0603WAF1002T5E", "R34", "3.6k 1%", 474.98, 318.77, rot=0,
      lcsc="C22980", mpn="0603WAF3601T5E", ref_off=(0, -2.54), val_off=(0, 3.81))
place("0603WAF1002T5E", "R35", "10k 1%", 492.76, 335.28, rot=90,
      lcsc="C25804", mpn="0603WAF1002T5E", ref_off=(-3.81, 0), val_off=(2.54, 0))

add_wire((426.72, P("SW2", "1")[1]), P("SW2", "1"))
add_label("KEY_3V3", (426.72, P("SW2", "1")[1]))
add_wire(P("SW2", "2"), P("R34", "1"))
add_wire(P("R34", "2"), (500.38, P("R34", "2")[1]))
add_label("EN", (500.38, P("R34", "2")[1]))
add_wire((492.76, P("R34", "2")[1]), P("R35", "2"))
add_junc((492.76, P("R34", "2")[1]))
add_wire(P("R35", "1"), (492.76, 347.98))
add_gnd((492.76, 347.98))
add_note(421.64, 338.82, "U2 supplies 3.3 V to SW2.", size=1.25)
add_note(421.64, 342.63, "EN = 2.43 V nominal when pressed.", size=1.25)
place("TPS7B92033DBVR","U2","TPS7B92033DBVR",461.01,358.14,lcsc="C32353919",mpn="TPS7B92033DBVR",ref_off=(0,-10.16),val_off=(0,-7.62))
add_wire((424.18,355.60),P("U2","1"))
add_label("BAT",(424.18,355.60))
add_wire(P("U2","5"),(494.03,355.60))
add_label("KEY_3V3",(494.03,355.60))
for pin in ("2","3","4"):
    x,y=P("U2",pin)
    add_wire((x,y),(x,368.30))
    add_gnd((x,368.30))
for ref,x,val,code,mpn in [("C27",436.88,"1uF 50V","C15849","CL10A105KB8NNNC"),("C28",485.14,"2.2uF 16V","C23630","CL10A225KO8NNNC")]:
    place("CC0603KRX7R9BB104",ref,val,x,364.49,rot=90,lcsc=code,mpn=mpn,ref_off=(-3.81,0),val_off=(3.81,0))
    add_wire((x,355.60),P(ref,"2"))
    add_junc((x,355.60))
    add_wire(P(ref,"1"),(x,368.30))
    add_gnd((x,368.30))

# I2C Pull-ups (R32, R33 2.2k to VCCIO), INT Pull-down (R6 510k to GND), Test Pads TP3/TP4/TP5
place("0603WAF1002T5E", "R32", "2.2k", 533.40, 322.58, rot=90, lcsc="C4190", mpn="0603WAF2201T5E", ref_off=(-3.81, 0), val_off=(2.54, 0))
place("0603WAF1002T5E", "R33", "2.2k", 553.72, 322.58, rot=90, lcsc="C4190", mpn="0603WAF2201T5E", ref_off=(-3.81, 0), val_off=(2.54, 0))
add_wire(P("R32", "2"), (533.40, 309.88))
add_wire(P("R33", "2"), (553.72, 309.88))
add_wire((533.40, 309.88), (553.72, 309.88))
add_label("VCCIO", (538.48, 309.88))

place("Pad_1P", "TP3", "SCL", 535.94, 337.82, rot=0, fp="ip2369_parts:TestPoint_1.0mm", in_bom=False, ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
place("Pad_1P", "TP4", "SDA", 556.26, 337.82, rot=0, fp="ip2369_parts:TestPoint_1.0mm", in_bom=False, ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
add_wire(P("R32", "1"), P("TP3", "1"))
add_label("I2C_SCL", (520.70, 337.82))
add_wire((520.70, 337.82), P("TP3", "1"))
add_junc(P("TP3", "1"))

add_wire(P("R33", "1"), P("TP4", "1"))
add_label("I2C_SDA", (543.56, 337.82))
add_wire((543.56, 337.82), P("TP4", "1"))
add_junc(P("TP4", "1"))

place("0603WAF1002T5E", "R6", "510k", 533.40, 355.60, rot=90, lcsc="C23192", mpn="0603WAF5103T5E", ref_off=(-3.81, 0), val_off=(2.54, 0))
place("Pad_1P", "TP5", "INT", 551.18, 342.90, rot=0, fp="ip2369_parts:TestPoint_1.0mm", in_bom=False, ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
add_wire((520.70, 342.90), P("TP5", "1"))
add_label("I2C_INT", (520.70, 342.90))
add_wire((533.40, 342.90), P("R6", "2"))
add_junc((533.40, 342.90))
add_wire(P("R6", "1"), (533.40, 368.30))
add_gnd((533.40, 368.30))

# Assemble full schematic
used_syms = ["TPS7B92033DBVR",
    "IP2369", "TYPE-C-31-M-12", "1.27-8PTPPT", "WAFER-MX1.25-2PWB",
    "HX3X4X2-2P-1.6NTACTILESWITCH", "RLM12FTCMR005", "0603Whitelight_C2290",
    "MDA1050-4R7M", "ASDM30N55E", "SMBJ24CA_C440290", "CL31A106KBHNNNE",
    "0603WAF1002T5E", "CC0603KRX7R9BB104", "Pad_1P", "SolderJumper_2_Bridged"
]
lib_blocks = [serialize_lib_symbol(sym_map[n]) for n in used_syms]
lib_blocks.append(gnd_sym)
lib_blocks.append(pwr_flag_sym)

sch_content = f"""(kicad_sch
  (version 20231120)
  (generator "ip2369_gen")
  (generator_version "1.3")
  (uuid {q(root_uuid)})
  (paper "A2")
  (title_block
    (title "IP2369   /   45 W USB-C PD")
    (date "2026-12-23")
    (rev "V1.3")
    (company "Antigravity Hardware Design")
    (comment 1 "6L   /   TOP SMT   /   38.8 x 24.5 mm")
    (comment 2 "2S-6S   /   SW1 one per group   /   45 W setting")
  )
  (lib_symbols
{chr(10).join(lib_blocks)}
  )
{chr(10).join(boxes)}
{chr(10).join(texts)}
{chr(10).join(wires)}
{chr(10).join(junctions)}
{chr(10).join(labels)}
{chr(10).join(no_connects)}
{chr(10).join(symbols_sexpr)}
  (sheet_instances
    (path "/" (page "1"))
  )
)
"""

with open(sch_path, "w", encoding="utf-8") as f:
    f.write(sch_content)
print("Generated schematic:", sch_path, "size:", os.path.getsize(sch_path))
