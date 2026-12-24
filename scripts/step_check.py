from pathlib import Path
import re,math
from OCP.STEPControl import STEPControl_Reader
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.gp import gp_Trsf,gp_Ax1,gp_Dir,gp_Pnt,gp_Vec
from OCP.TopLoc import TopLoc_Location
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID
def box(s):
 b=Bnd_Box()
 BRepBndLib.AddOptimal_s(s,b,False,False)
 return tuple(round(q,4) for q in b.Get())
def solids(sh):
 ex=TopExp_Explorer(sh,TopAbs_SOLID)
 while ex.More():
    yield ex.Current(); ex.Next()
def read(fn):
 s=STEPControl_Reader();s.ReadFile(str(fn));s.TransferRoots()
 return s.OneShape()

from OCP.TopAbs import TopAbs_COMPOUND
from OCP.TopoDS import TopoDS_Iterator
from OCP.BRepCheck import BRepCheck_Analyzer
s=read('production/ip2369_45w_charger.step')
print("Full assembly bounds",box(s),len(list(solids(s))),flush=True)
i=TopoDS_Iterator(s)
parts=[];other=[]
while i.More():
 o=i.Value()
 if list(solids(o)):
    b=box(o)
    print(b,flush=True)
    if b[5]>.15 and b[3]-b[0]<20: parts.append((o,b))
    else:other.append((o,b))
 i.Next()
print("Components",len(parts))
for j,(o,b) in enumerate(parts):
 for k,(o2,c) in enumerate(parts[:j]):
    if all(min(b[h+3],c[h+3])>max(b[h],c[h]) for h in range(3)):
        v=BRepAlgoAPI_Common(o,o2);v.Build();g=GProp_GProps();BRepGProp.VolumeProperties_s(v.Shape(),g)
        print("Common",b,c,g.Mass())
for obj,b in parts:
 if b[2]<1.50:
    for obj2,c in other:
        if c[0]==0 and c[3]==38.8:
            v=BRepAlgoAPI_Common(obj,obj2);v.Build();g=GProp_GProps();BRepGProp.VolumeProperties_s(v.Shape(),g)
            print('Board check',b,c,g.Mass(),[box(d) for d in solids(v.Shape())][:12])
