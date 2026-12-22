"""One picture of a built ship, from anywhere, whole or cut open.

    python tools/shipwright/timber/look.py <ship.pkl> <out.png> <az> <el> <x> <y> <z> <distance> [options]

az 0 looks from ahead, 90 from starboard, 180 from astern; x, y, z on the grid is what it looks at. --clipz + cuts her
starboard half away, --clipx a,b keeps a length of her, --inc and --exc choose timbers by a regular expression, --at puts what moves at other values.
"""
import argparse
import os
import pickle
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from shipwright.timber import render                           # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ship")
    p.add_argument("out")
    for n in ("az", "el", "x", "y", "z", "dist"):
        p.add_argument(n, type=float)
    p.add_argument("--st", type=int, default=99, help="stages up to this one")
    for n in ("inc", "exc", "hl", "clipz", "clipx", "title"):
        p.add_argument("--" + n)
    p.add_argument("--ortho", action="store_true")
    p.add_argument("--at", help="motions at their values: wind=60,helm=20")
    a = p.parse_args()
    S, _ = pickle.load(open(a.ship, "rb"))
    for name, value in (q.split("=") for q in (a.at or "").split(",") if q):
        for n, V in next(m for m in S.motions if m.name == name).at(S, float(value)).items():
            S.timbers[n].mesh = type(S.timbers[n].mesh)(V, S.timbers[n].mesh.F)
    ts = [t for t in S.timbers.values() if t.stage <= a.st and (not a.inc or re.search(a.inc, t.name))
          and not (a.exc and re.search(a.exc, t.name))]
    lit = {t.name for t in ts if a.hl and re.search(a.hl, t.name)}
    pd = render.scene(ts, highlight=lit, clip=((0, 0, -1 if a.clipz == "-" else 1), (0, 0, 0)) if a.clipz else None)
    if a.clipx:
        vtk = render._vtk()
        x0, x1 = map(float, a.clipx.split(","))
        for n, x in ((1, x0), (-1, x1)):
            plane = vtk.vtkPlane()
            plane.SetNormal(n, 0, 0)
            plane.SetOrigin(x, 0, 0)
            cut = vtk.vtkClipPolyData()
            cut.SetInputData(pd)
            cut.SetClipFunction(plane)
            cut.Update()
            pd = cut.GetOutput()
    render.shoot(pd, a.out, (a.az, a.el), size=(1400, 1000), focus=(a.x, a.y, a.z), dist=a.dist, title=a.title or "", ortho=a.ortho)


if __name__ == "__main__":
    main()
