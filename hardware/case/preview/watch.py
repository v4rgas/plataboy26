"""Rebuild case.glb (and stand.glb) whenever ../case.py, ../stand.py or ../stand_topo.* change.
Run: uv run --python 3.12 --with build123d --with trimesh python watch.py

If stand.py is missing, the released quick-stand STL (STL_FALLBACK) is shown instead, with a built-in
seated pose; as soon as stand.py exists and builds, it replaces the STL.

The stand is optional. stand.py is exec'd after case.py in a copy of case.py's namespace; the stand
builder is discovered by name (see find_stand). A stand failure never blocks the case preview: it is
reported as 'stand_error' in version.json.
"""
import json, os, re, time, traceback
from pathlib import Path
from build123d import Compound, Color, Location, Plane, Shape, import_step, export_gltf

HERE = Path(__file__).resolve().parent
CASE = HERE.parent / 'case.py'
STAND = HERE.parent / 'stand.py'
STEP = HERE.parent.parent / 'fab' / 'console_v1.3.step'
COLORS = {'front': 'steelblue', 'tray': 'orange', 'door': 'tomato', 'dpad': 'gray',
          'btn_a': 'gold', 'btn_b': 'orchid', 'slider': 'mediumseagreen'}
STAND_COLOR = 'darkcyan'
STL_FALLBACK = HERE.parent / 'release_v1' / 'stand_quick' / '10_stand.stl'  # mm, base z=0, front lip y=0
# Case-part bounds (mm, case.py frame): the lowest edge when leaning is the front part's back-bottom edge
# (y=-118.7, z=-6.6), x centre 117.8.
CASE_BACK_BOTTOM = (117.8, -118.7, -6.6)
LEAN_DEG = 60.0          # case leans back from horizontal
LEDGE_Y, LEDGE_Z = 24.0, 3.0   # where that edge rests on the stand ledge (y 3-27, z 3)
STAND_X_CENTRE = 25.0
BUILDER_NAMES = ['stand', 'build_stand', 'make_stand', 'create_stand', 'stand_part', 'display_stand',
                 'build_display_stand', 'make_display_stand']


def atomic(path, write):
    tmp = path.with_name(path.name + '.tmp')
    write(tmp)
    os.replace(tmp, path)


def write_json(obj):
    atomic(HERE / 'version.json', lambda t: t.write_text(json.dumps(obj)))


def run_file(path, ns):
    exec(compile(path.read_text(), str(path), 'exec'), ns)


def build_case_glb(ns, board):
    kids = []
    for name, part in ns['build']().items():
        p = part
        p.label = name
        p.color = Color(COLORS.get(name, 'lightgray'))
        kids.append(p)
    b = ns['align_header'](board)
    b.label = 'board'
    b.color = Color(0.05, 0.28, 0.12)
    kids.append(b)
    asm = Compound(children=kids, label='case')
    atomic(HERE / 'case.glb', lambda t: export_gltf(asm, str(t), binary=True))


def as_shapes(obj):
    if isinstance(obj, Shape):
        return [obj]
    if isinstance(obj, dict):
        out = []
        for v in obj.values():
            out += as_shapes(v)
        return out
    if isinstance(obj, (list, tuple)):
        out = []
        for v in obj:
            out += as_shapes(v)
        return out
    raise TypeError(f'stand builder returned {type(obj).__name__}, expected a Part/Shape')


def find_stand(sns, case_ns):
    """Return (name, shapes). Prefers well-known names, then any no-arg callable with 'stand' in its name
    that stand.py defined (or redefined); finally a ready-made Part variable called stand."""
    def fresh(n):
        return n in sns and (n not in case_ns or sns[n] is not case_ns[n])
    cands = [n for n in BUILDER_NAMES if fresh(n)]
    cands += [n for n in sns if n not in cands and not n.startswith('_') and re.search('stand', n, re.I)
              and callable(sns[n]) and not isinstance(sns[n], type) and fresh(n)]
    cands += [n for n in sns if n not in cands and not n.startswith('_') and re.search('stand', n, re.I)
              and isinstance(sns[n], Shape)]
    errs = []
    for n in cands:
        v = sns[n]
        try:
            return n, as_shapes(v() if callable(v) and not isinstance(v, Shape) else v)
        except TypeError as e:
            errs.append(f'{n}: {e}')
    raise RuntimeError('no stand builder found in stand.py (looked for a callable like stand/build_stand '
                       'returning a Part)' + ('; tried ' + '; '.join(errs) if errs else ''))


def to_matrix(v):
    """Location / Plane / 4x4 sequence -> row-major 16 floats, else None."""
    if isinstance(v, Plane):
        v = Location(v)
    if isinstance(v, Location):
        t = v.wrapped.Transformation()
        return [t.Value(r, c) for r in (1, 2, 3) for c in (1, 2, 3, 4)] + [0, 0, 0, 1]
    try:
        flat = [float(x) for row in v for x in (row if hasattr(row, '__iter__') else [row])]
        if len(flat) == 16:
            return flat
        if len(flat) == 12:
            return flat + [0, 0, 0, 1]
    except Exception:
        pass
    return None


def find_pose(sns, case_ns):
    """Pose that seats the cased console in the stand: a name with 'seat' (or case_pose/case_loc...)."""
    pat = re.compile(r'seat|case_(pose|loc|location|place|transform)', re.I)
    for n in sns:
        if n.startswith('_') or not pat.search(n) or (n in case_ns and sns[n] is case_ns[n]):
            continue
        v = sns[n]
        if isinstance(v, type):
            continue
        try:
            if callable(v) and not isinstance(v, (Location, Plane)):
                v = v()
            m = to_matrix(v)
        except Exception:
            continue
        if m:
            return n, m
    return None, None


def build_stand_glb(case_ns):
    sns = dict(case_ns)
    sns['__name__'] = 'stand_preview'
    sns['__file__'] = str(STAND)
    run_file(STAND, sns)
    name, shapes = find_stand(sns, case_ns)
    kids = []
    for i, s in enumerate(shapes):
        s.label = s.label or f'stand{i}'
        s.color = Color(STAND_COLOR)
        kids.append(s)
    atomic(HERE / 'stand.glb', lambda t: export_gltf(Compound(children=kids, label='stand'), str(t), binary=True))
    pname, pose = find_pose(sns, case_ns)
    return name, pname, pose


def sig(paths):
    out = []
    for p in paths:
        try:
            out.append(p.stat().st_mtime_ns)
        except OSError:
            out.append(None)
    return tuple(out)


def stand_files():
    return [STAND, STL_FALLBACK] + sorted(HERE.parent.glob('stand_topo.*'))


def build_stl_stand_glb():
    """Fallback: convert the released STL (mm) to stand.glb in the same units as case.glb (m, as
    build123d exports) and return the seated pose of the case as a row-major 4x4 (same units)."""
    import numpy as np, trimesh
    mesh = trimesh.load(str(STL_FALLBACK), force='mesh')
    mesh.apply_scale(0.001)
    mesh.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
        baseColorFactor=[0, 139, 139, 255], metallicFactor=0.0, roughnessFactor=0.8))
    mesh.metadata['name'] = 'stand'
    atomic(HERE / 'stand.glb', lambda t: t.write_bytes(trimesh.Scene({'stand': mesh}).export(file_type='glb')))
    a = np.radians(LEAN_DEG)
    rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])  # y->up-and-back
    to_raw = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])  # loaded case scene (glTF Y-up root) -> case.py frame
    r = rx @ to_raw
    t = np.array([STAND_X_CENTRE, LEDGE_Y, LEDGE_Z]) - rx @ np.array(CASE_BACK_BOTTOM)
    m = np.eye(4)
    m[:3, :3] = r
    m[:3, 3] = t * 0.001
    return m.flatten().tolist()



def main():
    board = import_step(str(STEP))
    last_case = last_all = None
    state = {'version': None, 'ok': True, 'stand_version': None, 'stand': False, 'stand_error': None,
             'stand_fn': None, 'pose_name': None, 'seated_matrix': None}
    while True:
        cs = sig([CASE])
        ss = sig(stand_files())
        all_sig = (cs, ss)
        if cs[0] is not None and all_sig != last_all:
            case_changed = cs != last_case
            last_case, last_all = cs, all_sig
            t0 = time.time()
            try:
                ns = {'__name__': 'case_preview'}
                run_file(CASE, ns)
                case_ns = dict(ns)
                if case_changed:
                    build_case_glb(ns, board)
                    state['version'] = time.time_ns()
                state['ok'] = True
                state.pop('error', None)
            except Exception as e:
                traceback.print_exc()
                state['ok'] = False
                state['error'] = f'{type(e).__name__}: {e}'
                last_case = None  # retry the case export next change
                write_json(state)
                continue
            if STAND.exists():
                try:
                    fn, pn, pose = build_stand_glb(case_ns)
                    state.update(stand=True, stand_error=None, stand_version=time.time_ns(),
                                 stand_fn=fn, pose_name=pn, seated_matrix=pose)
                    print(f'stand: {fn}(), pose={pn}', flush=True)
                except BaseException as e:
                    if not isinstance(e, Exception):
                        raise
                    traceback.print_exc()
                    state['stand_error'] = f'{type(e).__name__}: {e}'  # keep last good stand.glb, if any
            elif STL_FALLBACK.exists():
                try:
                    pose = build_stl_stand_glb()
                    state.update(stand=True, stand_error=None, stand_version=time.time_ns(),
                                 stand_fn='stl fallback', pose_name='stl_seat', seated_matrix=pose)
                    print('stand: STL fallback', flush=True)
                except Exception as e:
                    traceback.print_exc()
                    state['stand_error'] = f'{type(e).__name__}: {e}'
            else:
                state.update(stand=False, stand_error=None, stand_fn=None, pose_name=None, seated_matrix=None)
            write_json(state)
            print(f'built in {time.time() - t0:.1f}s', flush=True)
        time.sleep(1)


if __name__ == '__main__':
    main()
