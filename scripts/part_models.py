"""Simplified mechanical models from component drawings. Dimensions in mm."""
from build123d import *
from pathlib import Path
import math
out=Path(__file__).resolve().parents[1]/"libs/ip2369_parts.3dshapes"
def plate(w,d,h,x,y,z,c,r=0):
    a=Box(w,d,h)
    if r:a=fillet(a.edges().filter_by(Axis.Z),radius=r)
    a=a.translate((x,y,z+h*.5))
    a.color=Color(c)
    return a
def label(t,x,y,z,size,c):
    a=extrude(Text(t,size,font="Arial",font_style=FontStyle.BOLD),amount=.012)
    a=a.translate((x,y,z))
    a.color=Color(c)
    return a
def save(name,items):
    model=Compound(children=items,label=name)
    assert export_step(model,out/(name+".step"))
    print(name,model.bounding_box())
silver='#C4C3BD'
white='#F8F6E7'
red='#AC3027'
parts=[plate(11.74,5.4,1.89,0,0,.15,red,.15)]
for i in range(8):
    x=1.27*(i-3.5)
    for side in (-1,1):
        parts.extend([plate(.4,.8,.15,x,side*3.775,0,silver),
                      plate(.4,.15,.83,x,side*3.45,.15,silver),
                      plate(.4,.70,.15,x,side*3.05,.83,silver)])
    parts.extend([plate(.73,2.68,.015,x,0,2.04,'#421E1D',.07),plate(.57,.92,.24,x,-.72,2.055,white,.05),
                  label(str(i+1),x,-2.0,2.04,.78,white)])
parts+=[label("ON", -4.3,2.0,2.04,.72,white)]
save("SW1_TPPT_8P",parts)
parts=[plate(10,10,4.57,0,0,.23,'#5c5b5a',.63),label("4R7",0,0,4.8,2.1,'#343432')]
for d in [-1,1]:
    parts.extend([plate(2,3,.23,d*4.5,0,0,silver,.08),plate(.5,3,3.9,d*5.25,0,.23,silver,.08)])
save("MDA1050_4R7M",parts)
parts=[plate(1.6,.8,.25,0,0,.03,white),plate(1.0,.80,.32,0,0,.28,'#F1CC48',.06),
       plate(.19,.16,.01,-.665,.29,.28,'#006630')]
for d in [-1,1]: parts.append(plate(.30,.8,.03,.65*d,0,0,silver))
save("KT0603W",parts)
