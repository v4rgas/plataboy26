"""Writes the print plate for the Plataboy 26 case.

  uv run --python 3.12 --with build123d python hardware/case/export.py

Output in hardware/case/out/:
  plataboy26_case_plate.3mf   every part on one 256 mm plate, print orientation (open in Bambu Studio)
  plataboy26_case.step        the assembled case in the board frame, for CAD
  stl/*.stl, plataboy26_case_stl.zip   one STL per part in print orientation, plus PRINT.md (what the printer gets)
The stand (stand.py) prints on the same plate. Its build needs numpy and segno:
  uv run --python 3.12 --with build123d --with numpy --with segno python hardware/case/export.py
The plate carries three D-pads (pivot variants, marked with 1-3 dots underneath) and a spare A, B and slider:
they cost minutes and save a reprint.
"""
import os, shutil, zipfile
from build123d import Location, Mesher, Compound, export_step, export_stl

HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, 'case.py')).read())
exec(open(os.path.join(HERE, 'stand.py')).read())

OUT = os.path.join(HERE, 'out')
os.makedirs(OUT, exist_ok=True)

parts = build()
parts['dpad_v1'], parts['dpad_v2'] = dpad(1), dpad(2)
lay = print_layout(parts)
_sb = stand().bounding_box()
lay['stand'] = stand().moved(Location((-_sb.center().X, -_sb.center().Y, 0)))   # already in print orientation

# plate positions (mm from the plate centre); parts are centred on the origin by print_layout()
PLATE = [
    ('front', 'front', (-26, 18)),
    ('tray', 'tray', (24, 18)),
    ('door', 'door', (-28, -32)),
    ('dpad', 'dpad_1dot_nominal', (-3, -30)),
    ('dpad_v1', 'dpad_2dots_longer_pivot', (21, -30)),
    ('dpad_v2', 'dpad_3dots_shorter_pivot', (45, -30)),
    ('btn_a', 'btn_a', (-16, -52)),
    ('btn_b', 'btn_b', (-4, -52)),
    ('btn_a', 'btn_a_spare', (8, -52)),
    ('btn_b', 'btn_b_spare', (20, -52)),
    ('slider', 'slider', (33, -52)),
    ('slider', 'slider_spare', (46, -52)),
    ('stand', 'stand', (90, 0)),
]
C = 128.0   # P1S plate is 256 x 256 mm
mesher = Mesher()
for key, name, (x, y) in PLATE:
    # lib3mf's validity check rejects a few exact placements of a valid solid; 0.013 mm further it passes
    for nudge in range(6):
        p = lay[key].moved(Location((C + x + 0.013 * nudge, C + y, 0)))
        p.label = name
        try:
            mesher.add_shape(p, linear_deflection=0.01, angular_deflection=0.2)
            break
        except RuntimeError:
            if nudge == 5:
                raise
tmp = os.path.join(OUT, '.plate.tmp.3mf')
mesher.write(tmp)
os.replace(tmp, os.path.join(OUT, 'plataboy26_case_plate.3mf'))

asm = Compound(children=[p for k, p in parts.items() if not k.startswith('dpad_v')])
tmp = os.path.join(OUT, '.case.tmp.step')
export_step(asm, tmp)
os.replace(tmp, os.path.join(OUT, 'plataboy26_case.step'))

# overlap check on the plate: no two parts may touch
placed = [(name, lay[key].moved(Location((x, y, 0)))) for key, name, (x, y) in PLATE]
for i in range(len(placed)):
    for j in range(i + 1, len(placed)):
        d = placed[i][1].distance_to(placed[j][1])
        if d < (5 if 'stand' in (placed[i][0], placed[j][0]) else 3):     # the stand keeps 5 mm
            print('TOO CLOSE', placed[i][0], placed[j][0], round(d, 2))
for name, p in placed:
    b = p.bounding_box()
    if max(abs(b.min.X), abs(b.max.X), abs(b.min.Y), abs(b.max.Y)) > 120:
        print('OFF PLATE', name)
# one STL per part for the printer (Bambu Studio defaults), and the zip that goes to them with PRINT.md
STL_NAMES = {'front': '01_front', 'tray': '02_tray', 'door': '03_door', 'dpad': '04_dpad_1dot_USE_THIS',
             'dpad_v1': '05_dpad_2dots_variant', 'dpad_v2': '06_dpad_3dots_variant',
             'btn_a': '07_button_A_print_x2', 'btn_b': '08_button_B_print_x2', 'slider': '09_slider_print_x2',
             'stand': '10_stand'}
STL_DIR = os.path.join(OUT, 'stl')
os.makedirs(STL_DIR, exist_ok=True)
for key, n in STL_NAMES.items():
    assert abs(lay[key].bounding_box().min.Z) < 1e-3, (key, 'not on the bed', lay[key].bounding_box().min.Z)   # 1e-3: B-rep box tolerance
    export_stl(lay[key], os.path.join(STL_DIR, n + '.stl'), tolerance=0.01, angular_tolerance=0.2)
shutil.copy(os.path.join(HERE, 'PRINT.md'), os.path.join(OUT, 'PRINT.md'))
tmp = os.path.join(OUT, '.stl.tmp.zip')
with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
    for n in STL_NAMES.values():
        z.write(os.path.join(STL_DIR, n + '.stl'), n + '.stl')
    z.write(os.path.join(HERE, 'PRINT.md'), 'PRINT.md')
os.replace(tmp, os.path.join(OUT, 'plataboy26_case_stl.zip'))
print('wrote', os.listdir(OUT))
