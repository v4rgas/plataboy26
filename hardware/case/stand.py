"""Display stand for the Plataboy 26, with and without its case. Exec after case.py (it uses the board constants).

  python stand.py --optimize      rerun the topology optimization and rewrite stand_topo.npz (about 3 minutes; needs scipy)
  stand()                         the stand as a build123d Part, in its print orientation (bed face at z = 0)
  seat_case, seat_bare            Locations that put the cased console / the bare board (board frame) into the stand

Frame: x across the stand (the console's width), y front to back (the user sits at -y), z up (print direction).
The 2D side profile lives in the (y, z) plane and is extruded along x over STAND_W.

Design decisions
- Pose. The console leans back at REST_DEG = 60 degrees from the desk, screen up, portrait. Its back lies on the rest
  plane and its bottom end on the ledge. Rest-plane coordinates: u up the rest from the ledge corner, n out of the rest.
- Two levels. The case stands on the ledge top (u = 0, n from 0 to SLOT_N0) against the rest. The bare board drops
  into a slot cut into that ledge, SLOT_N0 in front of the rest, so its CR2032 holder (5.6 mm proud on the back) hangs
  in the air: the only parts of the bare board that touch the stand are the bare PCB strip below the components
  (the bottom 6.5 mm of the back and 4.6 mm of the front are bare) and the PCB edge. In the slot the board leans back
  until its lower front edge meets the front wall (seat_bare, BARE_TILT): about 5 degrees more than the case.
- Topology optimization (topo_optimize). 2D SIMP (penalty 3) on the side profile in plane stress, thickness STAND_W,
  PLA E = 3.5 GPa. Supports: the bed face. Load cases (compliance sum, each normalised by its start value):
  the console and stand weight; a 5 N press normal to the face at the D-pad and at A/B; 5 N presses 25 degrees off
  normal; a 3 N push on the console top; the bare board's 5 N press as the couple it puts on the slot walls.
  Density filter radius TO_RMIN = 1.6 mm (minimum member size), Heaviside projection with beta doubling to 16, OC update.
  The Langelaar additive manufacturing filter (M. Langelaar, "An additive manufacturing filter for topology
  optimization of print-ready designs", Struct. Multidisc. Optim. 55 (2017) 871-883) runs on the projected field in
  the print direction (+z, bed at row 0): an element prints only if one of the three elements under it does, so the
  optimized profile has no overhang steeper than 45 degrees with square elements. The result is cached in
  stand_topo.npz (density field, history, the QR matrix); the geometry build only reads it.
- Geometry. The density field is contoured at 0.5 (marching squares), smoothed (Chaikin) and closed with splines;
  passive parts (rest, ledge, slot, base) are exact polygons unioned on top, and the console keep-out is cut exactly.
- Cell pocket. A spare CR2032 sits flush in the back of the base, behind the rest: the base is a flat deck there,
  POCKET_RIM thick, with a 45-degree chamfer toward the front, so nothing stands above it. Bore 20.3 mm; three crush
  ribs 0.15 mm into the cell edge hold it upside down (friction fit; the ribs absorb the print tolerance of the bore);
  a small fingernail notch dips below the cell to lift it out.
- Underside (bed face). The QR code (segno, https://santiaguito.cl/, version 2-M, quiet zone 4 modules) and the text
  "santiaguito.cl" are debossed UNDER_DEPTH = 0.6 mm (3 layers). Both read correctly from below. White PLA has no
  contrast, so a phone reads it from the shadows: light it from a low angle.
- Printing. Base on the bed, no supports: every downward face is 45 degrees or less from vertical, or a deboss
  ceiling (a bridge of a few mm on a whole layer). The top is cut to a whole 0.2 mm layer.
"""
import os, sys
from math import sin, cos, tan, radians, degrees, atan2, ceil, floor
import numpy as np
from build123d import *

_HERE = os.path.dirname(os.path.abspath(globals().get('__file__') or '/home/juan/devel/plataboy26/hardware/case/stand.py'))
TOPO_NPZ = os.path.join(_HERE, 'stand_topo.npz')

# ---- pose and cradle (rest-plane coordinates u, n; mm) ------------------------------------
REST_DEG = 60.0
_T = radians(REST_DEG)
U_DIR = np.array([cos(_T), sin(_T)])          # (y, z) up the rest, toward the back
N_DIR = np.array([-sin(_T), cos(_T)])         # (y, z) out of the rest, toward the user
LEDGE_Z = 9.0         # height of the ledge corner (u = 0, n = 0): low, so a press can't tip the stand back
STAND_W = 52.0        # across x: the case is 45 wide at its widest; the QR (48 mm with its quiet zone) sets the rest
T_REST = 3.0          # rest plate behind the console back
U_TOP = 42.0          # rest length: the case back is 60.7 long, its centre of mass sits at ~u = 30
U_LEDGE = -5.6        # ledge block bottom (slot depth + 1.6 floor)
SLOT_DEPTH = 4.0      # bare board in the slot; the front components start 4.6 mm above the board edge, the back ones 6.5
SLOT_N0 = 7.6         # slot back wall: the bare board's back face; its holder (5.61) then clears the rest plane
SLOT_W = 1.85         # 1.51 PCB (STEP) up to 1.76 (thick-board tolerance) + print shrink of a narrow slot
SLOT_N1 = SLOT_N0 + SLOT_W
N_FRONT = 11.5        # slot front wall front face (2.05 wall)
U_RELIEF = -1.0       # front wall top: the case's back taper starts at n = 9.9 and dips 0.46 below u = 0 by n = 11.5
T_PCB = 1.51          # board thickness in the STEP

# ---- base, plan and pocket ------------------------------------------------------------
Y_FRONT, Y_BACK = -18.0, 70.0   # the back edge sits behind the line of action of the highest press (see checks)
T_BASE = 2.4
BASE_R = 6.0          # plan corner radius
BED_CHAMFER = 0.4     # 45 degrees round the bed face: eats the elephant foot
LAYER = 0.2
POCKET_C = (0.0, 57.0)          # x, y of the CR2032 pocket centre
POCKET_R = 10.15      # bore: 20.0 cell + 0.3
POCKET_FLOOR = 2.0    # whole layer; 1.4 mm over the deboss ceiling under it
POCKET_RIM = 5.4      # 3.2 cell + 0.2 below the rim
DECK_Y0 = POCKET_C[1] - POCKET_R - 2.4   # front edge of the deck round the pocket (2.4 mm wall at the bore)
RIB_R, RIB_IN = 0.6, 0.3        # three half-round crush ribs, 0.3 into the bore: 0.15 interference on the cell edge
RIB_ANGLES = (0.0, 180.0, 270.0)  # the notch is at 90 degrees (+y, the back edge)
NOTCH_W, NOTCH_L, NOTCH_FLOOR = 6.0, 3.0, 1.4   # fingernail notch: 3 mm past the bore, 0.6 below the cell
Y_POCKET_ZONE = DECK_Y0 - (POCKET_RIM - T_BASE) - 1.0   # no structure behind this line above the base: finger room

# ---- topology optimization ----------------------------------------------------------------
TO_H = 0.5            # element size
TO_Z = 47.0           # domain height
TO_RMIN = 1.6         # filter radius = minimum member size
TO_VOLFRAC = 0.16     # of the design elements
TO_ITERS = 200

# ---- underside ----------------------------------------------------------------------------
URL = 'https://santiaguito.cl/'
UNDER_TEXT = 'santiaguito.cl'
UNDER_DEPTH = 0.6     # 3 layers
QR_QUIET = 4
QR_MODULE_MAX = 1.5
UNDER_RECT = (0.0, 26.0, 48.0, 56.0)   # x, y centre and size of the QR + text block on the bed face
TEXT_SIZE = 4.0
TEXT_GAP = 1.0


def rest_pt(u, n):
    """(y, z) of a point in rest-plane coordinates."""
    p = np.array([0.0, LEDGE_Z]) + u * U_DIR + n * N_DIR
    return float(p[0]), float(p[1])


def _passive_masks(Y, Z):
    """Solid and void masks of the passive regions on points (Y, Z) (used by the optimizer)."""
    u = (Y - 0.0) * U_DIR[0] + (Z - LEDGE_Z) * U_DIR[1]
    n = (Y - 0.0) * N_DIR[0] + (Z - LEDGE_Z) * N_DIR[1]
    rest = (n >= -T_REST) & (n <= 0) & (u >= 0) & (u <= U_TOP)
    ledge = (u >= U_LEDGE) & (u <= 0) & (n >= -T_REST) & (n <= N_FRONT)
    ay, az = rest_pt(U_LEDGE, N_FRONT)
    by, _ = rest_pt(U_LEDGE, -T_REST)
    under = (u <= U_LEDGE) & (Y <= by) & (Y >= ay + (az - Z))
    slot = (u >= -SLOT_DEPTH) & (n >= SLOT_N0) & (n <= SLOT_N1)
    relief = (u >= U_RELIEF) & (n >= SLOT_N1)
    console = (u > 0) & (n > 0)
    base = Z < T_BASE
    solid = (rest | ledge | base | under) & ~slot & ~relief
    void = (console | slot | relief | ((Y > Y_POCKET_ZONE) & ~base)) & ~solid
    return solid, void


def topo_optimize(iters=TO_ITERS, volfrac=TO_VOLFRAC, path=TOPO_NPZ):
    """2D SIMP + Langelaar AM filter on the side profile; writes the printed density field to path."""
    import time
    import scipy.sparse as sp
    from scipy.sparse.linalg import splu
    from scipy.ndimage import correlate
    import segno
    h = TO_H
    ny, nz = int(round((Y_BACK - Y_FRONT) / h)), int(round(TO_Z / h))
    YY, ZZ = np.meshgrid(Y_FRONT + (np.arange(ny) + 0.5) * h, (np.arange(nz) + 0.5) * h)
    solid, void = _passive_masks(YY, ZZ)
    design = ~solid & ~void
    E0, NU, EMIN, PEN = 3500.0, 0.35, 3500.0e-6, 3.0
    D = E0 / (1 - NU ** 2) * np.array([[1, NU, 0], [NU, 1, 0], [0, 0, (1 - NU) / 2]])
    xy = np.array([[0, 0], [h, 0], [h, h], [0, h]])
    KE = np.zeros((8, 8))
    for xi in (-3 ** -0.5, 3 ** -0.5):
        for et in (-3 ** -0.5, 3 ** -0.5):
            dN = 0.25 * np.array([[-(1 - et), 1 - et, 1 + et, -(1 + et)], [-(1 - xi), -(1 + xi), 1 + xi, 1 - xi]])
            J = dN @ xy
            dNx = np.linalg.solve(J, dN)
            B = np.zeros((3, 8))
            B[0, 0::2], B[1, 1::2], B[2, 0::2], B[2, 1::2] = dNx[0], dNx[1], dNx[1], dNx[0]
            KE += B.T @ D @ B * np.linalg.det(J) * STAND_W / E0
    node = lambda iz, jy: iz * (ny + 1) + jy
    IZ, JY = np.meshgrid(np.arange(nz), np.arange(ny), indexing='ij')
    ns = [node(IZ, JY), node(IZ, JY + 1), node(IZ + 1, JY + 1), node(IZ + 1, JY)]
    edof = np.stack([d for nn in ns for d in (2 * nn, 2 * nn + 1)], -1).reshape(-1, 8)
    ndof = 2 * (ny + 1) * (nz + 1)
    iK, jK = np.repeat(edof, 8, 1).ravel(), np.tile(edof, 8).ravel()
    bed = node(0, np.arange(ny + 1))
    free = np.setdiff1d(np.arange(ndof), np.concatenate([2 * bed, 2 * bed + 1]))
    NY, NZ = np.meshgrid(Y_FRONT + np.arange(ny + 1) * h, np.arange(nz + 1) * h)
    nu_ = NY * U_DIR[0] + (NZ - LEDGE_Z) * U_DIR[1]
    nn_ = NY * N_DIR[0] + (NZ - LEDGE_Z) * N_DIR[1]

    def load(sel_dirs):
        F = np.zeros(ndof)
        for sel, vec, total in sel_dirs:
            idx = np.flatnonzero(sel.ravel())
            assert len(idx), 'no load nodes'
            F[2 * idx] += vec[0] * total / len(idx)
            F[2 * idx + 1] += vec[1] * total / len(idx)
        return F
    on_rest = lambda a, b: (np.abs(nn_) < 0.36) & (nu_ >= a) & (nu_ <= b)
    W_CONSOLE = 0.40     # N: the cased console weighs about 40 g
    loads = [('weight', load([(on_rest(1, 40), -N_DIR, W_CONSOLE * cos(_T)),
                              ((np.abs(nu_) < 0.36) & (nn_ > 0.5) & (nn_ < SLOT_N0), -U_DIR, W_CONSOLE * sin(_T))]), True)]
    for name, a, b, tilt, f in (('D-pad press', 12, 22, 0, 5.0), ('A/B press', 18, 28, 0, 5.0), ('top push', 34, 41, 0, 3.0),
                                ('press 25 deg down', 14, 26, -25, 5.0), ('press 25 deg up', 14, 26, 25, 5.0)):
        t = radians(tilt)
        loads.append((name, load([(on_rest(a, b), -N_DIR * cos(t) + U_DIR * sin(t), f)]), False))
    # bare board, 5 N at 12.5 mm above the slot top: 20.6 N on the back wall edge, 15.6 N on the front wall foot
    loads.append(('bare board press', load([((np.abs(nu_) < 0.6) & (np.abs(nn_ - SLOT_N0) < 0.36), -N_DIR, 20.6),
                                            ((np.abs(nu_ + SLOT_DEPTH - 0.7) < 0.6) & (np.abs(nn_ - SLOT_N1) < 0.36), N_DIR, 15.6)]), False))
    RHO_G = 1.216e-5 * h * h * STAND_W / 4          # N per node of a full-density element (PLA, 1.24 g/cm3)

    r = int(np.ceil(TO_RMIN / h)) - 1
    k = np.arange(-r, r + 1) * h
    KK = np.maximum(0, TO_RMIN - np.sqrt(k[:, None] ** 2 + k[None, :] ** 2))
    Hs = correlate(np.ones((nz, ny)), KK, mode='constant')
    filt = lambda x: correlate(x, KK, mode='constant') / Hs
    filtT = lambda g: correlate(g / Hs, KK, mode='constant')

    # Langelaar AM filter (2017), smooth min/max parameters from the paper
    P, EPS, XI0 = 40.0, 1e-4, 0.5
    Q = P + np.log(3) / np.log(XI0)
    SHIFT = 100 * np.finfo(float).tiny ** (1 / P)
    BACK = 0.95 * 3 ** (1 / Q) * SHIFT ** (P / Q)

    def am(x, sens=()):
        xi, Xi, keep, sq = (np.zeros_like(x) for _ in range(4))
        xi[0] = x[0]
        for i in range(1, nz):
            c = np.pad(xi[i - 1], 1) + SHIFT
            keep[i] = c[:-2] ** P + c[1:-1] ** P + c[2:] ** P
            Xi[i] = keep[i] ** (1 / Q) - BACK
            sq[i] = np.sqrt((x[i] - Xi[i]) ** 2 + EPS)
            xi[i] = 0.5 * ((x[i] + Xi[i]) - sq[i] + np.sqrt(EPS))
        if not sens:
            return xi
        out = []
        for dfxi in sens:
            dfx, lam = np.zeros_like(x), np.zeros(ny)
            for i in range(nz - 1, 0, -1):
                dsdx = 0.5 * (1 - (x[i] - Xi[i]) / sq[i])
                c = np.pad(xi[i - 1], 1) + SHIFT
                dmx = (P / Q) * keep[i] ** (1 / Q - 1) * np.stack([c[:-2], c[1:-1], c[2:]]) ** (P - 1)
                dfx[i] = dsdx * (dfxi[i] + lam)
                a = (dfxi[i] + lam) * (1 - dsdx)
                lam = a * dmx[1]
                lam[:-1] += a[1:] * dmx[0][1:]
                lam[1:] += a[:-1] * dmx[2][:-1]
            dfx[0] = dfxi[0] + lam
            out.append(dfx)
        return xi, out

    def heav(x, b, eta=0.5):
        d = np.tanh(b * eta) + np.tanh(b * (1 - eta))
        return (np.tanh(b * eta) + np.tanh(b * (x - eta))) / d, b * (1 - np.tanh(b * (x - eta)) ** 2) / d
    blueprint = lambda xh: np.where(solid, 1.0, np.where(void, 0.0, xh))

    x = np.where(design, volfrac, 0.0)
    beta, hist, c0, t0 = 1.0, [], None, time.time()
    for it in range(iters):
        xh, dh = heav(filt(x), beta)
        bp = blueprint(xh)
        xp = am(bp)
        Ee = EMIN / E0 + np.clip(xp, 0, None).ravel() ** PEN * (1 - EMIN / E0)
        K = sp.coo_matrix(((KE.ravel()[None, :] * Ee[:, None]).ravel(), (iK, jK)), shape=(ndof, ndof)).tocsc()
        lu = splu(K[free][:, free])
        cs, gs = [], []
        for name, F0, selfweight in loads:
            F = F0.copy()
            if selfweight:
                np.subtract.at(F, edof[:, 1::2].ravel(), np.repeat(RHO_G * xp.ravel(), 4))
            u = np.zeros(ndof)
            u[free] = lu.solve(F[free])
            ue = u[edof]
            g = -PEN * np.clip(xp, 0, None).ravel() ** (PEN - 1) * (1 - EMIN / E0) * np.einsum('ij,jk,ik->i', ue, KE, ue)
            if selfweight:
                g -= 2 * RHO_G * ue[:, 1::2].sum(1)
            cs.append(F @ u)
            gs.append(g)
        if c0 is None:
            c0 = np.array(cs)
        dc = sum(g / c for g, c in zip(gs, c0)).reshape(nz, ny)
        _, (dcb, dvb) = am(bp, (dc, np.ones((nz, ny))))
        dcx = np.minimum(filtT(np.where(design, dcb * dh, 0.0)), -1e-12)
        dvx = np.maximum(filtT(np.where(design, dvb * dh, 0.0)), 1e-12)
        l1, l2, move = 1e-9, 1e9, 0.1
        while (l2 - l1) / (l1 + l2) > 1e-4:
            lm = 0.5 * (l1 + l2)
            xn = np.clip(x * np.sqrt(-dcx / (lm * dvx)), np.maximum(0, x - move), np.minimum(1, x + move))
            xn = np.where(design, xn, 0.0)
            if am(blueprint(heav(filt(xn), beta)[0]))[design].mean() > volfrac:
                l1 = lm
            else:
                l2 = lm
        x = xn
        hist.append((it, beta, float(xp[design].mean()), *cs))
        if it % 10 == 0:
            print(f'{it:4d} beta {beta:4.0f} vol {xp[design].mean():.3f} compliance (N mm) ' +
                  ' '.join(f'{c:.4g}' for c in cs) + f'  {time.time() - t0:.0f} s', flush=True)
        if it and it % 40 == 0 and beta < 16:
            beta *= 2
    qr = np.array(segno.make(URL, error='m', micro=False, boost_error=False).matrix, dtype=np.uint8)
    np.savez_compressed(path, rho=np.clip(xp, 0, 1).astype(np.float16), y0=Y_FRONT, h=h, hist=np.array(hist),
                        loads=np.array([n for n, _, _ in loads]), qr=qr, url=URL, volfrac=volfrac)
    return xp, hist


# ---- density field to profile ----------------------------------------------------------
def _march(f, level=0.5):
    """Closed iso-lines of a padded grid f[i, j] (i rows = z, j cols = y), in grid units."""
    R, C = f.shape
    b = f > level
    pts, nbr = {}, {}

    def edge(kind, i, j):
        key = (kind, i, j)
        if key not in pts:
            if kind == 'h':      # between (i, j) and (i, j + 1)
                a, c = f[i, j], f[i, j + 1]
                pts[key] = (i, j + (level - a) / (c - a))
            else:                # between (i, j) and (i + 1, j)
                a, c = f[i, j], f[i + 1, j]
                pts[key] = (i + (level - a) / (c - a), j)
        return key

    def link(a, c):
        nbr.setdefault(a, []).append(c)
        nbr.setdefault(c, []).append(a)
    for i in range(R - 1):
        for j in range(C - 1):
            c0, c1, c2, c3 = b[i, j], b[i, j + 1], b[i + 1, j + 1], b[i + 1, j]
            idx = c0 + 2 * c1 + 4 * c2 + 8 * c3
            if idx in (0, 15):
                continue
            E = {'b': (c0 != c1, ('h', i, j)), 'r': (c1 != c2, ('v', i, j + 1)),
                 't': (c3 != c2, ('h', i + 1, j)), 'l': (c0 != c3, ('v', i, j))}
            cut = [edge(*E[s][1]) for s in 'brtl' if E[s][0]]
            if len(cut) == 2:
                link(*cut)
                continue
            bb, rr, tt, ll = (edge(*E[s][1]) for s in 'brtl')
            centre = (f[i, j] + f[i, j + 1] + f[i + 1, j + 1] + f[i + 1, j]) / 4 > level
            if (idx == 5) == centre:
                link(bb, rr)
                link(tt, ll)
            else:
                link(ll, bb)
                link(rr, tt)
    loops, seen = [], set()
    for start in nbr:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [k for k in nbr[cur] if k != prev]
            if not nxt or nxt[0] == start:
                break
            prev, cur = cur, nxt[0]
            if cur in seen:
                break
            seen.add(cur)
            loop.append(cur)
        loops.append(np.array([pts[k] for k in loop]))
    return loops


def _chaikin(p, n=2):
    for _ in range(n):
        q = np.roll(p, -1, 0)
        p = np.stack([0.75 * p + 0.25 * q, 0.25 * p + 0.75 * q], 1).reshape(-1, 2)
    return p


def _area(p):
    return 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])


def _inside(pt, poly):
    x, y = pt
    xs, ys = poly[:, 0], poly[:, 1]
    xs2, ys2 = np.roll(xs, -1), np.roll(ys, -1)
    cross = ((ys > y) != (ys2 > y)) & (x < (xs2 - xs) * (y - ys) / np.where(ys2 == ys, 1e-12, ys2 - ys) + xs)
    return bool(np.sum(cross) % 2)


PROFILE_STEP = 0.8    # mm between spline points along the contour
MIN_LOOP_AREA = 1.5   # mm2: smaller islands are noise of the density field
MIN_HOLE_AREA = 30.0  # mm2: smaller holes are filled; their smoothed roofs came out flatter than 45 degrees


def _load_topo():
    d = np.load(TOPO_NPZ)
    return {k: d[k] for k in d.files}


def topo_loops():
    """Smoothed iso-0.5 loops of the cached density field, in (y, z) mm."""
    d = _load_topo()
    rho, y0, h = d['rho'].astype(float), float(d['y0']), float(d['h'])
    f = np.pad(rho, 1)
    out = []
    for lp in _march(f):
        yz = np.stack([y0 + (lp[:, 1] - 1 + 0.5) * h, (lp[:, 0] - 1 + 0.5) * h], 1)
        if abs(_area(yz)) < MIN_LOOP_AREA:
            continue
        yz = _chaikin(yz)
        seg = np.cumsum(np.r_[0, np.linalg.norm(np.diff(yz, axis=0), axis=1)])
        n = max(8, int(seg[-1] / PROFILE_STEP))
        keep = np.searchsorted(seg, np.linspace(0, seg[-1], n, endpoint=False))
        out.append(yz[np.unique(keep)])
    return out


def _poly(*pts):
    return Polygon(*[(float(a), float(b)) for a, b in pts], align=None)


def _rest_poly(u0, u1, n0, n1):
    return _poly(rest_pt(u0, n0), rest_pt(u1, n0), rest_pt(u1, n1), rest_pt(u0, n1))


ROOF_MARGIN = 0.05     # mm the 45-degree hole roof stays under the sampled hole top (the spline bulges between samples)


def _hole_roof(p):
    """Polygon under a 45-degree pointed roof fitted inside hole p: smoothing rounds the apex of each hole the AM
    filter left pointed, and a rounded apex is a flat overhang. Cutting the hole with this keeps every ceiling at 45."""
    ys = np.linspace(p[:, 0].min(), p[:, 0].max(), 200)
    dense = np.concatenate([np.linspace(a, b, 8, endpoint=False) for a, b in zip(p, np.roll(p, -1, 0))])
    top = np.full(ys.shape, -np.inf)
    idx = np.clip(np.searchsorted(ys, dense[:, 0]), 0, len(ys) - 1)
    np.maximum.at(top, idx, dense[:, 1])
    ok = np.isfinite(top)
    roof = np.min(top[ok][None, :] + np.abs(ys[:, None] - ys[ok][None, :]), axis=1) - ROOF_MARGIN
    lo = p[:, 1].min() - 1
    return Polygon(*[(float(y), float(z)) for y, z in zip(ys, roof)], (float(ys[-1]), lo), (float(ys[0]), lo), align=None)


def profile():
    """The side profile as a build123d face in the XY plane (x = stand y, y = stand z)."""
    loops = sorted(topo_loops(), key=lambda p: -abs(_area(p)))
    face = None
    for i, p in enumerate(loops):
        depth = sum(_inside(p[0], q) for q in loops[:i])
        f = Face(Wire([Edge.make_spline([Vector(a, b) for a, b in p], periodic=True)]))
        if depth % 2 == 0:
            face = f if face is None else face + f
        elif abs(_area(p)) >= MIN_HOLE_AREA:
            face = face - (f & _hole_roof(p))
    ay, az = rest_pt(U_LEDGE, N_FRONT)
    by, bz = rest_pt(U_LEDGE, -T_REST)
    solid = [_rest_poly(0, U_TOP, -T_REST, 0), _rest_poly(U_LEDGE, 0, -T_REST, N_FRONT),
             _poly((ay, az), (by, bz), (by, 0), (ay + az, 0)),
             _poly((Y_FRONT, 0), (Y_BACK, 0), (Y_BACK, T_BASE), (Y_FRONT, T_BASE))]
    for s in solid:
        face = face + s
    voids = [_rest_poly(0, 200, 0, 200), _rest_poly(-SLOT_DEPTH, 1, SLOT_N0, SLOT_N1),
             _rest_poly(U_RELIEF, 1, SLOT_N1, N_FRONT + 10),
             _poly((Y_POCKET_ZONE, T_BASE), (Y_BACK + 10, T_BASE), (Y_BACK + 10, 200), (Y_POCKET_ZONE, 200))]
    for v in voids:
        face = face - v
    face = face & _poly((Y_FRONT, 0), (Y_BACK, 0), (Y_BACK, 200), (Y_FRONT, 200))
    return face


# ---- 3D ----------------------------------------------------------------------------------
def _qr_matrix():
    try:
        import segno
        return [[bool(v) for v in row] for row in segno.make(URL, error='m', micro=False, boost_error=False).matrix]
    except ImportError:          # the preview watcher runs without segno: use the matrix cached by topo_optimize
        return [[bool(v) for v in row] for row in _load_topo()['qr']]


def underside_cut(cx, cy, w, h):
    """Cutting tool for the QR and the text on the bed face, reading correctly seen from below (+y up)."""
    M = _qr_matrix()
    n = len(M)
    total = n + 2 * QR_QUIET
    text = Text(UNDER_TEXT, font_size=TEXT_SIZE, font_style=FontStyle.BOLD, align=(Align.CENTER, Align.CENTER))
    tb = text.bounding_box()
    m = min(QR_MODULE_MAX, w / total, (h - tb.size.Y - TEXT_GAP) / total)
    side = total * m
    block = side + TEXT_GAP + tb.size.Y
    qr_cy = cy + block / 2 - side / 2
    x0, y0 = cx - n * m / 2, qr_cy + n * m / 2
    cut = []
    for r in range(n):
        c = 0
        while c < n:
            if not M[r][c]:
                c += 1
                continue
            s = c
            while c < n and M[r][c]:
                c += 1
            xa, xb = 2 * cx - (x0 + c * m), 2 * cx - (x0 + s * m)        # mirrored: seen from below
            cut.append(Box(xb - xa + 0.02, m + 0.02, UNDER_DEPTH + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN))
                       .moved(Location(((xa + xb) / 2, y0 - (r + 0.5) * m, -0.2))))
    t = mirror(extrude(text, UNDER_DEPTH + 0.2), Plane.YZ)
    t = t.moved(Location((cx, cy - block / 2 + tb.size.Y / 2, -0.2)))
    cut.append(t)
    return Part() + cut, m


def _pocket_deck():
    cx, cy = POCKET_C
    deck = Box(STAND_W, Y_BACK - DECK_Y0, POCKET_RIM, align=(Align.CENTER, Align.MIN, Align.MIN)).moved(Location((0, DECK_Y0, 0)))
    deck = deck.chamfer(POCKET_RIM - T_BASE, None, deck.edges().filter_by(Axis.X).filter_by_position(Axis.Y, DECK_Y0 - 1e-3, DECK_Y0 + 1e-3)
                        .filter_by_position(Axis.Z, POCKET_RIM - 1e-3, POCKET_RIM + 1e-3))
    bore = Cylinder(POCKET_R, 10, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((cx, cy, POCKET_FLOOR)))
    ribs = Part() + [Cylinder(RIB_R, POCKET_RIM - POCKET_FLOOR, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(
        Location((cx + (POCKET_R + RIB_R - RIB_IN) * cos(radians(a)), cy + (POCKET_R + RIB_R - RIB_IN) * sin(radians(a)), POCKET_FLOOR)))
        for a in RIB_ANGLES]
    lead = Cone(POCKET_R - RIB_IN, POCKET_R - RIB_IN + 2.0, 2.0, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(
        Location((cx, cy, POCKET_RIM - 0.6)))     # 45-degree lead-in on the rib tops, the last 0.6 mm
    notch = Box(NOTCH_W, NOTCH_L + 1.5, 10, align=(Align.CENTER, Align.MIN, Align.MIN)).moved(
        Location((cx, cy + POCKET_R - 1.5, NOTCH_FLOOR)))
    return deck, bore, (ribs - lead), notch


_STAND = {}


def stand():
    if 'part' in _STAND:
        return _STAND['part']
    body = extrude(Plane.YZ * profile(), amount=STAND_W / 2, both=True)
    deck, bore, ribs, notch = _pocket_deck()
    body = body + deck - bore + ribs - notch
    plan = extrude(RectangleRounded(STAND_W, Y_BACK - Y_FRONT, BASE_R).moved(Location((0, (Y_FRONT + Y_BACK) / 2))), 200)
    plan = plan.chamfer(BED_CHAMFER, None, plan.edges().filter_by_position(Axis.Z, -1e-3, 1e-3))
    body = body & plan
    cut, module = underside_cut(*UNDER_RECT)
    body = body - cut
    top = floor(body.bounding_box().max.Z / LAYER + 1e-6) * LAYER
    body = body & Box(500, 500, top, align=(Align.CENTER, Align.CENTER, Align.MIN))
    _STAND.update(part=body, qr_module=module)
    return body


# ---- poses -------------------------------------------------------------------------------
_REST_PLANE = Plane(origin=(0, 0, LEDGE_Z), x_dir=(1, 0, 0), z_dir=(0, N_DIR[0], N_DIR[1]))   # local y = u, z = n
CASE_BOTTOM_Y = BY1 - BH - O_OUT      # case outer wall at the board's bottom edge
seat_case = Location(_REST_PLANE) * Location((-CX, -CASE_BOTTOM_Y, -Z_BOTTOM))


def _bare_tilt():
    """Extra lean of the bare board in the slot: back face on the back-wall edge (u = 0, n = SLOT_N0), lower front
    edge on the front wall (n = SLOT_N1), bottom on the slot floor. Solves SLOT_DEPTH sin d - SLOT_W cos d + t cos^2 d = 0."""
    lo, hi = 0.0, 0.5
    f = lambda d: SLOT_DEPTH * sin(d) - SLOT_W * cos(d) + T_PCB * cos(d) ** 2
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return lo


BARE_TILT = _bare_tilt()
seat_bare = (Location(_REST_PLANE) * Location((0, -SLOT_DEPTH, SLOT_N1 - T_PCB * cos(BARE_TILT)))
             * Location((0, 0, 0), (1, 0, 0), -degrees(BARE_TILT)) * Location((-CX, -(BY1 - BH), 0)))


if __name__ == '__main__' and '--optimize' in sys.argv:
    topo_optimize()
