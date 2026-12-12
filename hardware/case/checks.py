"""Simulation checks for the Plataboy 26 case. Run after case.py in the same namespace:

  exec(case.py); exec(checks.py)   (the build123d MCP session, or any build123d Python)

Prints one line per check, starting with PASS / FAIL / INFO. Inputs: the board STEP and the
OLED and coin cell models in case.py. All distances in mm.
"""
STEP = '/home/juan/devel/plataboy26/hardware/fab/console_v1.3.step'
try:
    board
except NameError:
    board = import_step(STEP)
aligned_board = align_header(board)
holder = [c for c in aligned_board.children if c.label.startswith('BAT-SMD')][0]
parts = build()
oled, cell = oled_module(), coin_cell()
results = []


def report(ok, name, detail):
    tag = 'PASS' if ok is True else 'FAIL' if ok is False else 'INFO'
    results.append((tag, name))
    print(tag, name, detail)


def vol(a, b):
    i = a & b
    return i.volume if i is not None else 0.0


# Check access above the pin tips too. A recessed pin can be covered without
# colliding with the front. Use the board model independently of PROG.
h2 = next(c for c in aligned_board.children if c.label.startswith('HDR-M-2.54_1x3'))
h2_bounds = h2.bounding_box()
access = Box(h2_bounds.size.X, h2_bounds.size.Y, Z_TOP + 1,
             align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(
                 Location((h2_bounds.center().X, h2_bounds.center().Y, 0)))
blocked_h2 = vol(parts['front'], access)
report(blocked_h2 < 0.001, 'front exposes all three H2 pins', f'{blocked_h2:.3f} mm³ blocked')

# 1. nothing intrudes into the board, the OLED module or the cell
inner = [(c.label, c) for c in aligned_board.children] + [('OLED', oled), ('CELL', cell)]
for n, p in parts.items():
    hits = [(lab, round(vol(p, c), 3)) for lab, c in inner if vol(p, c) > 0.05]
    report(not hits, f'{n}: no overlap with board parts', hits or '')
names = list(parts)
for i in range(len(names)):
    for j in range(i + 1, len(names)):
        v = vol(parts[names[i]], parts[names[j]])
        report(v < 0.05, f'{names[i]} vs {names[j]}: no overlap', round(v, 3))

# 2. clearances that carry tolerance
report(parts['front'].distance_to(oled) >= 1.0, 'front to OLED >= 1.0 (hand-soldered module)', round(parts['front'].distance_to(oled), 3))
report(parts['slider'].distance_to(oled) >= 0.5, 'slider to OLED >= 0.5', round(parts['slider'].distance_to(oled), 3))
report(parts['door'].distance_to(holder) >= 0.3, 'door to cell holder >= 0.3', round(parts['door'].distance_to(holder), 3))
report(parts['dpad'].distance_to(parts['btn_b']) >= 0.4, 'D-pad to B cap >= 0.4', round(parts['dpad'].distance_to(parts['btn_b']), 3))
report(BEAD - G_SKIRT >= 0.25, 'snap interference 0.25-0.4', round(BEAD - G_SKIRT, 3))

# 3. D-pad: rock about the pivot tip; find where it first touches the shell
pivot_tip = Vector(DPAD_C[0], DPAD_C[1], PCB_TOP)


def press(dp, ax, th, drop):
    out = {}
    for k in ('UP', 'DOWN', 'LEFT', 'RIGHT'):
        pt = Vertex(SW[k][0], SW[k][1], PLUNGER_TOP).moved(Location((0, 0, -drop))).rotate(ax, th)
        out[k] = round(PLUNGER_TOP - pt.Z, 3)
    return out


def first_hit(moved, lo, hi, other):
    """Bisect the smallest parameter in [lo, hi] at which moved(parameter) touches other."""
    for _ in range(16):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if vol(moved(mid), other) > 1e-4 else (mid, hi)
    return hi


# The 6x6 tact switch travels 0.25 mm (+0.2/-0.1), and the games read diagonals (joycal.h). The stop is the arm
# end on the hole wall, so travel follows the hole gap: the printed vertical hole may come out 0.1 mm small.
# limits: (axis, diagonal) travel at the stop
HOLE_SMALL = 0.10
TRAVEL_MIN = {'nominal': (0.40, 0.30), 'hole printed 0.1 small': (0.35, 0.25)}
fronts = {'nominal': parts['front'], 'hole printed 0.1 small': front(G_DPAD - HOLE_SMALL)}
# The spare variants are the nominal one for switches 0.2 mm taller (v1) or shorter (v2): test each at the
# switch height it is meant for, which is the same as testing v0 at nominal height.
for v, gap in enumerate(DPAD_PIVOT_GAPS[:1]):
    dp = dpad(v)
    drop = max(gap, 0.0)
    for case, fr in fronts.items():
        for (nm, a), limit in zip((('axis', (1, 0, 0)), ('diagonal', (1, -1, 0))), TRAVEL_MIN[case]):
            ax = Axis(pivot_tip, Vector(*a).normalized())
            lo = first_hit(lambda th: dp.moved(Location((0, 0, -drop))).rotate(ax, th), 0.0, 6.0, fr) - 6.0 / 2 ** 16
            pr = press(dp, ax, lo, drop)
            pressed = max(pr.values())
            offset = -gap if gap < 0 else 0.0          # dead travel before the pads reach the plungers
            report(pressed - offset >= limit, f'D-pad v{v} (pivot gap {gap}) {nm}, hole {case}: travel at stop >= {limit}',
                   f'stop {lo:.2f} deg, plungers {pr}')
    report(gap <= 0.15 or v > 0, f'D-pad v{v}: centre press moves plungers {max(gap, 0)} (< 0.15 nominal)', '')

# D-pad and caps: each rim is a 45-degree cone, so it lifts until the cone offset equals the hole gap
for nm, lift_max in (('dpad', 0.85), ('btn_a', 0.40), ('btn_b', 0.40)):
    lift = first_hit(lambda dz: parts[nm].moved(Location((0, 0, dz))), 0.0, 2.0, parts['front'])
    report(lift <= lift_max, f'{nm}: lifts <= {lift_max} before the rim stops it', round(lift, 3))
# D-pad and B cap both slid toward each other along the line between them, each to its hole wall
ux, uy = SW['B'][0] - DPAD_C[0], SW['B'][1] - DPAD_C[1]
un = (ux * ux + uy * uy) ** 0.5
slid_dpad = parts['dpad'].moved(Location((G_DPAD * ux / un, G_DPAD * uy / un, 0)))
slid_b = lambda pressed: parts['btn_b'].moved(Location((-G_CAP * ux / un, -G_CAP * uy / un, -pressed)))
for pressed in (0.0, 0.25):    # B travels 0.25 (+0.2) mm, and the rims are 45-degree cones that meet when it drops
    slid = slid_dpad.distance_to(slid_b(pressed))
    report(slid >= 0.05, f'D-pad to B cap, slid toward each other, B pressed {pressed} >= 0.05', round(slid, 3))
# at the full 0.45 the rims may touch; the 45-degree faces only push the D-pad down and away (< 0.07 mm, below actuation), so a faint rub is fine
rub = vol(slid_dpad, slid_b(0.45))
report(rub <= 0.005, 'D-pad to B cap, slid toward each other, B pressed 0.45: rim rub <= 0.005 mm3', round(rub, 5))

# the web between the D-pad hole and the B hole in the first layer on the bed (face down), for the print notes (grille bars: 0.9).
# It is set by the 8-degree hole taper and the B cap chamfer; the D-pad face chamfer does not reach it (0.0 to 0.25 give the same web)
slab = Box(30, 30, 0.02).moved(Location(((DPAD_C[0] + SW['B'][0]) / 2, (DPAD_C[1] + SW['B'][1]) / 2, Z_TOP - 0.1)))
voids = (slab - parts['front']).solids()
void_at = lambda xy: min(voids, key=lambda s: s.distance_to(Vertex(xy[0], xy[1], Z_TOP - 0.1)))
web = void_at(DPAD_C).distance_to(void_at(SW['B']))
report(web >= 0.78, 'front: web between the D-pad hole and the B hole in the first layer >= 0.78', round(web, 3))

# snap beads must keep clear of the corner curves: the skirt flexes as a plate between them
for nm, box, straight in (('short side', Box(BW + 20, 6, 10).moved(Location((CX, BY1 + O_TRAY_OUT, Z_BEAD))), BW - 2 * BR),
                          ('long side', Box(6, BH + 20, 10).moved(Location((BX0 + BW + O_TRAY_OUT, CY, Z_BEAD))), BH - 2 * BR)):
    span = (bead(0, Z_BEAD) & box).bounding_box()
    length = span.size.X if nm == 'short side' else span.size.Y
    report((straight - length) / 2 >= 3.0, f'snap bead, {nm}: >= 3 mm short of the corner curve', round((straight - length) / 2, 2))

# each bead span ramps to 0 at its ends (a square end loads the skirt with a 0.3 mm step); full height inside
for nm, tip, mid in (('short side', Box(0.5, 6, 10).moved(Location((CX + (BW - 14) / 2 - 0.25, BY1 + O_TRAY_OUT + 2, Z_BEAD))), Box(3, 6, 10).moved(Location((CX, BY1 + O_TRAY_OUT + 2, Z_BEAD)))),
                     ('long side', Box(6, 0.5, 10).moved(Location((BX0 + BW + O_TRAY_OUT + 2, CY + (BH - 20) / 2 - 0.25, Z_BEAD))), Box(6, 3, 10).moved(Location((BX0 + BW + O_TRAY_OUT + 2, CY, Z_BEAD))))):
    wall = (BY1 + O_TRAY_OUT) if nm == 'short side' else (BX0 + BW + O_TRAY_OUT)
    tip_b, mid_b = (bead(0, Z_BEAD) & tip).bounding_box(), (bead(0, Z_BEAD) & mid).bounding_box()
    h_tip = (tip_b.max.Y if nm == 'short side' else tip_b.max.X) - wall
    h_mid = (mid_b.max.Y if nm == 'short side' else mid_b.max.X) - wall
    report(h_tip <= BEAD * 0.5 / BEAD_RAMP + 0.02 and h_mid >= BEAD - 0.01, f'snap bead, {nm}: height ramps to 0 at the end, full {BEAD} inside', f'tip {h_tip:.3f}, middle {h_mid:.3f}')

# clamp ribs start on a whole layer: face down, the rib bottom is Z_TOP - z above the bed
rib = parts['front'] & Box(2, 2, Z_PLATE_BOT - PCB_TOP + 1, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((MH['MH1'][0] - 2, MH['MH1'][1], PCB_TOP - 1)))
layers = (Z_TOP - rib.bounding_box().min.Z) / 0.2
report(abs(layers - round(layers)) < 1e-6, 'front: clamp rib bottom on a whole 0.2 mm layer', round(layers, 3))

# the plate 3mf must be the current design: compare part volumes with build() (run export.py after the last edit)
PLATE_3MF = '/home/juan/devel/plataboy26/hardware/case/out/plataboy26_case_plate.3mf'
plate_parts = {'front': parts['front'], 'tray': parts['tray'], 'door': parts['door'], 'dpad_1dot_nominal': dpad(0),
               'dpad_2dots_longer_pivot': dpad(1), 'dpad_3dots_shorter_pivot': dpad(2), 'btn_a': parts['btn_a'],
               'btn_b': parts['btn_b'], 'btn_a_spare': parts['btn_a'], 'btn_b_spare': parts['btn_b'],
               'slider': parts['slider'], 'slider_spare': parts['slider']}
try:
    from build123d import Mesher
    meshed = {s.label: s.volume for s in Mesher().read(PLATE_3MF)}
except Exception as e:
    meshed = {}
    report(False, 'plate 3mf readable', repr(e))
stale = {n: (round(meshed.get(n, 0.0), 1), round(p.volume, 1)) for n, p in plate_parts.items()
         if abs(meshed.get(n, 0.0) - p.volume) > 0.01 * p.volume}
report(not stale and bool(meshed), 'plate 3mf volumes match build() within 1 % (3mf, case.py)', stale or '')

# 4. door: lugs clear the holder through the twist; only the detent bumps meet the tray
for ang in (0, 10, 20, TWIST):
    d = parts['door'].rotate(Axis((CELL_C[0], CELL_C[1], 0), (0, 0, 1)), ang)
    report(d.distance_to(holder) >= 0.3, f'door at {ang} deg clears holder', round(d.distance_to(holder), 3))
    report(None, f'door at {ang} deg overlap with tray (detent springs only)', round(vol(d, parts['tray']), 3))

# the bayonet lugs stop on both sides of the notch: the door turns TWIST degrees and no further, and drops in at 0
lug_ring = Cylinder(LUG_R + 1, 1) - Cylinder(DOOR_R + 0.1, 1)
lugs = parts['door'] & lug_ring.moved(Location((*CELL_C, Z_FLOOR_TOP + 0.5)))
for sign, ang in ((1, 0), (1, TWIST), (1, TWIST + 12), (-1, 0), (-1, 3), (-1, TWIST)):
    v = vol(lugs.rotate(Axis((CELL_C[0], CELL_C[1], 0), (0, 0, 1)), sign * ang), parts['tray'])
    free = ang <= (TWIST if sign > 0 else 3)
    report((v < 0.01) == free, f'door lugs at {sign * ang} deg: {"free" if free else "blocked by a stop"}', round(v, 3))

# the door stops must stay clear of the cell holder's retainer arms (a holder placed 0.2 mm off must not land on one)
stops = parts['tray'] & (Cylinder(LUG_R + 3, 0.99, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Cylinder(DOOR_R + 0.05, 1)).moved(Location((*CELL_C, Z_FLOOR_TOP + 0.01)))
report(stops.distance_to(holder) >= 0.3, 'door stops >= 0.3 from the cell holder', round(stops.distance_to(holder), 3))
# a stop is pushed sideways by the lug and prints upright, so its bending stress falls with the square of its radial length:
# the radial length must be >= 2.2 (a 1.25 mm stop reached 27 MPa under a firm coin twist, PLA interlayer strength)
stop_len = min(s.volume for s in stops.solids()) / (0.8 * 0.99)     # the narrowest stop is 0.8 wide, 0.99 tall in this slice
report(stop_len >= 2.2, 'door stops: radial length >= 2.2 (printed upright, bent across the layers)', round(stop_len, 3))

# the lugs sit at most 0.15 mm above the floor top, so the door cannot move in and out
lug_tip = parts['door'] & (Cylinder(LUG_R + 1, 1) - Cylinder(DOOR_R + 0.3, 1)).moved(Location((*CELL_C, Z_FLOOR_TOP + 0.5)))
lug_z = lug_tip.bounding_box().min.Z - Z_FLOOR_TOP
report(lug_z <= 0.2 + 1e-6, 'door lugs: <= 0.2 above the floor top (no axial play)', round(lug_z, 3))
# the lug underside prints as a flat overhang: it must be on a whole layer, and above the floor so sag cannot bind
report(lug_z >= 0.2 - 1e-6, 'door lugs: >= 0.2 above the floor top (sag clearance)', round(lug_z, 3))

# the clamp ribs rest on the board top: no gap for the board to rattle
rib_gap = rib.bounding_box().min.Z - PCB_TOP
report(rib_gap <= 0.05, 'front: clamp ribs rest on the board top (gap <= 0.05)', round(rib_gap, 3))

# the pry notches cut clean through the tray base: no skin thinner than a layer at the bed
for y, al in ((BY1 + O_OUT + 0.01, -1), (BY1 - BH - O_OUT - 0.01, 1)):
    skin = parts['tray'] & Box(4.0, 1.0, 0.1, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((CX, y + al * 0.6, Z_BOTTOM)))
    report(skin.volume < 0.001 if skin else True, f'pry notch at y={y:.1f}: open to the bed (no skin)', round(skin.volume if skin else 0.0, 4))

# the slider fork goes onto the switch lever blind and the fork centre can sit 0.59 off it: the mouth of the fork (measured
# 0.01 above the prong tips, where the lead-in is widest) must catch the lever from +-0.62 off centre
sl = parts['slider']
fz = sl.bounding_box().min.Z + 0.01
prongs = sorted((sl & Box(5, 30, 0.01).moved(Location((STEM_X0 + 0.9, LEVER[1], fz)))).solids(), key=lambda s: s.center().Y)
mouth = prongs[-1].bounding_box().min.Y - prongs[0].bounding_box().max.Y + 0.02    # +0.02: the chamfer is 0.01 narrower each side at fz
window = (mouth - LEVER_LEN_Y) / 2
report(len(prongs) == 2 and window >= 0.62, 'slider fork: catch window >= +-0.62 around the lever', round(window, 3))

# the pry notch must not touch the maker mark (nor a 0.4 mm print-error margin round it)
mark_gap = maker_mark().distance_to(pry_notches())
report(mark_gap >= 0.4, 'maker mark to pry notch >= 0.4', round(mark_gap, 3))
mark_door = maker_mark().distance_to(Cylinder(DOOR_R + DOOR_GAP, 10).moved(Location((*CELL_C, Z_BOTTOM))))
report(mark_door >= 0.5, 'maker mark to door opening >= 0.5', round(mark_door, 3))

# the door lugs must clear the cell by distance: the overlap volume of a 0.15 mm graze is under the 0.05 mm3 check limit
report(parts['door'].distance_to(cell) > 0.02, 'door (lugs) to coin cell: clear by distance > 0.02', round(parts['door'].distance_to(cell), 3))

# lead-ins for blind assembly: the wall rim is chamfered inside, the pin tips are chamfered
rim_w = lambda z: (parts['tray'] & Box(2, 3, 0.01).moved(Location((CX, BY1 + O_TRAY_IN + 0.6, z)))).bounding_box().size.Y
report(rim_w(Z_TRAY_TOP - 0.02) <= T_TRAY - RIM_LEAD_IN + 0.06 and abs(rim_w(Z_TRAY_TOP - 1.0) - T_TRAY) < 0.02,
       'tray wall rim: inner top edge has the lead-in chamfer', f'{rim_w(Z_TRAY_TOP - 0.02):.3f} at the top, {rim_w(Z_TRAY_TOP - 1.0):.3f} below')
pin_w = lambda z: (parts['tray'] & Box(2.4, 2.4, 0.01).moved(Location((*MH['MH1'], z)))).bounding_box().size.X
report(pin_w(Z_TRAY_TOP - 0.02) <= 2 * (0.95 - PIN_TIP_CH) + 0.06 and abs(pin_w(Z_TRAY_TOP - 1.0) - 1.9) < 0.02,
       'locating pin: tip chamfered', f'{pin_w(Z_TRAY_TOP - 0.02):.3f} at the tip, {pin_w(Z_TRAY_TOP - 1.0):.3f} below')

# 5. printability in print orientation
lay = print_layout(parts)
for n, p in lay.items():
    b = p.bounding_box()
    report(b.min.Z > -1e-6 and b.max.Z < 256, f'{n}: on the bed, fits P1S', f'{b.size.X:.1f} x {b.size.Y:.1f} x {b.size.Z:.1f}')

# every part's height and every flat downward face (> 0.3 mm2) is on a whole 0.2 mm layer in its print orientation:
# the slicer rounds a half-layer face to either neighbour and the result is not predictable
whole = lambda z: abs(z - round(z / 0.2) * 0.2) < 0.015     # 0.015 mm: the pivot tip of the D-pad sits 0.01 under a layer line
for n, p in print_layout({**parts, 'dpad_v1': dpad(1), 'dpad_v2': dpad(2)}).items():
    b = p.bounding_box()
    off = [round(f.center().Z, 3) for f in p.faces() if f.center().Z > 0.01 and f.area > 0.3 and f.normal_at().Z < -0.99 and not whole(f.center().Z)]
    report(whole(b.max.Z) and not off, f'{n}: height and flat downward faces on whole 0.2 mm layers',
           f'height {b.max.Z:.3f}, off-layer faces at z {sorted(set(off))}')

# 6. display stand (stand.py): fit with and without the case, stability, cell pocket, underside QR, printability
try:
    stand
except NameError:
    exec(open('/home/juan/devel/plataboy26/hardware/case/stand.py').read())
import numpy as np
st = stand()
report(st.is_valid and len(st.solids()) == 1, 'stand: one valid solid', f'{len(st.solids())} solid(s)')
sb = st.bounding_box()
report(abs(sb.min.Z) < 1e-3 and sb.max.X - sb.min.X < 256 and sb.max.Y - sb.min.Y < 256, 'stand: on the bed, fits P1S',
       f'{sb.size.X:.1f} x {sb.size.Y:.1f} x {sb.size.Z:.1f}')
report(whole(sb.max.Z), 'stand: height on a whole 0.2 mm layer', round(sb.max.Z, 3))

# both seated poses with the real geometry: no overlap, contact only where intended
case_parts = {k: p.moved(seat_case) for k, p in parts.items()}
for k, p in case_parts.items():
    report(vol(st, p) < 0.01, f'stand, cased: no overlap with {k}', round(vol(st, p), 4))
report(st.distance_to(case_parts['tray']) < 0.02, 'stand, cased: the tray back rests on the stand (gap < 0.02)', round(st.distance_to(case_parts['tray']), 4))
for k in ('dpad', 'btn_a', 'btn_b', 'slider'):     # the door is flush with the tray back, which rests on the stand
    d = st.distance_to(case_parts[k])
    report(d >= 1.0, f'stand, cased: {k} clear by >= 1.0', round(d, 3))
bare = [(c.label, c.moved(seat_bare)) for c in aligned_board.children] + [('OLED', oled.moved(seat_bare)), ('CELL', cell.moved(seat_bare))]
for lab, p in bare:
    v = vol(st, p)
    if lab == 'console_PCB':
        report(v < 0.01 and st.distance_to(p) < 0.02, 'stand, bare: the PCB sits in the slot (touching, no overlap)', f'overlap {v:.4f}, gap {st.distance_to(p):.4f}')
    else:
        d = st.distance_to(p)
        if d < 0.3:
            report(False, f'stand, bare: {lab} clear by >= 0.3', round(d, 3))
report(min(st.distance_to(p) for lab, p in bare if lab != 'console_PCB') >= 0.3, 'stand, bare: every component >= 0.3 from the stand',
       round(min(st.distance_to(p) for lab, p in bare if lab != 'console_PCB'), 3))
# nothing covers the screen, the buttons, the slider or the programming slot: their keep-outs, extruded 60 mm out of the face
ax, ay, aw, ah = ACTIVE
keep = {'screen': Box(aw, ah, 60, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((ax, ay, GLASS_TOP))),
        'D-pad': Box(20, 20, 60, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*DPAD_C, PLUNGER_TOP))),
        'A, B': Part() + [Cylinder(6.0, 60, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*SW[k], PLUNGER_TOP))) for k in ('A', 'B')],
        'slider': Box(6, 10, 60, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((LEVER[0], LEVER[1], LEVER[2]))),
        'programming slot': Box(4, 10, 60, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*PROG, PCB_TOP)))}
for pose_name, pose in (('cased', seat_case), ('bare', seat_bare)):
    blocked = {k: round(vol(st, v.moved(pose)), 3) for k, v in keep.items()}
    report(all(b < 0.01 for b in blocked.values()), f'stand, {pose_name}: screen, buttons, slider and programming slot uncovered', blocked)

# static stability: console + stand centre of mass over the footprint, >= 10 mm from its edges (no press: the user
# does not play on the stand). Masses: PLA 1.24 g/cm3 (stand at 30 % effective fill), board 12 g, cell 3 g.
com = lambda s: np.array(tuple(s.center()))
m_stand = st.volume * 1.24e-3 * 0.3
pcb = [p for lab, p in bare if lab == 'console_PCB'][0]
for pose_name, items in (('cased', [(p.volume * 1.24e-3, com(p)) for p in case_parts.values()] + [(15.0, com(pcb.moved(seat_bare.inverse() * seat_case)))]),
                         ('bare', [(15.0, com(pcb))])):
    m = m_stand + sum(a for a, _ in items)
    c = (m_stand * com(st) + sum(a * b for a, b in items)) / m
    margin = min(c[1] - Y_FRONT, Y_BACK - c[1], STAND_W / 2 - abs(c[0]))
    report(bool(margin >= 10.0), f'stand, {pose_name}: centre of mass >= 10 mm inside the footprint', f'{m:.0f} g at y {c[1]:.1f}, margin {margin:.1f}')
# the console's own weight keeps it on the rest: its centre of mass lies behind the ledge's front contact
cy_case = (sum(p.volume * com(p)[1] for p in case_parts.values())) / sum(p.volume for p in case_parts.values())
report(bool(cy_case > rest_pt(0, SLOT_N0)[0]), 'stand, cased: console centre of mass behind the ledge contact (leans back)', round(cy_case, 2))

# cell pocket: a CR2032 (20.0 x 3.2) fits the bore, the ribs grip it, its top stays under the rim and the notch reaches under it
cell_spare = Cylinder(10.0, 3.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*POCKET_C, POCKET_FLOOR)))
grip = vol(st, cell_spare)
report(0.0 < grip < 3.0, 'stand pocket: the ribs grip the cell (small interference)', round(grip, 3))
report(vol(st, Cylinder(9.8, 3.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((*POCKET_C, POCKET_FLOOR)))) < 1e-3,
       'stand pocket: cell 0.2 smaller fits freely', '')
report(POCKET_FLOOR + 3.2 <= POCKET_RIM and st.bounding_box().max.Z > POCKET_RIM, 'stand pocket: cell top under the rim', POCKET_RIM - POCKET_FLOOR - 3.2)
report(NOTCH_FLOOR < POCKET_FLOOR and whole(NOTCH_FLOOR) and whole(POCKET_FLOOR) and NOTCH_FLOOR - UNDER_DEPTH >= 0.8 - 1e-9,
       'stand pocket: notch below the cell, on layers, >= 0.8 over the deboss', NOTCH_FLOOR)

# printability from the mesh in print orientation: downward faces steeper than 45 degrees only as flat deboss ceilings
# on a whole layer, or as strips narrower than one extrusion (0.4 mm)
v3, t3 = st.tessellate(0.02, 0.2)
V3 = np.array([[p.X, p.Y, p.Z] for p in v3]); tri = V3[np.array(t3)]
nr = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); ar = np.linalg.norm(nr, axis=1) / 2
nr /= np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-12)
zc = tri[:, :, 2].mean(1)
flat = nr[:, 2] < -0.999
steep = (nr[:, 2] < -np.cos(np.radians(45)) - 0.01) & ~flat & (ar > 1e-6)
strip = ar[steep].sum() / STAND_W
report(bool(strip < 0.4), 'stand: overhangs <= 45 degrees (rest narrower than one extrusion)', f'{strip:.3f} mm wide in total')
ceil_z = sorted({round(z, 3) for z in zc[flat & (zc > 0.01)]})
report(all(whole(z) for z in ceil_z), 'stand: flat downward faces on whole layers (deboss ceilings)', ceil_z)
# islands and thin walls from slices: every layer's material sits on the layer below
sl = lambda z: st & Box(400, 400, 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(Location((0, 0, z)))
islands = []
for z in np.arange(0.3, sb.max.Z, 0.2):
    lo, hi = sl(z - 0.2), sl(z)
    for s in hi.solids():
        if not any(s.distance_to(t) < 0.25 for t in lo.solids()):
            islands.append(round(float(z), 1))
report(not islands, 'stand: no islands (each slice piece within 0.25 of the slice below)', islands[:5])
first = sl(0.1).area / 0.01 / 2
report(first > 2000, 'stand: first-layer area for bed adhesion', f'{first:.0f} mm2')

# underside QR decodes from a render of the bed face (white material: depth shading and low raking light)
try:
    import cv2, zxingcpp
    res = 10
    x0, x1, y0, y1 = sb.min.X, sb.max.X, sb.min.Y, sb.max.Y
    W, H = int((x1 - x0) * res), int((y1 - y0) * res)
    hm = np.full((H, W), 5.0)
    for P in tri[(tri[:, :, 2].min(1) < 1.0)]:
        px, py = (x1 - P[:, 0]) * res, (y1 - P[:, 1]) * res        # seen from below: x mirrored, +y up
        a0, a1 = max(0, int(px.min())), min(W - 1, int(np.ceil(px.max())))
        b0, b1 = max(0, int(py.min())), min(H - 1, int(np.ceil(py.max())))
        if a1 < a0 or b1 < b0:
            continue
        X, Y = np.meshgrid(np.arange(a0, a1 + 1) + .5, np.arange(b0, b1 + 1) + .5)
        d = (py[1] - py[2]) * (px[0] - px[2]) + (px[2] - px[1]) * (py[0] - py[2])
        if abs(d) < 1e-12:
            continue
        l1 = ((py[1] - py[2]) * (X - px[2]) + (px[2] - px[1]) * (Y - py[2])) / d
        l2 = ((py[2] - py[0]) * (X - px[2]) + (px[0] - px[2]) * (Y - py[2])) / d
        m = (l1 >= -1e-6) & (l2 >= -1e-6) & (1 - l1 - l2 >= -1e-6)
        z = l1 * P[0, 2] + l2 * P[1, 2] + (1 - l1 - l2) * P[2, 2]
        sub = hm[b0:b1 + 1, a0:a1 + 1]
        sub[m] = np.minimum(sub[m], z[m])
    hm = np.minimum(hm, 1.0)
    renders = {'depth': ((1 - np.clip(hm / UNDER_DEPTH, 0, 1)) * 200 + 40).astype(np.uint8)}
    for el in (10, 20):
        t = np.tan(np.radians(el))
        shadow = np.zeros(hm.shape, bool)
        for k in range(1, int(UNDER_DEPTH / t * res) + 2):
            shadow |= np.roll(hm, -k, axis=1) < hm - k / res * t - 1e-6
        lit = 235 - 60 * np.clip(hm / UNDER_DEPTH, 0, 1)            # recess ceilings see less of the room (occlusion)
        renders[f'raking {el} deg'] = cv2.GaussianBlur(np.where(shadow, 60, lit).astype(np.float32), (0, 0), 1.0).astype(np.uint8)
    for nm, img in renders.items():
        got = [r.text for r in zxingcpp.read_barcodes(img)] + [cv2.QRCodeDetector().detectAndDecode(img)[0]]
        # the depth render must decode; the raking renders are a crude shadow model (no bounce light), reported only
        report((URL in got) if nm == 'depth' else None, f'stand underside QR decodes from the {nm} render', got)
except ImportError as e:
    report(False, 'stand underside QR decode (needs opencv-python-headless and zxing-cpp)', repr(e))

# ---- back art (MONEDA): whole layers, clearances, feature widths, bridge spans, meshing ----------------------------
import numpy as _np
tray_p = parts['tray']
art_faces = [f for f in tray_p.faces() if f.geom_type == GeomType.PLANE and f.normal_at().Z < -0.99
             and Z_BOTTOM + 0.005 < f.center().Z < Z_BOTTOM + 0.79]
art_z = sorted({round(f.center().Z - Z_BOTTOM, 3) for f in art_faces})
report(bool(art_z) and all(abs(z / 0.2 - round(z / 0.2)) < 1e-3 and z <= 0.6 + 1e-6 for z in art_z),
       'back art: recess ceilings on whole 0.2 mm layers, <= 0.6 deep', art_z)
bed = max((f for f in tray_p.faces() if f.geom_type == GeomType.PLANE and f.normal_at().Z < -0.99
           and abs(f.center().Z - Z_BOTTOM) < 1e-3), key=lambda f: f.area)
door_w = [w for w in bed.inner_wires() if w.bounding_box().min.X < CELL_C[0] < w.bounding_box().max.X
          and w.bounding_box().min.Y < CELL_C[1] < w.bounding_box().max.Y]
art_tool = back_art()
cl_door = art_tool.distance_to(door_w[0]) if len(door_w) == 1 else 0.0
cl_edge = art_tool.distance_to(bed.outer_wire())        # the flat bed face ends at the edge chamfer and the pry notches
report(cl_door >= 1.0, 'back art: >= 1.0 from the door opening, lug and detent notches', round(cl_door, 3))
report(cl_edge >= 1.0, 'back art: >= 1.0 from the edge chamfer and the pry notches', round(cl_edge, 3))
report(art_tool.distance_to(pry_notches()) >= 1.0, 'back art: >= 1.0 from the pry notch cuts', round(art_tool.distance_to(pry_notches()), 3))
# feature widths: pixels >= 0.8 inside each block, no corner-only touches, >= 0.8 between blocks and to the ring
blocks = art_blocks()
corner = [b['name'] for b in blocks for r in range(len(b['rows']) - 1) for c in range(len(b['rows'][0]) - 1)
          if (lambda a, bb, d, e: (a and e and not bb and not d) or (bb and d and not a and not e))(
              *(b['rows'][r + i][c + j] in b['depth'] for i, j in ((0, 0), (0, 1), (1, 0), (1, 1))))]
report(ART_PX - ART_GROW >= 0.8 and not corner, 'back art: strokes and gaps inside each block >= 0.8, no corner-only touches',
       f'pixel {ART_PX}, raised gap {ART_PX - ART_GROW:.2f}, corner touches {corner}')
near = []
for i in range(len(blocks)):
    for j in range(i + 1, len(blocks)):
        g = art_gap(blocks[i], blocks[j]) - ART_GROW
        if g < 2.0:
            near.append((round(g, 3), blocks[i]['name'], blocks[j]['name']))
ring_gap = min(min(((p[0] + q[0]) / 2) ** 2 + ((p[1] + q[1]) / 2 - ART_DOOR_V) ** 2 for p, q in zip(P, P[1:] + P[:1])) ** 0.5
               for b in blocks for P, _ in art_rects(b)) - ART_RING[1] - ART_GROW / 2
near.sort()
report(near[0][0] >= 0.8 - 1e-6 and ring_gap >= 0.8, 'back art: raised gaps between blocks >= 0.8 and to the ring',
       f'closest {near[0]}, ring {ring_gap:.3f}')
# bridge span: the widest circle in any recess (the layer above bridges it), from each block's pixels at 0.1 mm
def _span(rows, keys):
    m = _np.array([[ch in keys for ch in r] for r in rows]).repeat(8, 0).repeat(8, 1)
    m = _np.pad(m, 1)
    ins, out = _np.argwhere(m), _np.argwhere(~m)
    best = 0.0
    for k in range(0, len(ins), 2000):
        d = ((ins[k:k + 2000, None, :] - out[None, :, :]) ** 2).sum(-1).min(1)
        best = max(best, float(d.max()) ** 0.5)
    return 2 * best * ART_PX / 8
spans = {b['name']: round(_span(b['rows'], set(b['depth'])), 2) for b in blocks if b['name'] in ('penguin', 'MODEL', 'v4rgas', 'B', 'rule')}
report(max(spans.values()) <= 8.0, 'back art: recess bridge span <= 8 mm', spans)
# the tray meshes on its own (3mf round trip) with the art cut
try:
    import tempfile, os as _os
    _m = Mesher()
    _tp = print_layout({'tray': tray_p})['tray']
    _m.add_shape(_tp, linear_deflection=0.01, angular_deflection=0.2)
    _f = _os.path.join(tempfile.mkdtemp(), 'tray.3mf')
    _m.write(_f)
    _v = sum(s.volume for s in Mesher().read(_f))
    report(abs(_v - _tp.volume) < 0.005 * _tp.volume and tray_p.is_valid and len(tray_p.solids()) == 1,
           'tray: one valid solid, meshes to 3mf within 0.5 % volume', f'{_v:.1f} vs {_tp.volume:.1f}')
except Exception as e:
    report(False, 'tray: meshes to 3mf', repr(e))

print('SUMMARY', sum(1 for t, _ in results if t == 'PASS'), 'pass,', sum(1 for t, _ in results if t == 'FAIL'), 'fail')
