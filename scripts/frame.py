"""One-up standard SMT frame. Generated together with the product, same coordinates in CAD."""
import math,uuid
from pathlib import Path
def make_frame(proj,pcb,oldedge):
    root=Path(proj)
    stem='ip2369_45w_charger'
    name=stem+'_frame'
    marks=[(-13.75,-14.75),(52.55,-14.75),(-13.75,39.25),(52.55,33.25)]
    tools=[(-13.75,-20.9),(52.55,-20.9),(-13.75,45.4),(52.55,39.4)]
    bridges=[(5.4,0),(19.4,-.25),(8.97,24.5),(23.8,24.5)]
    holes=[(x,y,2) for x,y in tools]+[(x+i*.98,y,.60) for x,y in bridges for i in range(-2,3)]
    fp='''(footprint "Frame_NPTH" (version 20240108) (generator "frame") (layer "F.Cu")
      (attr board_only exclude_from_pos_files exclude_from_bom)
      (property "Reference" "MH1" (at 0 0 0) (layer "F.Fab") hide (effects (font (size 1 1) (thickness .15))))
      (property "Value" "Frame_NPTH" (at 0 -2 0) (layer "F.Fab") hide (effects (font (size 1 1) (thickness .15))))
'''
    for x,y,d in holes:
        fp+=f'(pad "" np_thru_hole circle (at {x:.3f} {y:.3f}) (size {d} {d}) (drill {d}) (layers "*.Cu" "*.Mask"))\n'
    fp+=')'
    (root/'libs/ip2369_parts.pretty/Frame_NPTH.kicad_mod').write_text(fp,encoding='utf8')
    items=[fp.replace('"Frame_NPTH" (version 20240108) (generator "frame") (layer "F.Cu")','"ip2369_parts:Frame_NPTH" (layer "F.Cu") (at 0 0)')]
    def coord(p):return '%.5f %.5f'%tuple(p)
    def draw(a,b,m=None):
        obj='line' if m is None else 'arc'
        mid=f'(mid {coord(m)}) ' if m is not None else ''
        items.append(f'(gr_{obj} (start {coord(a)}) {mid}(end {coord(b)}) (stroke (width .1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))')
    pt=[(-17.6,-24.75),(56.4,-24.75),(56.4,49.25),(-17.6,49.25),(-17.6,-24.75)]
    for a,b in zip(pt,pt[1:]):draw(a,b)
    # 3 mm router channel with semicircular ends. Product corner radius 1.0 mm.
    for y,sg,a,b in [(0,-1,5.4,19.4),(24.5,1,8.97,23.8)]:
        for c in (a,b):
            for sign in [-1,1]:
                u=c+sign*3.56
                draw((u,y),(u,y+sg*3),(u-1.5*sign,y+1.5*sg))
        draw((a+3.56,y),(b-3.56,y))
        draw((a+3.56,y+sg*3),(b-3.56,y+sg*3))
        for cx,dx,x in [(1,-1,a-3.56),(37.8,1,b+3.56)]:
            cy=y-sg
            for r in [1.0,4.0]:
                draw((x,cy+r*sg),(cx,cy+r*sg))
                draw((cx,cy+r*sg),(cx+r*dx,cy),(cx+r*dx/math.sqrt(2),cy+r*sg/math.sqrt(2)))
                if y==0:draw((cx+r*dx,1),(cx+r*dx,23.5))
    for x,y in marks:
        for face in ['F','B']:
            for layer,r in [('Cu',.45),('Mask',.95)]:
                items.append(f'(gr_circle (center {coord((x,y))}) (end {coord((x+r,y))}) (stroke (width .1) (type solid)) (fill solid) (layer "{face}.{layer}"))')
    for txt,y,h in [('IP2369    /    45 W    /    R1.3',-14,1.8),('6 L     +     TOP ASSEMBLY     +     1 UP',-9,1),('38.8 x 24.5 mm     /     REMOVE FRAME AFTER SMT',37,1.05),('SOLDER J1 SHIELD TABS    /    KEEP THERMAL PAD FLAT',41,0.85)]:
        items.append(f'(gr_text "{txt}" (at 19.4 {y}) (layer "F.SilkS") (effects (font (size {h} {h}) (thickness {h*.17:.3f}))))')
    assert oldedge in pcb
    pcb=pcb.replace(oldedge,'\n'.join(items)).replace('(aux_axis_origin 0 24.5)','(aux_axis_origin -17.6 49.25)')
    (root/(name+'.kicad_pcb')).write_text(pcb,encoding='utf8')
    for ext in ('.kicad_pro','.kicad_sch'):
        data=(root/(stem+ext)).read_text(encoding='utf8')
        (root/(name+ext)).write_text(data.replace(stem,name),encoding='utf8')
