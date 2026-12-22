"""Pictures of the timber build: each stage from three sides and in cutaway, and close views of joints (VTK,
off screen)."""
import os

import numpy as np

COLOURS = {
    "keel": (0.36, 0.22, 0.12), "deadwood": (0.45, 0.29, 0.16), "post": (0.40, 0.25, 0.13),
    "stem": (0.40, 0.25, 0.13), "transom plank": (0.70, 0.52, 0.32), "wing transom": (0.48, 0.31, 0.17),
    "floor": (0.62, 0.36, 0.20), "half floor": (0.62, 0.36, 0.20), "futtock": (0.72, 0.48, 0.28),
    "top": (0.78, 0.58, 0.36), "plank": (0.86, 0.72, 0.52), "garboard": (0.80, 0.64, 0.44),
    "wale": (0.30, 0.20, 0.12), "channel": (0.36, 0.24, 0.14), "keelson": (0.42, 0.27, 0.15), "step": (0.35, 0.22, 0.12), "ceiling": (0.60, 0.43, 0.25),
    "stringer": (0.55, 0.38, 0.22), "clamp": (0.52, 0.35, 0.20), "waterway": (0.50, 0.34, 0.20),
    "beam": (0.58, 0.40, 0.23), "knee": (0.48, 0.30, 0.16), "deck plank": (0.90, 0.80, 0.62),
    "coaming": (0.50, 0.33, 0.18), "partner": (0.47, 0.31, 0.17), "bulkhead": (0.80, 0.66, 0.46),
    "rail": (0.40, 0.26, 0.14), "rudder": (0.42, 0.28, 0.16), "spar": (0.74, 0.62, 0.42),
    "mast": (0.70, 0.56, 0.36), "yard": (0.74, 0.62, 0.42), "bitt": (0.42, 0.27, 0.15), "rope": (0.80, 0.72, 0.55),
    "iron": (0.16, 0.16, 0.18), "nest stave": (0.62, 0.45, 0.27), "nest rim": (0.36, 0.23, 0.13),
    "nest floor": (0.86, 0.75, 0.57), "nest frame": (0.45, 0.29, 0.16), "head": (0.80, 0.64, 0.44), "stair": (0.62, 0.44, 0.27),
    "port frame": (0.50, 0.33, 0.18), "port lid": (0.66, 0.48, 0.30), "gate": (0.66, 0.48, 0.30), "hatch cover": (0.74, 0.58, 0.38), "postario": (0.52, 0.34, 0.19), "hawse piece": (0.40, 0.26, 0.14), "block": (0.50, 0.33, 0.18), "cleat": (0.46, 0.30, 0.17), "cathead": (0.42, 0.27, 0.15), "sail": (0.93, 0.90, 0.80), "heart": (0.34, 0.22, 0.13), "stock": (0.46, 0.30, 0.17), "pump": (0.62, 0.47, 0.30), "baluster": (0.42, 0.25, 0.14), "capstan": (0.46, 0.30, 0.17), "gun bed": (0.50, 0.34, 0.20), "hearth box": (0.50, 0.33, 0.18), "brick": (0.62, 0.36, 0.27), "earth": (0.33, 0.26, 0.20), "ember": (0.92, 0.38, 0.12), "charred": (0.20, 0.15, 0.13), "firewood": (0.60, 0.45, 0.30), "cask": (0.58, 0.42, 0.26),
    "transom": (0.44, 0.28, 0.15), "fashion piece": (0.42, 0.27, 0.15), "stern timber": (0.62, 0.42, 0.25), "boomkin": (0.74, 0.62, 0.42), "leather": (0.28, 0.17, 0.10),
}


def colour(t):
    """A timber's colour: its material's if that has one, else its kind's."""
    return COLOURS.get(t.material) or COLOURS.get(t.kind, (0.7, 0.6, 0.5))


def _vtk():
    """The VTK classes used here, from their own modules (the `vtk` umbrella loads modules some installs lack)."""
    import types
    import vtkmodules.vtkRenderingOpenGL2  # noqa: F401  (the render window's backend)
    import vtkmodules.vtkRenderingFreeType  # noqa: F401  (text)
    from vtkmodules import vtkCommonCore, vtkCommonDataModel, vtkFiltersCore, vtkFiltersGeneral, vtkIOImage, \
        vtkRenderingCore, vtkFiltersExtraction  # noqa: F401
    ns = types.SimpleNamespace()
    for mod in (vtkCommonCore, vtkCommonDataModel, vtkFiltersCore, vtkFiltersGeneral, vtkIOImage, vtkRenderingCore):
        for k in dir(mod):
            if k.startswith("vtk"):
                setattr(ns, k[3:] if False else k, getattr(mod, k))
    return ns


def _polydata(vtk, V, F, rgb=None):
    from vtkmodules.util import numpy_support as ns
    pts = vtk.vtkPoints()
    pts.SetData(ns.numpy_to_vtk(np.ascontiguousarray(V, dtype=np.float64), deep=True))
    cells = np.hstack([np.full((len(F), 1), 3, np.int64), F.astype(np.int64)]).ravel()
    ca = vtk.vtkCellArray()
    ca.SetCells(len(F), ns.numpy_to_vtkIdTypeArray(cells, deep=True))
    pd = vtk.vtkPolyData()
    pd.SetPoints(pts)
    pd.SetPolys(ca)
    if rgb is not None:
        c = ns.numpy_to_vtk(np.ascontiguousarray(rgb, dtype=np.uint8), deep=True)
        c.SetName("rgb")
        pd.GetCellData().SetScalars(c)
    return pd


def scene(timbers, highlight=(), clip=None, mono=False):
    """One polydata of the timbers (each its own shade, kinds by colour); clip = (normal, origin) keeps one side."""
    vtk = _vtk()
    Vs, Fs, Cs = [], [], []
    n = 0
    rng = np.random.default_rng(7)
    for t in timbers:
        base = np.array(colour(t))
        if t.name in highlight:
            base = np.array([0.95, 0.25, 0.1])
        elif highlight:
            base = base * 0.45 + 0.5
        shade = base * (0.88 + 0.24 * rng.random())
        m = t.mesh
        Vs.append(m.V)
        Fs.append(m.F + n)
        Cs.append(np.tile(np.clip(shade * 255, 0, 255), (len(m.F), 1)))
        n += len(m.V)
    V, F, C = np.vstack(Vs), np.vstack(Fs), np.vstack(Cs)
    # the game's frame: x along the ship, y up, z to starboard -> VTK's x, z up for the camera
    P = np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1)
    pd = _polydata(vtk, P, F, C)
    nrm = vtk.vtkPolyDataNormals()
    nrm.SetInputData(pd)
    nrm.SetFeatureAngle(20)                            # under a spar's 22.5 degrees from side to side
    nrm.SplittingOn()
    nrm.ComputeCellNormalsOff()
    nrm.Update()
    out = nrm.GetOutput()
    if clip is not None:
        normal, origin = clip
        pl = vtk.vtkPlane()
        pl.SetNormal(normal[0], -normal[2], normal[1])
        pl.SetOrigin(origin[0], -origin[2], origin[1])
        cp = vtk.vtkClipPolyData()
        cp.SetInputData(out)
        cp.SetClipFunction(pl)
        cp.Update()
        out = cp.GetOutput()
    return out


def shoot(pd, path, view, size=(1600, 1000), focus=None, dist=None, ortho=False, title=None, edges=True):
    vtk = _vtk()
    mp = vtk.vtkPolyDataMapper()
    mp.SetInputData(pd)
    mp.SetScalarModeToUseCellData()
    mp.SetColorModeToDirectScalars()
    act = vtk.vtkActor()
    act.SetMapper(mp)
    pr = act.GetProperty()
    pr.SetAmbient(0.25)
    pr.SetDiffuse(0.8)
    pr.SetSpecular(0.05)
    if edges:
        fe = vtk.vtkFeatureEdges()
        fe.SetInputData(pd)
        fe.BoundaryEdgesOn()
        fe.FeatureEdgesOn()
        fe.SetFeatureAngle(25)
        fe.ManifoldEdgesOff()
        fe.NonManifoldEdgesOff()
        fe.ColoringOff()
        em = vtk.vtkPolyDataMapper()
        em.SetInputConnection(fe.GetOutputPort())
        ea = vtk.vtkActor()
        ea.SetMapper(em)
        ea.GetProperty().SetColor(0.12, 0.08, 0.05)
        ea.GetProperty().SetLineWidth(1.0)
        ea.GetProperty().SetOpacity(0.55)
    ren = vtk.vtkRenderer()
    ren.AddActor(act)
    if edges:
        ren.AddActor(ea)
    ren.SetBackground(0.93, 0.94, 0.96)
    ren.SetBackground2(0.80, 0.85, 0.90)
    ren.GradientBackgroundOn()
    from vtkmodules.vtkRenderingCore import vtkLightKit
    kit = vtkLightKit()
    kit.SetKeyLightIntensity(0.95)
    kit.AddLightsToRenderer(ren)
    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.AddRenderer(ren)
    win.SetSize(*size)
    cam = ren.GetActiveCamera()
    b = pd.GetBounds()
    c = np.array(focus) if focus is not None else np.array([(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2])
    if focus is not None:
        c = np.array([focus[0], -focus[2], focus[1]])
    az, el = view
    d = dist or 1.2 * max(b[1] - b[0], b[5] - b[4], 8)
    dirv = np.array([np.cos(np.radians(el)) * np.cos(np.radians(az)), np.cos(np.radians(el)) * np.sin(np.radians(az)),
                     np.sin(np.radians(el))])
    cam.SetFocalPoint(*c)
    cam.SetPosition(*(c + d * dirv))
    cam.SetViewUp(0, 0, 1)
    if ortho:
        cam.ParallelProjectionOn()
        cam.SetParallelScale(dist * 0.268 if dist else 0.5 * max((b[5] - b[4]) * 1.15, (b[1] - b[0]) * size[1] / size[0] * 1.05))
    else:
        cam.SetViewAngle(30)
    ren.ResetCameraClippingRange()
    if title:
        tx = vtk.vtkTextActor()
        tx.SetInput(title)
        tx.GetTextProperty().SetFontSize(26)
        tx.GetTextProperty().SetColor(0.1, 0.1, 0.12)
        tx.SetPosition(18, size[1] - 44)
        ren.AddActor2D(tx)
    win.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(win)
    w2i.Update()
    wr = vtk.vtkPNGWriter()
    wr.SetFileName(path)
    wr.SetInputConnection(w2i.GetOutputPort())
    wr.Write()
    win.Finalize()
    return path


VIEWS = {
    # azimuth from +x (bow) towards starboard is -y in the VTK frame
    "bow quarter": ((-55, 24), False),
    "stern quarter": ((-145, 22), False),
    "profile": ((-90, 0), True),
}


def stage_sheet(ship, stage, outdir, title):
    """Four pictures of the ship as it stands after a stage, and one sheet of them."""
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    ts = ship.by_stage(stage)
    new = {t.name for t in ts if t.stage == stage}
    pd = scene(ts)
    files = []
    for name, (view, ortho) in VIEWS.items():
        p = os.path.join(outdir, f"stage{stage:02d}-{name.replace(' ', '-')}.png")
        shoot(pd, p, view, ortho=ortho, title=f"{title} - {name}")
        files.append(p)
    cut = scene(ts, clip=((0, 0, -1), (0, 0, 0)))
    p = os.path.join(outdir, f"stage{stage:02d}-cutaway.png")
    shoot(cut, p, (-70, 28), title=f"{title} - cutaway (port half, from inboard)")
    files.append(p)
    ims = [Image.open(f) for f in files]
    w, h = ims[0].size
    grid = Image.new("RGB", (w * 2, h * 2), (255, 255, 255))
    for i, im in enumerate(ims):
        grid.paste(im, ((i % 2) * w, (i // 2) * h))
    grid = grid.resize((w, h))
    sp = os.path.join(outdir, f"stage{stage:02d}-sheet.png")
    grid.save(sp)
    return files, sp


def closeup(ship, where, names, path, title, radius=0.8, view=(-60, 30)):
    """The timbers near a point, the named ones picked out in red."""
    w = np.asarray(where, float)
    near = []
    for t in ship.timbers.values():
        b = t.mesh.bounds
        if np.all(b[0] - radius <= w) and np.all(w <= b[1] + radius):
            near.append(t)
    pd = scene(near, highlight=set(names))
    # cut away what is not near
    vtk = _vtk()
    box = vtk.vtkBox()
    c = np.array([w[0], -w[2], w[1]])
    box.SetBounds(c[0] - radius, c[0] + radius, c[1] - radius, c[1] + radius, c[2] - radius, c[2] + radius)
    cl = vtk.vtkClipPolyData()
    cl.SetInputData(pd)
    cl.SetClipFunction(box)
    cl.InsideOutOn()
    cl.Update()
    return shoot(cl.GetOutput(), path, view, size=(1000, 800), focus=w, dist=radius * 3.2, title=title)
