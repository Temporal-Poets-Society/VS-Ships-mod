"""Which faces can be seen at all: the ship is drawn from every place an eye can be at, each face in a colour of its own."""
import numpy as np

from ..render import _vtk

LOOKS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


class Seen:
    """`size` the pictures' edge in pixels; a face counts once `least` of its pixels were seen in all pictures together."""

    def __init__(self, quads, size=384, least=4):
        vtk = _vtk()
        from vtkmodules.util import numpy_support as ns
        self.ns, self.size, self.least, self.n = ns, size, least, len(quads)
        P = np.array([q.P for q in quads])
        pts = vtk.vtkPoints()
        pts.SetData(ns.numpy_to_vtk(P.reshape(-1, 3), deep=True))
        cells = np.column_stack([np.full(self.n, 4), np.arange(4 * self.n).reshape(-1, 4)]).ravel().astype(np.int64)
        ca = vtk.vtkCellArray()
        ca.SetCells(self.n, ns.numpy_to_vtkIdTypeArray(cells, deep=True))
        k = np.arange(1, self.n + 1)
        rgb = ns.numpy_to_vtk(np.stack([k & 255, k >> 8 & 255, k >> 16], 1).astype(np.uint8), deep=True)
        pd = vtk.vtkPolyData()
        pd.SetPoints(pts)
        pd.SetPolys(ca)
        pd.GetCellData().SetScalars(rgb)
        mp = vtk.vtkPolyDataMapper()
        mp.SetInputData(pd)
        mp.SetColorModeToDirectScalars()
        mp.SetScalarModeToUseCellData()
        act = vtk.vtkActor()
        act.SetMapper(mp)
        p = act.GetProperty()
        p.LightingOff()
        p.SetInterpolationToFlat()
        ren = vtk.vtkRenderer()
        ren.SetBackground(0, 0, 0)
        ren.AddActor(act)
        win = vtk.vtkRenderWindow()
        win.SetOffScreenRendering(1)
        win.SetMultiSamples(0)
        win.SetSize(size, size)
        win.AddRenderer(ren)
        self.keep, self.win, self.cam = (pd, act, ren), win, ren.GetActiveCamera()
        self.cam.SetViewAngle(90)
        self.cam.SetClippingRange(0.04, 80)
        self.vtk, self.hits = vtk, np.zeros(self.n + 1, np.int64)

    def look(self, eyes):
        a = self.vtk.vtkUnsignedCharArray()
        for e in eyes:
            for d in LOOKS:
                self.cam.SetPosition(*e)
                self.cam.SetFocalPoint(*(np.asarray(e) + d))
                self.cam.SetViewUp(*((0, 1, 0) if d[1] == 0 else (1, 0, 0)))
                self.win.Render()
                self.win.GetPixelData(0, 0, self.size - 1, self.size - 1, 0, a, 0)
                px = self.ns.vtk_to_numpy(a).astype(np.int64)
                k = px[:, 0] | px[:, 1] << 8 | px[:, 2] << 16
                self.hits += np.bincount(k, minlength=self.n + 1)[:self.n + 1]
        return self

    def mask(self):
        return self.hits[1:] >= self.least


def eyes(solid, near=1.0, far=3.0, hull=None):
    """Where one may look from: in and close to the ship every `near`, round her rigging every `far`."""
    air = solid.reached()
    lo, hi = solid.o, solid.o + np.array(solid.shape) * solid.V
    out = []
    for step, a, b in ((near, lo + 0.4, np.array([hi[0], hull + 2.2, hi[2]])), (far, lo - 5.0, hi + 6.0)):
        G = np.stack(np.meshgrid(*[np.arange(p, q, step) for p, q in zip(a, b)], indexing="ij"), -1).reshape(-1, 3)
        I = solid.at(G)
        inside = ((I >= 0) & (I < solid.shape)).all(1)
        free = ~inside
        free[inside] = air[tuple(I[inside].T)]
        out.append(G[free])
    return np.vstack(out)
