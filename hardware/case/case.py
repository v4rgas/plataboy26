"""Plataboy 26 case: a fully printed, screwless enclosure for board rev. 1.3.1 with a CR2032.

Frame: the board STEP (hardware/fab/console_v1.3.step), mm. Board top-left corner at
(100, -60), bottom-right at (135.56, -114.8); board underside z = 0, top z = 1.6.
Every part is built in this frame so the checks can run against the board model.
print_layout() turns each part into its print orientation.

Parts (all PLA, 0.4 nozzle, 0.2 layers, no supports; a thick PCB can leave a seam gap up to 0.16 mm):
  front   shell with screen window, button holes, buzzer grille, slider slot
  tray    back with board posts, snap beads and a bayonet opening for the coin cell
  door    twist-lock coin cell door (a coin turns it 25 degrees)
  dpad    one-piece rocking cross with a centre pivot
  btn_a, btn_b  round caps
  slider  power switch extension (the switch lever points up, 2 mm from the board edge)
"""
from math import cos, sin, radians
from build123d import *

# ---- board (from the STEP and hardware/pcb.py) ------------------------------------
BX0, BY1 = 100.0, -60.0
BW, BH, BR = 35.56, 54.8, 2.54
CX, CY = BX0 + BW / 2, BY1 - BH / 2          # 117.78, -87.4
PCB_TOP = 1.6
MH = {'MH1': (102.54, -62.54), 'MH2': (133.02, -62.54), 'MH3': (117.78, -112.5)}
SW = {'UP': (112.853, -94.29), 'DOWN': (112.853, -106.99), 'LEFT': (106.503, -100.64),
      'RIGHT': (119.203, -100.64), 'A': (131.0, -96.5), 'B': (123.9, -107.2)}
PLUNGER_TOP = 7.59                           # 6.0 mm switch on the 1.59 mm board top
DPAD_C = (112.853, -100.64)
CELL_C = (117.78, -100.3)                    # CR2032 centre, holder B1
CELL_R = 10.0
HOLDER_BOTTOM = -5.61
LEVER = (102.155, -73.26, 4.79)              # SW1 slide lever centre x, y and top z
LEVER_LEN_Y = 1.30
GLASS_TOP = PCB_TOP + 5.65                   # OLED module model (hardware/footprints.py); README says 4.9
GLASS_GAP = 1.20     # hand-soldered module: covers 0.7 mm high or a 2-degree tilt (review 1)
ACTIVE = (117.78, -71.865, 21.74, 11.18)     # OLED lit area centre x, y, w, h
BUZZER = (132.1, -105.96)
PROG = (134.29, -72.70)                      # H2 footprint centre (pins at y -70.16, -72.70, -75.24; not fitted in production)

# ---- fits (Bambu P1S, PLA; research brief: 0.2 mm is the usual sliding fit) ---------
G_EDGE = 0.30        # board edge to tray wall
T_TRAY = 1.20        # tray wall
G_SKIRT = 0.25       # tray wall to front skirt (two printed faces; review 1)
T_SKIRT = 1.20       # front skirt: 0.8 mm (2 perimeters) left behind the snap groove
G_CAP = 0.25         # button cap in its hole, per side
G_DPAD = 0.52        # D-pad hole gap per side at the plate underside; travel at the stop is ~0.74 x gap on an axis, ~0.54 x gap on a diagonal
HOLE_TAPER = 8       # degrees: the D-pad hole widens toward the face, so the arm ends stop later without a bigger gap at the rim
BEAD = 0.55          # snap bead height (0.30 interference with the skirt)
O_TRAY_IN, O_TRAY_OUT = G_EDGE, G_EDGE + T_TRAY
O_SKIRT_IN = O_TRAY_OUT + G_SKIRT
O_OUT = O_SKIRT_IN + T_SKIRT                 # outer surface, 2.95 mm from the board edge

# ---- heights ----------------------------------------------------------------------
Z_PLATE_BOT = 8.80   # front plate underside: front is 8.8 + 1.6 + 6.6 = 17.0 mm, whole 0.2 mm layers (review 2)
T_PLATE = 1.60
Z_TOP = Z_PLATE_BOT + T_PLATE                # 10.4
Z_FLOOR_TOP = -6.00  # 0.39 mm under the coin cell holder
Z_BOTTOM = -7.40
Z_SEAM = -6.60       # skirt bottom rests on the tray rim
Z_TRAY_TOP = 1.40
AB_RIM_Z = 8.19      # A/B rim cone 8.19-8.74 ends 0.06 mm under the plate; the cap lifts 0.36 mm before the rim stops it
CAP_PROUD = 1.39     # A/B: plunger to top 4.2 mm, whole layers (they print top down)
DPAD_PROUD = 1.59    # D-pad: plunger to top 4.4 mm; pivot lengths land on whole layers too (gaps 0.0/-0.2/0.2)
EDGE_CHAMFER = 1.0   # front and back outer edges (both print on the bed)


def align_header(board):
    """The supplier STEP uses an end pin as origin. KiCad places H2 by its middle pin."""
    header = next(c for c in board.children if c.label.startswith('HDR-M-2.54_1x3'))
    dy = header.location.position.Y - header.bounding_box().center().Y
    return Compound(children=[c.moved(Location((0, dy if c is header else 0, 0)))
                              for c in board.children])


def outline(d, z0, z1):
    """Board outline grown by d, as a prism from z0 to z1."""
    return extrude(RectangleRounded(BW + 2 * d, BH + 2 * d, BR + d).moved(Location((CX, CY, z0))), z1 - z0)


# G2 plan corners. Each corner is a quintic Bezier whose first three and last three control points lie on the
# two sides, so curvature ramps from 0 on the flat side up and back down: no highlight line where side meets corner.
# Shape (fraction of the arc radius R): legs L = k*R, inner controls at p*L and q*L from the vertex. Fitted numerically:
#   (1.0, 0.85, 0.40) hugs the arc of radius R within 0.005 R (outside it): used where the old wall must stay whole
#   (1.3, 0.69, 0.38) the soft corner: smallest curvature radius 1.10 R, at most 0.06 R inside the arc
# outer_front() blends between them over SH_G2_RAMP above the taper start.
G2_ARC_LIKE = (1.0, 0.85, 0.40)
G2_SOFT = (1.3, 0.69, 0.38)
SH_G2_RAMP = 3.0          # mm of height over which the corners go from arc-like to soft (in the taper, where the wall is thick)


def g2_rect(w, h, r, s, z):
    """w x h rectangle centred on the board, at height z, with G2 corners of nominal radius r; s in 0..1 blends
    arc-like (0) to soft (1)."""
    k, p, q = (a + (b - a) * s for a, b in zip(G2_ARC_LIKE, G2_SOFT))
    L = k * r
    edges, corners = [], []
    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):              # CCW from top right
        v = Vector(CX + sx * w / 2, CY + sy * h / 2, z)
        # legs ordered so the wire runs CCW: the curve starts on the side that comes into this corner
        u1, u2 = (Vector(0, -sy, 0), Vector(-sx, 0, 0)) if sx * sy > 0 else (Vector(-sx, 0, 0), Vector(0, -sy, 0))
        pts = [v + u1 * L, v + u1 * (p * L), v + u1 * (q * L), v + u2 * (q * L), v + u2 * (p * L), v + u2 * L]
        corners.append(pts)
    for i, pts in enumerate(corners):
        edges.append(Edge.make_bezier(*pts))
        nxt = corners[(i + 1) % 4]
        edges.append(Edge.make_line(pts[-1], nxt[0]))
    return Face(Wire(edges))


def g2_prism(d, z0, z1):
    """Outer wall below the taper: the board outline grown by d, with arc-like G2 corners, from z0 to z1."""
    return extrude(g2_rect(BW + 2 * d, BH + 2 * d, BR + d, 0.0, z0), z1 - z0)


# ---- outer shape ------------------------------------------------------------
# Outer shape of the Plataboy 26 case: a back taper and a round face edge, so the box sits well in the hand.
#
# case.py runs this file with exec() after its own definitions (it uses BW, BH, BR, CX, CY, O_OUT, Z_TOP,
# EDGE_CHAMFER, outline() and the build123d names). It defines:
#   outer_front(z0, z1)  solid outer envelope of the front shell, seam z0 = Z_SEAM to face z1 = Z_TOP
#   outer_tray(z0, z1)   solid outer envelope of the tray base, back z0 = Z_BOTTOM to seam z1 = Z_SEAM
# case.py subtracts its cavities and holes from these, as before.
#
# Shape decisions
# - Only outward. The skirt cavity plus 0.8 mm of wall already reaches 2.55 mm outside the board; the old
#   box was 2.65. So every change adds material outside the old box; nothing inside moves.
# - The back stays put. The tray base under the seam is only 0.8 mm tall, and the skirt must keep its 1.2 mm
#   wall from the seam to 1.5 mm above the snap bead (z = -6.6 to -1.5) so the snap still flexes. So the back
#   third keeps the old outline, with the old 45-degree chamfer round the flat back face.
# - Back taper. From z = 0.5 the side leans out at 22 degrees (with a 3 mm blend, no crease) to a widest line,
#   the "equator", 4 mm under the face. Seen from the back, the case is 4.2 mm narrower than at the equator.
#   The fingers that wrap round the edge meet a slope instead of an 18 mm flat wall, so the edge feels
#   thinner, the trick tapered phone and controller backs use. The equator also makes the body 45 x 64 mm
#   instead of 41 x 60, which gives two adult thumbs a little more room.
# - Round face edge. Above the equator the side rolls over to the face on a 5 mm radius (NIOSH hand-tool
#   guidance asks for edge radii of at least 3.2 mm, ideally 6-10 mm, where the hand presses) and ends in a
#   0.8 mm straight 40-degree chamfer on the face. The face stays flat 2.9 mm out from the board edge (the old
#   flat ended at 1.65), so the window, buttons and slots keep a flat first layer.
# - Corners. Every section is the board outline grown by a constant offset, so the corners follow the sides
#   exactly: no twist, and the corner radius grows with the taper to 7.3 mm at the equator (old: 5.2 mm).
#   The corners are G2 (see g2_rect): arc-like up to the taper start, soft from SH_G2_RAMP above it.
#   Larger bottom-only corners would need the corner to flare less than the sides near the face (the old
#   chamfer leaves the 0.8 mm wall tightest there); that put a visible twist in the corners, so it was dropped.
# - Printing. The front prints face down: the taper faces up in the print, and the roll-over leans at most
#   40 degrees from vertical, steepest at the bed, so nothing overhangs past 45 degrees and the bed edge is a
#   chamfer, not a fillet that curls under. The tray is unchanged and prints floor down as before.
# - Left out on purpose. No finger grooves or waist: grooves and ridges concentrate pressure (NIOSH), and on a
#   60 mm body a waist only removes grip. No lanyard hole: the wall beside the cavity is under 2 mm thick, too
#   thin for a strong tunnel, and a separate lug would be a gimmick.

SH_TAPER_Z0 = 2.5        # taper start, 4 mm above the snap band: keeps ~7 mm of flexing skirt above the bead (vertical flex ~1 %)
SH_TAPER_DEG = 22.0      # lean of the taper from vertical
SH_BLEND_R = 3.0         # concave blend from the old wall into the taper
SH_ROLL_R = 5.0          # convex roll from the taper over the equator to the face chamfer
SH_FACE_DEG = 40.0       # chamfer at the face: the steepest overhang when the front prints face down
SH_FACE_DZ = 0.8         # height of that chamfer
SH_STEP = 0.25           # section spacing (about one 0.2 mm print layer)


def _sh_profile():
    """Front side profile as (z, d) samples from SH_TAPER_Z0 to Z_TOP; d is the offset from the board edge.

    Blend arc (angle 0 -> taper), straight taper, roll arc (taper -> 0 at the equator -> -SH_FACE_DEG), face
    chamfer. The taper length takes whatever height is left, so the profile always ends at Z_TOP.
    """
    from math import sin, cos, tan, radians, ceil
    b, f = radians(SH_TAPER_DEG), radians(SH_FACE_DEG)
    dz_blend = SH_BLEND_R * sin(b)
    dz_roll = SH_ROLL_R * (sin(b) + sin(f))
    dz_line = (Z_TOP - SH_TAPER_Z0) - dz_blend - dz_roll - SH_FACE_DZ
    assert dz_line > 0, 'taper does not fit'

    def at(z):
        s = z - SH_TAPER_Z0
        d = O_OUT
        if s <= dz_blend:                                  # concave blend, centre outside the wall
            return d + SH_BLEND_R - (SH_BLEND_R ** 2 - s * s) ** 0.5
        d += SH_BLEND_R * (1 - cos(b)); s -= dz_blend
        if s <= dz_line:
            return d + s * tan(b)
        d += dz_line * tan(b); s -= dz_line
        if s <= dz_roll:                                   # convex roll, angle from +b down to -f
            s0 = SH_ROLL_R * sin(b)                        # equator height inside the roll
            return d + SH_ROLL_R * (1 - cos(b)) - SH_ROLL_R * (1 - (1 - ((s - s0) / SH_ROLL_R) ** 2) ** 0.5)
        d += SH_ROLL_R * (1 - cos(b)) - SH_ROLL_R * (1 - cos(f)); s -= dz_roll
        return d - s * tan(f)

    n = ceil((Z_TOP - SH_TAPER_Z0) / SH_STEP)
    knots = {SH_TAPER_Z0 + dz_blend, SH_TAPER_Z0 + dz_blend + dz_line, Z_TOP - SH_FACE_DZ,
             SH_TAPER_Z0 + dz_blend + dz_line + SH_ROLL_R * sin(b)}           # segment ends and the equator
    zs = sorted({round(SH_TAPER_Z0 + (Z_TOP - SH_TAPER_Z0) * i / n, 6) for i in range(n + 1)} | {round(k, 6) for k in knots})
    return [(z, at(z)) for z in zs]


def outer_front(z0, z1):
    """Front shell envelope: old outline from the seam to SH_TAPER_Z0, then the taper, equator and roll."""
    prof = _sh_profile()
    assert abs(prof[-1][0] - z1) < 1e-6, 'profile must end at the face'
    def soft(z):                                                      # 0 at the taper start, 1 after SH_G2_RAMP, smoothstep
        t = min(max((z - prof[0][0]) / SH_G2_RAMP, 0.0), 1.0)
        return t * t * (3 - 2 * t)
    secs = [g2_rect(BW + 2 * d, BH + 2 * d, BR + d, soft(z), z) for z, d in prof]
    # ruled between sections SH_STEP apart: a smooth loft overshoots the end sections; a ruled one follows
    # the profile exactly, so the overhang and wall checks hold for the real surface
    return g2_prism(O_OUT, z0, prof[0][0]) + loft(secs, ruled=True)


def outer_tray(z0, z1):
    """Tray base envelope: unchanged (flat back face, 45-degree chamfer, old outline at the seam)."""
    base = g2_prism(O_OUT, z0, z1)
    return base.chamfer(EDGE_CHAMFER * 0.6, None, base.edges().filter_by_position(Axis.Z, z0 - 1e-3, z0 + 1e-3))


def cross(arm, width, r, d=0.0):
    """D-pad cross outline grown by d, centred on the pad."""
    w, a = width + 2 * d, 2 * arm + 2 * d
    sk = Rectangle(a, w) + Rectangle(w, a)
    at_inner = lambda v: abs(abs(v.X) - w / 2) < 1e-6 and abs(abs(v.Y) - w / 2) < 1e-6
    sk = fillet([v for v in sk.vertices() if not at_inner(v)], radius=min(r + d, w / 2 - 0.01))   # arm-end corners grow with d
    sk = fillet([v for v in sk.vertices() if at_inner(v)], radius=max(r - d, 0.2))                 # inside corners shrink with d
    return sk.moved(Location((DPAD_C[0], DPAD_C[1])))


DPAD_ARM, DPAD_W, DPAD_R = 8.55, 5.0, 1.2
CAP_R = {'A': 3.6, 'B': 3.4}
RIM = 0.5            # A/B rim width (45-degree cone); 0.6 would touch the D-pad rim when both slide toward each other
DPAD_RIM = 0.9       # D-pad rim: 45-degree cone from the plunger top; the pad lifts 0.83 mm before it stops. 0.9 keeps the rim off the B cap rim with both slid and B pressed.
                     # It stays 0.136 mm from the B cap when both slide toward each other


def ring(d_in, d_out, z0, z1):
    return outline(d_out, z0, z1) - outline(d_in, z0 - 1, z1 + 1)


def bead(extra, zc):
    """Snap bead on the tray wall: 30-degree lead-in above, 45-degree catch below."""
    h = BEAD + extra
    o = O_TRAY_OUT
    lower = extrude(RectangleRounded(BW + 2 * o, BH + 2 * o, BR + o).moved(Location((CX, CY, zc - h))),
                    h, taper=-45)
    upper = extrude(RectangleRounded(BW + 2 * (o + h), BH + 2 * (o + h), BR + o + h).moved(Location((CX, CY, zc))),
                    h * 1.732, taper=30)
    b = (lower + upper) - outline(o - 0.01, zc - 5, zc + 5)
    # beads stop 4.5 mm (short sides) and 7.5 mm (long sides) short of the corner curves, so the skirt flexes
    # as a plate and the peak strain stays under ~2 % (PLA yields at 2-2.5 %). Each span ends in a ramp
    # (BEAD_RAMP long, height 0 at the tip): a square end would load the corner side of the skirt with a
    # step of the full 0.3 mm interference.
    spans = None
    for half, centre, ang in (((BW - 14) / 2, (CX, BY1 + o), 0), ((BW - 14) / 2, (CX, BY1 - BH - o), 180),
                              ((BH - 20) / 2, (BX0 + BW + o, CY), -90), ((BH - 20) / 2, (BX0 - o, CY), 90)):
        # plan outline in (s along the wall, r outward from it); r reaches 'extra' at the tip so the groove
        # stays ahead of the bead
        top = h + 1
        poly = Polygon((-half, -1), (-half, extra), (-half + BEAD_RAMP, h), (-half + BEAD_RAMP, top),
                       (half - BEAD_RAMP, top), (half - BEAD_RAMP, h), (half, extra), (half, -1), align=None)
        prism = extrude(poly, 5, both=True).moved(Location((centre[0], centre[1], zc), (0, 0, ang)))
        spans = prism if spans is None else spans + prism
    return b & spans


Z_BEAD = -3.0
RIM_LEAD_IN = 0.4   # mm, 45 degrees: inner top edge of the tray wall
PIN_TIP_CH = 0.3    # mm: chamfer on the locating pin tips, so a 1.9 pin finds its 2.2 hole blind
RIB_Z0 = PCB_TOP          # clamp rib bottom rests on the board top, so the board cannot rattle (face down, 8.8 mm = layer 44, a whole layer)
BEAD_RAMP = 3.0     # mm: bead height ramps to 0 over the last 3 mm of each span (about 10 degrees in plan)


def tray():
    base = outer_tray(Z_BOTTOM, Z_SEAM)
    t = base + outline(O_TRAY_OUT, Z_SEAM - 0.01, Z_FLOOR_TOP)
    t += ring(O_TRAY_IN, O_TRAY_OUT, Z_FLOOR_TOP - 0.01, Z_TRAY_TOP)
    # lead-in on the inner top edge of the wall: the face-down board floats +-1.75 inside the skirt and finds the tray blind
    funnel = extrude(RectangleRounded(BW + 2 * O_TRAY_IN, BH + 2 * O_TRAY_IN, BR + O_TRAY_IN).moved(Location((CX, CY, Z_TRAY_TOP - RIM_LEAD_IN))),
                     RIM_LEAD_IN + 0.01, taper=-45)
    t -= funnel - outline(O_TRAY_IN, Z_FLOOR_TOP, Z_TRAY_TOP + 1)
    t += bead(0, Z_BEAD)
    # board posts: MH1, MH2 bosses with locating pins; MH3 side sits on a ledge (the cell is too close for a boss)
    for k in ('MH1', 'MH2'):
        x, y = MH[k]
        t += Cylinder(2.0, -Z_FLOOR_TOP + 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((x, y, Z_FLOOR_TOP - 0.01)))
        pin = Cylinder(0.95, Z_TRAY_TOP, align=(Align.CENTER, Align.CENTER, Align.MIN))
        t += pin.chamfer(PIN_TIP_CH, None, pin.edges().filter_by_position(Axis.Z, Z_TRAY_TOP - 1e-3, Z_TRAY_TOP + 1e-3)).moved(Location((x, y, 0)))
    t += Box(BW + 2 * O_TRAY_IN, 2.2 + O_TRAY_IN, -Z_FLOOR_TOP + 0.01,
             align=(Align.CENTER, Align.MAX, Align.MIN)).moved(Location((CX, BY1 - BH + 2.2, Z_FLOOR_TOP - 0.01))) & outline(O_TRAY_IN + 0.01, -10, 10)
    # coin cell opening with two bayonet notches (also fingernail notches); 0.4 mm lead-in on the bed edge
    t -= Cylinder(DOOR_R + DOOR_GAP, 10).moved(Location((*CELL_C, Z_BOTTOM)))
    t -= Cone(DOOR_R + DOOR_GAP + 0.41, DOOR_R + DOOR_GAP, 0.41, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*CELL_C, Z_BOTTOM - 0.01)))
    # detent notches for the door's spring bumps: open (0/180) and locked (TWIST/180+TWIST)
    for a in (0, 180, TWIST, 180 + TWIST):
        t -= Cylinder(DETENT_R + 0.1, 10).moved(Location((CELL_C[0] + (DOOR_R + DOOR_GAP) * cos(radians(a)),
                                                           CELL_C[1] + (DOOR_R + DOOR_GAP) * sin(radians(a)), Z_BOTTOM)))
    for a in (90, 270):
        t -= Box(LUG_W + 0.6, 2 * (LUG_R + 0.3), 10).moved(Location((*CELL_C, Z_BOTTOM), (0, 0, a - 90)))
    # stops: the lugs can't turn past the locked position, nor (73.5 / 253.5 degrees) past the open one
    # the locked-side stops sit closer to the lugs (+2.5) and are 0.8 mm wide to keep 0.4 mm from the holder's corner arms
    for a, w in ((90 + TWIST + LUG_DEG + 2.5, 0.8), (270 + TWIST + LUG_DEG + 2.5, 0.8), (90 - LUG_DEG - 4.5 - 4, 1.0), (270 - LUG_DEG - 4.5 - 4, 1.0)):
        stop = Box(w, LUG_R - DOOR_R + 1.3, 1.0, align=(Align.CENTER, Align.MIN, Align.MIN)).moved(Location((0, DOOR_R + DOOR_GAP, Z_FLOOR_TOP - 0.01)))
        t += stop.moved(Location((0, 0, 0), (0, 0, a - 90))).moved(Location((*CELL_C, 0)))
    # back art (MONEDA), read from the back
    t -= back_art()
    # pry notch at the seam, top edge, for opening the case
    t -= pry_notches()
    return t


def pry_notches():
    """The two 4.0 x 1.2 x 0.8 mm notches in the tray's seam edge, top and bottom."""
    cut = Part()
    for y, al in ((BY1 + O_OUT + 0.01, Align.MAX), (BY1 - BH - O_OUT - 0.01, Align.MIN)):
        cut += Box(4.0, 1.2, 0.81, align=(Align.CENTER, al, Align.MAX)).moved(Location((CX, y, Z_SEAM + 0.01)))
    return cut


# ---- back art: MONEDA, the coin door as a coin ----------------------------------------------------------------
# A coin legend runs round the door (PLATANUS HACK over the top, CHILE and 2026 under it), the v4rgas penguin sits
# above, and two spec plates run up the sides (MODEL / PB-26 and SCL / v4rgas). All of it is debossed into the bed
# face in whole 0.2 mm layers: rules 0.2, text, ring and penguin 0.4, the penguin's beak and feet 0.6.
# Pixel art on an ART_PX grid, cut as merged run boxes; strokes only meet on edges, never at a bare corner.
# Layout in back-view coordinates: u right and v up as you look at the back (console face down), origin at the
# board centre. The board frame is x = CX - u, y = CY + v, so everything reads correctly from the back.
ART_PX = 0.82            # pixel: 0.84 recess strokes, 0.80 raised gaps once the run boxes grow by ART_GROW
ART_GROW = 0.02          # each run box is 0.02 larger than its pixels, so touching boxes overlap
ART_TEXT_D, ART_RULE_D = 0.4, 0.2
ART_EDGE = 18.71         # |u| limit: 1.0 inside the 1.0 edge chamfer (BW / 2 + O_OUT - 2.0), less the box growth
ART_DOOR_V = -12.9       # door centre (CELL_C[1] - CY)
ART_RING = (12.75, 13.57)  # ring round the door: 1.0+ from the lug notches (r 11.73 at their corners)
ART_LEGEND_R = 14.39     # inner edge of the legend band (ring + one pixel); the band ends at 18.49 < ART_EDGE
ART_LEGEND = (('PLATANUS HACK', 90.0, True),       # (text, centre angle, tops outward); outward reads clockwise
              ('CHILE', 207.2, False),             # the bottom pair reads left to right, tops toward the door,
              ('2026', 332.8, False))              # and stops 1.0 short of the bottom edge
ART_PENGUIN_TOP = 24.2   # v of the penguin's top row (1.0+ from the g of v4rgas)
ART_PLATES = (('MODEL', -ART_EDGE, 6.04, 90), ('PB-26', -ART_EDGE + 4.92, 6.04, 90),    # left: read upward
              ('SCL', ART_EDGE, 24.6, -90), ('v4rgas', ART_EDGE - 4.92, 27.36, -90))    # right: read downward
ART_RULES = ((-ART_EDGE, 5.22, 11), (ART_EDGE - 11 * ART_PX, 5.22, 11))                 # (u left, v top, pixels)

ART_FONT = {   # 5 rows (g has a 2-row descender); '#' is a recess
    'A': ['###', '#.#', '###', '#.#', '#.#'], 'B': ['###.', '#.#.', '####', '#..#', '####'],
    'C': ['###', '#..', '#..', '#..', '###'], 'D': ['###.', '#.##', '#..#', '#.##', '###.'],
    'E': ['###', '#..', '##.', '#..', '###'], 'H': ['#.#', '#.#', '###', '#.#', '#.#'],
    'I': ['###', '.#.', '.#.', '.#.', '###'], 'K': ['#..#', '#.##', '###.', '#.##', '#..#'],
    'L': ['#..', '#..', '#..', '#..', '###'], 'M': ['##.##', '#####', '#.#.#', '#...#', '#...#'],
    'N': ['#..#', '##.#', '####', '#.##', '#..#'], 'O': ['###', '#.#', '#.#', '#.#', '###'],
    'P': ['###', '#.#', '###', '#..', '#..'], 'S': ['###', '#..', '###', '..#', '###'],
    'T': ['###', '.#.', '.#.', '.#.', '.#.'], 'U': ['#.#', '#.#', '#.#', '#.#', '###'],
    '0': ['###', '#.#', '#.#', '#.#', '###'], '2': ['###', '..#', '###', '#..', '###'],
    '6': ['###', '#..', '###', '#.#', '###'], '-': ['...', '...', '###', '...', '...'],
    '4': ['#.#', '#.#', '###', '..#', '..#'], '.': ['#'],
    'v': ['#...#', '#...#', '#...#', '##.##', '.###.'], 'r': ['#.##', '###.', '#...', '#...', '#...'],
    'g': ['###', '#.#', '#.#', '###', '..#', '..#', '###'], 'a': ['###', '..#', '###', '#.#', '###'],
    's': ['###', '#..', '###', '..#', '###'],
}

# Tux from v4rgas.com (32 x 32 pixel art): '#' black, 'y' yellow, 'w' white (stays on the bed)
TUX = """
.............wwwwwww............
............ww#####ww...........
...........ww#######ww..........
...........w#########w..........
...........w#ww##ww##w..........
...........w#w####w##w..........
...........w#w#yy#w##w..........
..........ww#yyyyyy##w..........
.........ww###yyyy###ww.........
........ww##wwwwwww###ww........
........w###wwwwwwww###w........
.......ww##wwwwwwwww###ww.......
.......w###wwwwwwwwww###w.......
......ww##wwwwwwwwwww###w.......
......w###wwwwwwwwwww###w.......
.....ww####wwwwwwwww####ww......
.....w#yyy##wwwwwww##yy##w......
.....w#yyyy#wwwwwww#yyyy#ww.....
.....w#yyyyy#wwwww#yyyyy##w.....
.....w#yyyyy#######yyyyy#ww.....
.....ww#yyyy#######yyyy#ww......
......ww#####wwwww#####ww.......
.......wwwwwww...wwwwwww........
""".strip().splitlines()
ART_TUX_DEPTH = {'#': ART_TEXT_D, 'y': 0.6}   # white stays on the bed; beak and feet sit inside black, so they go deeper


def art_text_rows(s):
    """The bitmap of s: glyphs one pixel apart, two pixels across a space."""
    rows = [''] * 7
    for i, ch in enumerate(s):
        if ch == ' ':
            rows = [r + '.' for r in rows]
            continue
        g = ART_FONT[ch]
        g = g + ['.' * len(g[0])] * (7 - len(g))
        rows = [r + ('.' if i else '') + gr for r, gr in zip(rows, g)]
    while set(rows[-1]) <= {'.'}:
        rows.pop()
    return rows


def art_runs(rows, depth):
    """Merge equal pixels into rectangles: runs along each row, stacked down while the same run repeats.
    Returns (col, row, cols, rows, depth), row 0 at the top."""
    open_, done = {}, []
    for r, row in enumerate(rows + ['']):
        cur, c = set(), 0
        while c < len(row):
            k = c
            while k < len(row) and row[k] == row[c]:
                k += 1
            if row[c] in depth:
                cur.add((c, k, row[c]))
            c = k
        for key in [key for key in open_ if key not in cur]:
            r0 = open_.pop(key)
            done.append((key[0], r0, key[1] - key[0], r - r0, depth[key[2]]))
        for key in cur:
            open_.setdefault(key, r)
    return done


def art_rects(blk, grow=0.0):
    """The run boxes of a block as (corners, depth) in back-view coordinates. A block is a bitmap whose top-left
    corner sits at (u, v), turned 'ang' degrees counter-clockwise (as seen from the back) about that corner."""
    p, c, s = ART_PX, cos(radians(blk['ang'])), sin(radians(blk['ang']))
    out = []
    for c0, r0, nc, nr, d in art_runs(blk['rows'], blk['depth']):
        a0, a1, b0, b1 = c0 * p - grow / 2, (c0 + nc) * p + grow / 2, -(r0 + nr) * p - grow / 2, -r0 * p + grow / 2
        out.append(([(blk['u'] + a * c - b * s, blk['v'] + a * s + b * c) for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))], d))
    return out


def _art_poly_dist(P, Q):
    """Distance between two convex polygons (0 if they overlap)."""
    def sep(A, B):
        for i in range(len(A)):
            (x0, y0), (x1, y1) = A[i], A[i - 1]
            nx, ny = y0 - y1, x1 - x0
            pa, pb = [nx * x + ny * y for x, y in A], [nx * x + ny * y for x, y in B]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return True
        return False
    if not (sep(P, Q) or sep(Q, P)):
        return 0.0

    def pt_seg(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        return ((p[0] - a[0] - t * dx) ** 2 + (p[1] - a[1] - t * dy) ** 2) ** 0.5
    return min(min(pt_seg(p, B[i], B[i - 1]) for p in A for i in range(len(B))) for A, B in ((P, Q), (Q, P)))


def art_gap(a, b):
    """Smallest distance between the pixels of two blocks."""
    return min(_art_poly_dist(P, Q) for P, _ in art_rects(a) for Q, _ in art_rects(b))


def _art_glyph(ch, phi, outward, depth=ART_TEXT_D, r_in=ART_LEGEND_R):
    """One glyph on the legend circle at angle phi (degrees, from +u, about the door centre)."""
    rows = art_text_rows(ch)
    w, h = len(rows[0]) * ART_PX, len(rows) * ART_PX
    n = (cos(radians(phi)), sin(radians(phi)))
    t = (n[1], -n[0]) if outward else (-n[1], n[0])          # reading direction: clockwise on top, counter-clockwise below
    r_top = r_in + h if outward else r_in
    u, v = r_top * n[0] - w / 2 * t[0], ART_DOOR_V + r_top * n[1] - w / 2 * t[1]
    return {'name': ch, 'rows': rows, 'depth': {'#': depth}, 'u': u, 'v': v, 'ang': phi - 90 if outward else phi + 90, 'phi': phi}


def _art_arc(s, mid, outward):
    """s set on the legend circle and centred on angle mid. Each glyph turns the least angle that keeps one pixel
    between its pixels and the previous glyph's (two across a space): spacing by the pixels, not the glyph boxes."""
    sgn, phis, prev, need = (-1 if outward else 1), [], None, ART_PX
    for ch in s:
        if ch == ' ':
            need = 2 * ART_PX
            continue
        phi = 0.0
        if prev is not None:
            lo, hi = 0.0, 30.0
            for _ in range(24):
                m = (lo + hi) / 2
                lo, hi = (lo, m) if art_gap(prev, _art_glyph(ch, prev['phi'] + sgn * m, outward)) >= need else (m, hi)
            phi = prev['phi'] + sgn * hi
        prev = _art_glyph(ch, phi, outward)
        phis.append((ch, phi))
        need = ART_PX
    off = mid - (phis[0][1] + phis[-1][1]) / 2
    return [_art_glyph(ch, phi + off, outward) for ch, phi in phis]


_ART = []


def art_blocks():
    """Every block of the back art in back-view coordinates (computed once)."""
    if _ART:
        return _ART
    used = [c for c in range(len(TUX[0])) if any(r[c] not in '.w' for r in TUX)]
    rows = [r[used[0]:used[-1] + 1].replace('w', '.') for r in TUX if set(r) - set('.w')]
    _ART.append({'name': 'penguin', 'rows': rows, 'depth': ART_TUX_DEPTH, 'u': -len(rows[0]) * ART_PX / 2, 'v': ART_PENGUIN_TOP, 'ang': 0})
    arcs = [_art_arc(s, mid, out) for s, mid, out in ART_LEGEND]
    for arc in arcs:
        _ART.extend(arc)
    top, left, right = arcs
    # separator dots at mid-height of the band, half-way between the top legend and the bottom pair
    for a, b in ((top[0]['phi'], left[0]['phi']), (top[-1]['phi'] + 360, right[-1]['phi'])):
        dot = _art_glyph('.', (a + b) / 2, True, r_in=ART_LEGEND_R + 2 * ART_PX)
        dot['name'] = 'dot'
        _ART.append(dot)
    for s, u, v, ang in ART_PLATES:
        _ART.append({'name': s, 'rows': art_text_rows(s), 'depth': {'#': ART_TEXT_D}, 'u': u, 'v': v, 'ang': ang})
    for u, v, n in ART_RULES:
        _ART.append({'name': 'rule', 'rows': ['#' * n], 'depth': {'#': ART_RULE_D}, 'u': u, 'v': v, 'ang': 0})
    return _ART


def back_art(names=None):
    """Cutting tool for the back art (all blocks, or the named ones), reading correctly from the back."""
    tools = []
    for blk in art_blocks():
        if names is not None and blk['name'] not in names:
            continue
        for pts, d in art_rects(blk):
            cu, cv = sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4
            w = ((pts[1][0] - pts[0][0]) ** 2 + (pts[1][1] - pts[0][1]) ** 2) ** 0.5
            h = ((pts[3][0] - pts[0][0]) ** 2 + (pts[3][1] - pts[0][1]) ** 2) ** 0.5
            # mirrored into the board frame: x = CX - u turns an angle a into -a
            tools.append(Box(w + ART_GROW, h + ART_GROW, d + 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN))
                         .moved(Location((CX - cu, CY + cv, Z_BOTTOM - 0.01), (0, 0, -blk['ang']))))
    if names is None or 'ring' in names:
        ring_cut = Cylinder(ART_RING[1], ART_TEXT_D + 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN)) - \
            Cylinder(ART_RING[0], 1, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((0, 0, -0.1)))
        tools.append(ring_cut.moved(Location((CX, CY + ART_DOOR_V, Z_BOTTOM - 0.01))))
    return Compound(tools)


def maker_mark():
    """The v4rgas of the back art (checks.py measures its clearances)."""
    return back_art(('v4rgas',))


DOOR_R = 10.35
DOOR_GAP = 0.25      # radial, door in its opening (review 1: 0.15 could bind on the first-layer flare)
LUG_R = 11.3
LUG_W = 2.9
LUG_DEG = 8
TWIST = 25
# detent: a 1.0 mm arc spring (+-40 degrees, fixed both ends) at 0 and 180 degrees carries a bump that clicks
# into notches in the opening wall; 0.2 mm interference -> 1.2 % peak strain in the arc
SPRING_R_IN, SPRING_HALF_DEG = 8.6, 40
DETENT_R = 0.45


def door():
    d = Cylinder(DOOR_R, Z_FLOOR_TOP - Z_BOTTOM, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*CELL_C, Z_BOTTOM)))
    for a in (90, 270):
        # body continues up to the lug, which starts 0.2 above the floor (a whole layer in print: 2.2 mm door): its sagging underside can't bind
        # the lug root stays outside the cell radius (CELL_R 10.0), so the lug top (0.01 under the cell bottom) cannot touch the cell
        lug = Box(LUG_W, LUG_R - DOOR_R + 0.3, 0.6, align=(Align.CENTER, Align.MIN, Align.MIN)).moved(Location((0, DOOR_R - 0.3, Z_FLOOR_TOP + 0.2)))
        lug += Box(LUG_W, 0.5, 0.31, align=(Align.CENTER, Align.MIN, Align.MIN)).moved(Location((0, DOOR_R - 0.5, Z_FLOOR_TOP - 0.01)))
        d += lug.moved(Location((0, 0, 0), (0, 0, a - 90))).moved(Location((*CELL_C, 0)))
    d -= Box(12, 2.0, 1.6).moved(Location((*CELL_C, Z_BOTTOM)))      # coin slot 2.0 wide, 0.8 deep (coins are 1.5-2.0 thick)
    d -= extrude(Rectangle(12.6, 2.6).moved(Location((*CELL_C, Z_BOTTOM - 0.01))), 0.31, taper=45)   # 0.3 mm lead-in at the face
    for a in (0, 180):
        slot = Cylinder(DOOR_R - 1.0, 5) - Cylinder(SPRING_R_IN, 5)
        wedge = extrude(Polygon((0, 0), (20 * cos(radians(-SPRING_HALF_DEG)), 20 * sin(radians(-SPRING_HALF_DEG))),
                                (20, 0), (20 * cos(radians(SPRING_HALF_DEG)), 20 * sin(radians(SPRING_HALF_DEG))), align=None), 5, both=True)
        d -= (slot & wedge).moved(Location((0, 0, 0), (0, 0, a))).moved(Location((*CELL_C, Z_BOTTOM)))
        d += Cylinder(DETENT_R, Z_FLOOR_TOP - Z_BOTTOM, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(
            Location((CELL_C[0] + DOOR_R * cos(radians(a)), CELL_C[1] + DOOR_R * sin(radians(a)), Z_BOTTOM)))
    return d


def front(g_dpad=G_DPAD):
    """g_dpad: D-pad hole gap at the plate underside (the checks try a hole that prints small)."""
    shell = outer_front(Z_SEAM, Z_TOP)
    f = shell - outline(O_SKIRT_IN, Z_SEAM - 1, Z_PLATE_BOT)
    f -= bead(0.10, Z_BEAD)                  # groove: the bead plus 0.1 mm
    # clamp ribs onto the board top beside each mounting hole
    for (x, y), (dx, dy, w, l) in (
            (MH['MH1'], (-1, 0, 2.4, 4.6)), (MH['MH2'], (1, 0, 2.4, 4.6)), (MH['MH3'], (0, -1, 2.4, 5.2))):
        if dx:
            xs = (BX0 - O_SKIRT_IN - 0.01, x + 0.45) if dx < 0 else (x - 0.45, BX0 + BW + O_SKIRT_IN + 0.01)
            f += Box(xs[1] - xs[0], w, Z_PLATE_BOT - RIB_Z0, align=(Align.MIN, Align.CENTER, Align.MIN)).moved(Location((xs[0], y, RIB_Z0)))
        else:
            ys = (BY1 - BH - O_SKIRT_IN - 0.01, y + 1.2)
            f += Box(w, ys[1] - ys[0], Z_PLATE_BOT - RIB_Z0, align=(Align.CENTER, Align.MIN, Align.MIN)).moved(Location((x, ys[0], RIB_Z0)))
    # screen window: 0.8 mm margin round the lit area, opening 30 degrees outward (40 left a 0.56 mm web beside the slider slot); a lip lowers the
    # plate round the glass so the screen is not sunk 3 mm deep
    ax, ay, aw, ah = ACTIVE
    lip = Box(aw + 6.0, ah + 6.0, Z_PLATE_BOT - (GLASS_TOP + GLASS_GAP), align=(Align.CENTER, Align.CENTER, Align.MAX)).moved(Location((ax, ay, Z_PLATE_BOT)))
    f += lip
    z0 = GLASS_TOP + GLASS_GAP
    win = extrude(Rectangle(aw + 1.6, ah + 1.6).moved(Location((ax, ay, z0 - 0.01))), Z_TOP - z0 + 0.02, taper=-30)
    f -= win
    # button holes, with a 0.4 mm chamfer on the face (also eats the first-layer flare)
    f -= extrude(cross(DPAD_ARM, DPAD_W, DPAD_R, g_dpad).moved(Location((0, 0, Z_PLATE_BOT - 0.001))), T_PLATE + 0.5, taper=-HOLE_TAPER)
    f -= extrude(cross(DPAD_ARM, DPAD_W, DPAD_R, g_dpad).moved(Location((0, 0, Z_TOP - FACE_CH))), FACE_CH + 0.01, taper=-45)   # widens toward the face
    for k in ('A', 'B'):
        ch = B_FACE_CH if k == 'B' else FACE_CH
        f -= Cylinder(CAP_R[k] + G_CAP, 5).moved(Location((*SW[k], Z_TOP)))
        f -= Cone(CAP_R[k] + G_CAP, CAP_R[k] + G_CAP + ch + 0.01, ch + 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*SW[k], Z_TOP - ch)))
    # buzzer grille
    for i in range(-1, 2):   # 0.7 mm slots at 1.6 mm pitch: 0.9 mm bars
        f -= Box(3.6, 0.7, 5).moved(Location((BUZZER[0], BUZZER[1] + i * 1.6, Z_TOP)))
    # power slider slot and programming slot
    f -= Box(SLOT_W, SLOT_L, 5).moved(Location((LEVER[0], LEVER[1] + SLOT_DY, Z_TOP)))
    f -= extrude(Rectangle(SLOT_W + 2 * FACE_CH, SLOT_L + 2 * FACE_CH).moved(Location((LEVER[0], LEVER[1] + SLOT_DY, Z_TOP + 0.01))), -FACE_CH - 0.01, taper=45)
    # skirt: 0.4 mm lead-in chamfer inside the bottom edge, for the snap bead
    f -= extrude(RectangleRounded(BW + 2 * (O_SKIRT_IN + 0.4), BH + 2 * (O_SKIRT_IN + 0.4), BR + O_SKIRT_IN + 0.4).moved(Location((CX, CY, Z_SEAM - 0.01))), 0.41, taper=45)
    f -= Box(3.0, 8.4, 5).moved(Location((PROG[0], PROG[1], Z_TOP)))
    return f


FACE_CH = 0.25       # 45-degree chamfer on hole edges at the face: eats the first-layer flare
B_FACE_CH = 0.15     # the B hole only: a 0.25 chamfer leaves a 0.69 first-layer web to the D-pad hole, 0.15 gives 0.79
# slot: stem 3.2 + 2.0 of lever travel allowance + 0.3, centred on the switch body (the model shows one end)
SLOT_W, SLOT_L, SLOT_DY = 2.3, 5.5, 0.56   # 2.3: the slider's first-layer flare plus a printed vertical slot (review 2)
STEM_X0, STEM_T = 101.25, 1.8
# Fork lead-in: the fork centre can sit up to 0.59 off the lever (slot offset SLOT_DY plus the stem's travel in the
# slot), and the board goes in face down, so the fork meets the lever blind. (1.6 gap - 1.3 lever) / 2 + 0.5 = +-0.65
# catch window; a 0.3 mm flat tip is left on each 0.8 mm prong.
FORK_LEAD_IN = 0.5


def slider():
    """Profile in the YZ plane, extruded along +x from STEM_X0: prints flat on that face."""
    y0, ly = LEVER[1], LEVER_LEN_Y
    gap = ly + 0.30
    prong = 0.8
    play = 0.2          # vertical play between the carriage and the plate underside
    carriage_t = 0.8    # two perimeters
    lead_in = FORK_LEAD_IN   # 45-degree chamfer on the inside of the prong tips
    z_fork0 = 3.0
    z_bridge = LEVER[2] + 0.2
    y_lo, y_hi = y0 - gap / 2 - prong, y0 + gap / 2 + prong
    sk = Rectangle(y_hi - y_lo, Z_PLATE_BOT - play - z_fork0, align=(Align.MIN, Align.MIN)).moved(Location((y_lo, z_fork0)))
    sk -= Rectangle(gap, z_bridge - z_fork0 + 0.01, align=(Align.CENTER, Align.MIN)).moved(Location((y0, z_fork0 - 0.01)))
    e = 0.01
    for s in (-1, 1):       # fork entry: the fork goes onto the switch lever blind
        yi = y0 + s * gap / 2
        sk -= Polygon((yi + s * (lead_in + e), z_fork0 - e), (yi - s * e, z_fork0 - e), (yi - s * e, z_fork0 + lead_in + e), align=None)
    carriage = Rectangle(SLOT_L + 2.4, carriage_t, align=(Align.CENTER, Align.MIN)).moved(Location((y0, Z_PLATE_BOT - play - carriage_t)))   # longer than the slot: it can't pull through
    stem = Rectangle(y_hi - y_lo, T_PLATE + 0.3, align=(Align.MIN, Align.MIN)).moved(Location((y_lo, Z_PLATE_BOT - play)))
    sk = sk + carriage + stem
    body = extrude(Plane.YZ.offset(STEM_X0) * sk, STEM_T)
    # knob as wide as the stem: the slider goes in from inside, knob first, and the carriage keeps it (review 2)
    knob = Box(STEM_T, 5.0, 1.2, align=(Align.MIN, Align.CENTER, Align.MIN)).moved(Location((STEM_X0, y0, Z_TOP + 0.1)))
    for i in (-1, 0, 1):
        knob -= Box(9, 0.6, 0.8).moved(Location((STEM_X0, y0 + i * 1.3, Z_TOP + 1.3)))
    return body + knob


# Pivot gaps of the three D-pads on the plate. Each lands on a whole 0.2 mm layer from the bed (top down):
# 1 dot = 0.0 (nominal: the pivot just touches the board, so a centre press fires nothing),
# 2 dots = -0.2 (longer pivot: use it if a centre press fires a direction, i.e. the switches sit 0.2 mm tall),
# 3 dots = +0.2 (shorter pivot: use it if the D-pad feels dead or needs a hard press, i.e. the switches sit low).
DPAD_PIVOT_GAPS = (0.0, -0.2, 0.2)


def dpad(variant=0):
    """Rests on the four plungers; the centre pivot stops a centre press before any switch fires."""
    pivot_gap = DPAD_PIVOT_GAPS[variant]
    top = Z_TOP + DPAD_PROUD
    body = extrude(cross(DPAD_ARM, DPAD_W, DPAD_R).moved(Location((0, 0, PLUNGER_TOP))), top - PLUNGER_TOP)
    # rim slopes at 45 degrees so it prints upside down without support
    body += extrude(cross(DPAD_ARM, DPAD_W, DPAD_R, DPAD_RIM).moved(Location((0, 0, PLUNGER_TOP))), DPAD_RIM, taper=45)
    body += Cylinder(1.1, PLUNGER_TOP - PCB_TOP - pivot_gap + 0.01, align=(Align.CENTER, Align.CENTER, Align.MAX)).moved(Location((*DPAD_C, PLUNGER_TOP + 0.01)))
    body = body.chamfer(0.4, None, [e for e in body.edges() if abs(e.center().Z - top) < 1e-3])
    for i in range(variant + 1):            # variant dots on the underside, beside the pivot
        body -= Cylinder(0.45, 0.8).moved(Location((DPAD_C[0] - 1.9 + i * 1.3 * 0 + 0.0, DPAD_C[1] + 1.9 - i * 1.25, PLUNGER_TOP)))
    return body


def button(k):
    top = Z_TOP + CAP_PROUD
    c = Cylinder(CAP_R[k], top - PLUNGER_TOP, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*SW[k], PLUNGER_TOP)))
    c += Cone(CAP_R[k] + RIM, CAP_R[k] - 0.05, RIM + 0.05,   # top sinks into the wall: no knife edge for the mesher
              align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*SW[k], AB_RIM_Z)))
    c = c.chamfer(0.4, None, [e for e in c.edges() if abs(e.center().Z - top) < 1e-3])
    pl = Plane(origin=(SW[k][0], SW[k][1], top), z_dir=(0, 0, 1))
    c -= extrude(pl * Text(k, font_size=3.2, font_style=FontStyle.BOLD), -0.4)
    return c


def print_layout(parts):
    """Each part in its print orientation, resting on z = 0 and centred on the origin."""
    def to_bed(p):
        b = p.bounding_box()
        return p.moved(Location((-b.center().X, -b.center().Y, -b.min.Z)))
    flip = lambda p: p.rotate(Axis.X, 180)
    return {
        'front': to_bed(flip(parts['front'])),                  # face on the bed
        'tray': to_bed(parts['tray']),                          # floor on the bed
        'door': to_bed(parts['door']),                          # outer face (coin slot) on the bed
        'dpad': to_bed(flip(parts['dpad'])),                    # top on the bed
        **{k: to_bed(flip(parts[k])) for k in ('dpad_v1', 'dpad_v2') if k in parts},
        'btn_a': to_bed(flip(parts['btn_a'])),
        'btn_b': to_bed(flip(parts['btn_b'])),
        'slider': to_bed(parts['slider'].rotate(Axis.Y, -90)),  # the x = STEM_X0 side on the bed
    }


def build():
    return {'front': front(), 'tray': tray(), 'door': door(), 'dpad': dpad(),
            'btn_a': button('A'), 'btn_b': button('B'), 'slider': slider()}


# ---- models of what the STEP lacks, for the checks ---------------------------------
def oled_module():
    """GoldenMorning EB096 module on its 2.5 mm header (hardware/footprints.py), in the board frame."""
    hx, hy = 117.78, -61.905
    m = Box(27.5, 27.8, 1.2, align=(Align.CENTER, Align.MAX, Align.MIN)).moved(Location((hx, hy + 2.0, PCB_TOP + 2.5)))
    gy0 = hy + 2.0 - 4.27
    m += Box(26.7, 19.26, 5.65 - 3.7, align=(Align.CENTER, Align.MAX, Align.MIN)).moved(Location((hx, gy0, PCB_TOP + 3.7)))
    m += Box(10.16, 2.54, 2.5, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((hx, hy, PCB_TOP)))
    return m


def coin_cell():
    return Cylinder(CELL_R, 3.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*CELL_C, HOLDER_BOTTOM + 0.4)))
