#!/usr/bin/env python3
"""Export the empty room (walls, slope, roof structure – no furniture), e.g. for a joiner.

Writes to the output directory (default export/):
  <name>-3d.dxf     3D model in mm (3DFACE), one layer per part: FLOOR, WALLS, SLOPE, CEILING, NICHE,
                    WINDOW, WINDOW_LINING, DOOR, ROOF_STRUCTURE, RADIATOR, SOCKETS, LIGHT
  <name>-plan.dxf   2D floor plan in mm: outline, slope break, ceiling height contours, roof structure,
                    window, door swing, radiator, sockets (with height)
  <name>-drawing.svg / .pdf
                    dimensioned drawing: floor plan, cross-section through the slope and through the
                    window recess; the PDF needs Inkscape or rsvg-convert

Usage: ./export.py [room.json] [-o DIR] [-n NAME]
Coordinates: x from wall W, y from wall S (where the slope starts), z from the floor. DXF units are mm.
"""
import argparse, html, json, math, os, shutil, subprocess, unicodedata, textwrap

ap = argparse.ArgumentParser(description='Export the empty room as DXF (2D + 3D) and a dimensioned SVG/PDF drawing.')
ap.add_argument('src', nargs='?', default='room.json', help='room JSON (default room.json)')
ap.add_argument('-o', '--out', default='export', help='output directory (default export/)')
ap.add_argument('-n', '--name', help='file name prefix (default: name of the JSON file)')
args = ap.parse_args()
src, OUT = args.src, args.out
name = args.name or os.path.splitext(os.path.basename(src))[0]
m = json.load(open(src, encoding='utf-8'))
r = m['room']
L, D, H = r['length'], r['depth'], r['height']
sl = r.get('slope', {})
K = sl.get('kneeHeight', H)
T = (H - K) / sl['run'] if sl.get('run') else math.tan(math.radians(sl.get('angle', 45)))
YS = (H - K) / T if K < H else 0
ceil = lambda y: min(H, K + max(0, y) * T)
yAt = lambda z: max(0, (z - K) / T)
os.makedirs(OUT, exist_ok=True)
MM = 10


# ---------------------------------------------------------------- DXF R12 (ASCII)
class DXF:
    def __init__(self):
        self.e = []
        self.layers = {}

    def layer(self, n, color):
        self.layers[n] = color

    def face(self, layer, pts):
        if len(pts) > 4:  # split a convex polygon into a triangle fan
            for i in range(1, len(pts) - 1):
                self.face(layer, [pts[0], pts[i], pts[i + 1]])
            return
        p = [tuple(c * MM for c in q) for q in pts]
        if len(p) == 3:
            p.append(p[2])
        s = ['0', '3DFACE', '8', layer]
        for i, (x, y, z) in enumerate(p):
            s += [f'1{i}', f'{x:.1f}', f'2{i}', f'{y:.1f}', f'3{i}', f'{z:.1f}']
        self.e.append(s)

    def line(self, layer, a, b):
        a = [c * MM for c in a] + [0] * (3 - len(a))
        b = [c * MM for c in b] + [0] * (3 - len(b))
        self.e.append(['0', 'LINE', '8', layer, '10', f'{a[0]:.1f}', '20', f'{a[1]:.1f}', '30', f'{a[2]:.1f}',
                       '11', f'{b[0]:.1f}', '21', f'{b[1]:.1f}', '31', f'{b[2]:.1f}'])

    def poly(self, layer, pts, closed=True):
        for i in range(len(pts) - (0 if closed else 1)):
            self.line(layer, pts[i], pts[(i + 1) % len(pts)])

    def text(self, layer, p, h, s):
        p = [c * MM for c in p] + [0] * (3 - len(p))
        self.e.append(['0', 'TEXT', '8', layer, '10', f'{p[0]:.1f}', '20', f'{p[1]:.1f}', '30', f'{p[2]:.1f}',
                       '40', f'{h * MM:.1f}', '1', ascii_text(s)])

    def box(self, layer, x0, x1, y0, y1, z0, z1):
        c = lambda i: (x1 if i & 1 else x0, y1 if i & 2 else y0, z1 if i & 4 else z0)
        for f in [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)]:
            self.face(layer, [c(i) for i in f])

    def beam(self, layer, a, b, w, d):  # box along the axis a→b, cross-section w (horizontal) × d
        ax = [b[i] - a[i] for i in range(3)]
        n = math.sqrt(sum(v * v for v in ax))
        u = [v / n for v in ax]
        side = [u[1], -u[0], 0]
        sn = math.hypot(side[0], side[1])
        side = [1, 0, 0] if sn < 1e-6 else [side[0] / sn, side[1] / sn, 0]
        up = [u[1] * side[2] - u[2] * side[1], u[2] * side[0] - u[0] * side[2], u[0] * side[1] - u[1] * side[0]]
        def P(p, s, t):
            return tuple(p[i] + side[i] * s * w / 2 + up[i] * t * d / 2 for i in range(3))
        ring = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        A = [P(a, *q) for q in ring]
        B = [P(b, *q) for q in ring]
        self.face(layer, A)
        self.face(layer, B)
        for i in range(4):
            self.face(layer, [A[i], A[(i + 1) % 4], B[(i + 1) % 4], B[i]])

    def save(self, path):
        out = ['0', 'SECTION', '2', 'HEADER', '9', '$ACADVER', '1', 'AC1009', '9', '$INSBASE', '10', '0', '20', '0', '30', '0',
               '0', 'ENDSEC', '0', 'SECTION', '2', 'TABLES', '0', 'TABLE', '2', 'LAYER', '70', str(len(self.layers))]
        for n, c in self.layers.items():
            out += ['0', 'LAYER', '2', n, '70', '0', '62', str(c), '6', 'CONTINUOUS']
        out += ['0', 'ENDTAB', '0', 'ENDSEC', '0', 'SECTION', '2', 'ENTITIES']
        for e in self.e:
            out += e
        out += ['0', 'ENDSEC', '0', 'EOF']
        with open(path, 'w', encoding='ascii', errors='replace', newline='') as f:
            f.write('\r\n'.join(out) + '\r\n')


def ascii_text(s):  # DXF R12 texts without accents – every program reads them reliably
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def side_profile(a, b):
    """Outline of a side wall (x = const.) between y=a and y=b: [(y, z)]."""
    p = [(a, 0), (b, 0), (b, ceil(b))]
    if a < YS < b:
        p.append((YS, ceil(YS)))
    p.append((a, ceil(a)))
    return p


wins = [o for o in m['openings'] if o['type'] == 'roofWindow']
doors = [o for o in m['openings'] if o['type'] == 'door']
niches = r.get('niches', [])


def wall_pt(wall, off, t=0):
    """Point on a wall: off = distance along the wall (W/E from S, S/N from W), t = into the room (+) / into the wall (−)."""
    return {'W': (t, off), 'E': (L - t, off), 'S': (off, t), 'N': (off, D - t)}[wall]


# ---------------------------------------------------------------- 3D
d3 = DXF()
for n, c in [('FLOOR', 8), ('WALLS', 9), ('SLOPE', 31), ('CEILING', 9), ('NICHE', 9), ('WINDOW', 5), ('WINDOW_LINING', 4),
             ('DOOR', 30), ('ROOF_STRUCTURE', 32), ('RADIATOR', 8), ('SOCKETS', 1), ('LIGHT', 2), ('LABELS', 7)]:
    d3.layer(n, c)
d3.face('FLOOR', [(0, 0, 0), (L, 0, 0), (L, D, 0), (0, D, 0)])
d3.face('WALLS', [(0, 0, 0), (L, 0, 0), (L, 0, K), (0, 0, K)])
d3.face('WALLS', [(0, D, 0), (L, D, 0), (L, D, ceil(D)), (0, D, ceil(D))])
if YS < D:
    d3.face('CEILING', [(0, YS, H), (L, YS, H), (L, D, H), (0, D, H)])
# slope with window openings: split into strips in x and y
xs = sorted({0, L, *[o['offset'] for o in wins], *[o['offset'] + o['width'] for o in wins]})
for i in range(len(xs) - 1):
    x0, x1 = xs[i], xs[i + 1]
    holes = sorted((o['section'][0][0], o['section'][3][0]) for o in wins if 'section' in o and o['offset'] <= x0 and o['offset'] + o['width'] >= x1)
    a = 0
    for h0, h1 in holes + [(YS, YS)]:
        if h0 > a + 1e-6:
            d3.face('SLOPE', [(x0, a, ceil(a)), (x1, a, ceil(a)), (x1, h0, ceil(h0)), (x0, h0, ceil(h0))])
        a = max(a, h1)
for x, key in [(0, 'W'), (L, 'E')]:
    cuts = sorted((n['offset'], n['offset'] + n['length']) for n in niches if n['wall'] == key)
    a = 0
    for c0, c1 in cuts + [(D, D)]:
        if c0 > a + .1:
            d3.face('WALLS', [(x, y, z) for y, z in side_profile(a, c0)])
        a = max(a, c1)
for n in niches:
    x0, x1 = (-n['depth'], 0) if n['wall'] == 'W' else (L, L + n['depth'])
    xb = x0 if n['wall'] == 'W' else x1
    a, b = n['offset'], n['offset'] + n['length']
    d3.face('NICHE', [(x0, a, 0), (x1, a, 0), (x1, b, 0), (x0, b, 0)])
    d3.face('NICHE', [(xb, y, z) for y, z in side_profile(a, b)])
    d3.face('NICHE', [(x0, a, 0), (x1, a, 0), (x1, a, ceil(a)), (x0, a, ceil(a))])
    d3.face('NICHE', [(x0, b, 0), (x1, b, 0), (x1, b, ceil(b)), (x0, b, ceil(b))])
    d3.face('NICHE', [(x0, a, ceil(a)), (x1, a, ceil(a)), (x1, b, ceil(b)), (x0, b, ceil(b))])
for o in wins:
    x0, x1 = o['offset'], o['offset'] + o['width']
    P = o.get('section')
    if not P:
        y0, y1 = yAt(o['zBottom']), yAt(o['zTop'])
        d3.face('WINDOW', [(x0, y0, o['zBottom']), (x1, y0, o['zBottom']), (x1, y1, o['zTop']), (x0, y1, o['zTop'])])
        continue
    for i in (0, 2):
        (ya, za), (yb, zb) = P[i], P[i + 1]
        d3.face('WINDOW_LINING', [(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)])
    for x in (x0, x1):
        d3.face('WINDOW_LINING', [(x, y, z) for y, z in P])
    d3.face('WINDOW', [(x0, *P[1]), (x1, *P[1]), (x1, *P[2]), (x0, *P[2])])
for o in doors:
    ins = o.get('inset', 0)
    a, b = wall_pt(o['wall'], o['offset'], -ins), wall_pt(o['wall'], o['offset'] + o['width'], -ins)
    h = o.get('height', 197)
    d3.face('DOOR', [(*a, 0), (*b, 0), (*b, h), (*a, h)])
for ob in m['obstacles']:
    lay = 'RADIATOR' if ob['type'] == 'radiator' else 'ROOF_STRUCTURE'
    if ob['type'] == 'strut':
        d3.beam(lay, (ob['x'], ob['y'], ob['z']), (ob['x2'], ob['y2'], ob['z2']), ob.get('w', 14), ob.get('d', 14))
    else:
        rot = ob.get('rot', 0) % 180
        w, d = (ob['d'], ob['w']) if rot == 90 else (ob['w'], ob['d'])
        z = ob.get('z', 0)
        d3.box(lay, ob['x'], ob['x'] + w, ob['y'], ob['y'] + d, z, z + ob['h'])
for fx in m.get('fixtures', []):
    if fx['type'] == 'light':
        x, y, z = fx['x'], fx['y'], ceil(fx['y'])
        d3.box('LIGHT', x - 10, x + 10, y - 10, y + 10, z - 3, z)
    else:
        x, y = wall_pt(fx['wall'], fx['offset'], 0)
        nx, ny = {'W': (1, 0), 'E': (-1, 0), 'S': (0, 1), 'N': (0, -1)}[fx['wall']]
        z = fx.get('z', 25)
        ex, ey = (4, 0) if nx == 0 else (0, 4)
        d3.box('SOCKETS', min(x - ex, x - ex + nx * 2), max(x + ex, x + ex + nx * 2), min(y - ey, y - ey + ny * 2), max(y + ey, y + ey + ny * 2), z - 4, z + 4)
d3.save(f'{OUT}/{name}-3d.dxf')

# ---------------------------------------------------------------- 2D floor plan
d2 = DXF()
for n, c in [('OUTLINE', 7), ('NICHE', 7), ('SLOPE_BREAK', 31), ('CONTOURS', 8), ('ROOF_STRUCTURE', 32), ('WINDOW', 5),
             ('DOOR', 30), ('RADIATOR', 8), ('SOCKETS', 1), ('LIGHT', 2), ('LABELS', 7)]:
    d2.layer(n, c)
outline = [(0, 0), (L, 0), (L, D), (0, D)]
d2.poly('OUTLINE', outline)
for n in niches:
    a, b = n['offset'], n['offset'] + n['length']
    if n['wall'] == 'W':
        d2.poly('NICHE', [(0, a), (-n['depth'], a), (-n['depth'], b), (0, b)], closed=False)
    else:
        d2.poly('NICHE', [(L, a), (L + n['depth'], a), (L + n['depth'], b), (L, b)], closed=False)
if 0 < YS < D:
    d2.line('SLOPE_BREAK', (0, YS), (L, YS))
    d2.text('LABELS', (5, YS + 3), 6, f'slope break, ceiling {H} cm')
for z in range(int(K // 20 * 20 + 20), int(H), 20):
    y = yAt(z)
    d2.line('CONTOURS', (0, y), (L, y))
    d2.text('CONTOURS', (L - 40, y + 1), 5, f'h={z} cm')
d2.text('LABELS', (5, 3), 6, f'knee wall {K} cm')
for o in wins:
    x0, x1 = o['offset'], o['offset'] + o['width']
    P = o.get('section')
    y0, y1 = (P[0][0], P[3][0]) if P else (yAt(o['zBottom']), yAt(o['zTop']))
    d2.poly('WINDOW', [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    if P:
        d2.poly('WINDOW', [(x0 + 2, P[1][0]), (x1 - 2, P[1][0]), (x1 - 2, P[2][0]), (x0 + 2, P[2][0])])
    d2.text('LABELS', (x0, y1 + 3), 6, f"{o.get('name', 'window')}: opening {o['zBottom']}-{o['zTop']} cm")
for o in doors:
    ins = o.get('inset', 0)
    left = o.get('hinge') != 'right'
    sgn = -1 if o.get('swing') == 'out' else 1
    hp = wall_pt(o['wall'], o['offset'] if left else o['offset'] + o['width'], -ins)
    cp = wall_pt(o['wall'], o['offset'] + o['width'] if left else o['offset'], -ins)
    op = wall_pt(o['wall'], o['offset'] if left else o['offset'] + o['width'], -ins + sgn * o['width'])
    d2.line('DOOR', hp, op)
    a0 = math.atan2(cp[1] - hp[1], cp[0] - hp[0])
    a1 = math.atan2(op[1] - hp[1], op[0] - hp[0])
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    pts = [(hp[0] + o['width'] * math.cos(a0 + da * i / 24), hp[1] + o['width'] * math.sin(a0 + da * i / 24)) for i in range(25)]
    d2.poly('DOOR', pts, closed=False)
    d2.text('LABELS', (op[0] + 3, op[1]), 6, f"door {o['width']}x{o.get('height', 197)}")
for ob in m['obstacles']:
    lay = 'RADIATOR' if ob['type'] == 'radiator' else 'ROOF_STRUCTURE'
    if ob['type'] == 'strut':
        hw = ob.get('w', 14) / 2
        a, b = (ob['x'], ob['y']), (ob['x2'], ob['y2'])
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        nx, ny = -dy / n * hw, dx / n * hw
        d2.poly(lay, [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)])
        d2.text('LABELS', ((a[0] + b[0]) / 2 + hw + 2, (a[1] + b[1]) / 2), 5,
                f"{ob['name']}: z {ob['z']} -> {ob['z2']} cm")
    else:
        rot = ob.get('rot', 0) % 180
        w, d = (ob['d'], ob['w']) if rot == 90 else (ob['w'], ob['d'])
        d2.poly(lay, [(ob['x'], ob['y']), (ob['x'] + w, ob['y']), (ob['x'] + w, ob['y'] + d), (ob['x'], ob['y'] + d)])
        z = ob.get('z', 0)
        d2.text('LABELS', (ob['x'] + w + 2, ob['y'] + d / 2), 5, f"{ob['name']}: z {z}-{z + ob['h']} cm")
for fx in m.get('fixtures', []):
    if fx['type'] == 'light':
        x, y = fx['x'], fx['y']
        d2.poly('LIGHT', [(x + 10 * math.cos(a * math.pi / 8), y + 10 * math.sin(a * math.pi / 8)) for a in range(16)])
        d2.text('LABELS', (x + 12, y), 5, 'light')
        continue
    x, y = wall_pt(fx['wall'], fx['offset'], 0)
    d2.poly('SOCKETS', [(x - 4, y - 4), (x + 4, y - 4), (x + 4, y + 4), (x - 4, y + 4)])
    tx, ty = wall_pt(fx['wall'], fx['offset'], 12)
    d2.text('SOCKETS', (tx - (25 if fx['wall'] == 'E' else 0), ty), 5, f"{'S' if fx['type'] == 'socket' else 'Sw'} h={fx.get('z', 25)}")
d2.save(f'{OUT}/{name}-plan.dxf')

# ---------------------------------------------------------------- dimensioned SVG drawing
S = 1.6  # px per cm
pad = 90
svg = []
def T_(x, y, s, size=11, anchor='middle', rot=0, cls=''):
    tr = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ''
    svg.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}"{tr} class="{cls}">{html.escape(str(s))}</text>')
def Ln(a, b, cls='', w=1):
    svg.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" class="{cls}" stroke-width="{w}"/>')
def Pl(pts, cls='', fill='none'):
    svg.append('<polygon points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts) + f'" class="{cls}" fill="{fill}"/>')
def dim(a, b, off, label=None, vertical=False):
    """dimension line between points a, b (in px), offset by off px"""
    if vertical:
        x = a[0] + off
        Ln((a[0], a[1]), (x + 4 * (1 if off > 0 else -1), a[1]), 'ext', .5)
        Ln((b[0], b[1]), (x + 4 * (1 if off > 0 else -1), b[1]), 'ext', .5)
        Ln((x, a[1]), (x, b[1]), 'dim', .8)
        for yy in (a[1], b[1]):
            Ln((x - 3, yy + 3), (x + 3, yy - 3), 'dim', 1.2)
        T_(x - 4, (a[1] + b[1]) / 2, label, 10, 'middle', -90)
    else:
        y = a[1] + off
        Ln((a[0], a[1]), (a[0], y + 4 * (1 if off > 0 else -1)), 'ext', .5)
        Ln((b[0], b[1]), (b[0], y + 4 * (1 if off > 0 else -1)), 'ext', .5)
        Ln((a[0], y), (b[0], y), 'dim', .8)
        for xx in (a[0], b[0]):
            Ln((xx - 3, y + 3), (xx + 3, y - 3), 'dim', 1.2)
        T_((a[0] + b[0]) / 2, y - 4, label, 10)

# floor plan: x to the right, y up (S at the bottom)
ox, oy = pad, pad + D * S
P_ = lambda x, y: (ox + x * S, oy - y * S)
T_(ox + L * S / 2, 40, 'Floor plan (top view) – dimensions in cm', 15, cls='h')
Pl([P_(0, 0), P_(L, 0), P_(L, D), P_(0, D)], 'wall')
for n in niches:
    a, b = n['offset'], n['offset'] + n['length']
    xn = -n['depth'] if n['wall'] == 'W' else L + n['depth']
    xw = 0 if n['wall'] == 'W' else L
    Pl([P_(xw, a), P_(xn, a), P_(xn, b), P_(xw, b)], 'wall', '#fff')
    dim(P_(xn, a), P_(xn, b), -24 if n['wall'] == 'W' else 24, f"niche {n['length']}", vertical=True)
    dim(P_(xn, b), P_(xw, b), -14, f"{n['depth']}")
for z in range(int(K // 20 * 20 + 20), int(H), 20):
    y = yAt(z)
    Ln(P_(0, y), P_(L, y), 'contour', .6)
    T_(P_(L, y)[0] - 4, P_(L, y)[1] - 2, f'{z}', 8, 'end', cls='c')
if 0 < YS < D:
    Ln(P_(0, YS), P_(L, YS), 'break', 1.2)
    T_(P_(L / 2, YS)[0], P_(L / 2, YS)[1] - 4, f'slope break – flat ceiling {H} beyond', 10, cls='c')
T_(P_(L / 2, 0)[0], P_(L / 2, 0)[1] + 14, f'S – knee wall {K} cm, slope runs {sl.get("run", round(YS))} cm horizontally', 10)
for o in wins:
    Pq = o.get('section')
    x0, x1 = o['offset'], o['offset'] + o['width']
    y0, y1 = (Pq[0][0], Pq[3][0]) if Pq else (yAt(o['zBottom']), yAt(o['zTop']))
    Pl([P_(x0, y0), P_(x1, y0), P_(x1, y1), P_(x0, y1)], 'win', '#cfe6f6')
    T_(P_((x0 + x1) / 2, (y0 + y1) / 2)[0], P_((x0 + x1) / 2, (y0 + y1) / 2)[1], 'window', 10, cls='w')
    dim(P_(0, y1 + 8), P_(x0, y1 + 8), 0, f'{x0}')
    dim(P_(x0, y1 + 8), P_(x1, y1 + 8), 0, f'{o["width"]}')
for o in doors:
    ins = o.get('inset', 0)
    left = o.get('hinge') != 'right'
    hp = wall_pt(o['wall'], o['offset'] if left else o['offset'] + o['width'], -ins)
    op = wall_pt(o['wall'], o['offset'] if left else o['offset'] + o['width'], -ins + o['width'])
    cp = wall_pt(o['wall'], o['offset'] + o['width'] if left else o['offset'], -ins)
    Ln(P_(*hp), P_(*op), 'door', 1.6)
    a, b, h_ = P_(*cp), P_(*op), P_(*hp)
    sweep = 1 if (a[0] - h_[0]) * (b[1] - h_[1]) - (a[1] - h_[1]) * (b[0] - h_[0]) > 0 else 0  # arc around the hinge
    svg.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{h_[0]:.1f}" y2="{h_[1]:.1f}" class="door" stroke-width="3"/>')
    svg.append(f'<circle cx="{h_[0]:.1f}" cy="{h_[1]:.1f}" r="3" class="door" fill="#7a5a3a"/>')
    svg.append(f'<path d="M{a[0]:.1f} {a[1]:.1f} A{o["width"] * S:.1f} {o["width"] * S:.1f} 0 0 {sweep} {b[0]:.1f} {b[1]:.1f}" class="door" fill="none" stroke-dasharray="4 3"/>')
    T_(P_(*op)[0] + 30, P_(*op)[1] + 4, f'door {o["width"]}×{o.get("height", 197)}', 10)
for ob in m['obstacles']:
    if ob['type'] == 'strut':
        hw = ob.get('w', 14) / 2
        a, b = (ob['x'], ob['y']), (ob['x2'], ob['y2'])
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        nx, ny = -dy / n * hw, dx / n * hw
        Pl([P_(a[0] + nx, a[1] + ny), P_(b[0] + nx, b[1] + ny), P_(b[0] - nx, b[1] - ny), P_(a[0] - nx, a[1] - ny)], 'beam', '#e9d3b8')
    else:
        rot = ob.get('rot', 0) % 180
        w, d = (ob['d'], ob['w']) if rot == 90 else (ob['w'], ob['d'])
        Pl([P_(ob['x'], ob['y']), P_(ob['x'] + w, ob['y']), P_(ob['x'] + w, ob['y'] + d), P_(ob['x'], ob['y'] + d)],
           'beam' if ob['type'] != 'radiator' else 'rad', '#e9d3b8' if ob['type'] != 'radiator' else '#e3e6ea')
post = next((o for o in m['obstacles'] if o['type'] == 'post'), None)
if post:
    dim(P_(0, post['y'] + post['d'] / 2), P_(post['x'], post['y'] + post['d'] / 2), 0, f"{post['x']}")
    dim(P_(post['x'] + post['w'], post['y'] + post['d'] / 2), P_(L, post['y'] + post['d'] / 2), 0, f"{round(L - post['x'] - post['w'], 1):g}")
    dim(P_(post['x'] + post['w'] / 2, post['y'] + post['d']), P_(post['x'] + post['w'] / 2, D), 0, f"{round(D - post['y'] - post['d'], 1):g}", vertical=True)
    T_(P_(post['x'], post['y'])[0] - 4, P_(post['x'], post['y'])[1] + 12, f"post {post['w']}×{post['d']}", 9, 'end')
for fx in m.get('fixtures', []):
    if fx['type'] == 'light':
        c = P_(fx['x'], fx['y'])
        svg.append(f'<circle cx="{c[0]:.1f}" cy="{c[1]:.1f}" r="9" class="fx" fill="#fff6c2"/>')
        continue
    x, y = wall_pt(fx['wall'], fx['offset'], 0)
    c = P_(x, y)
    svg.append(f'<rect x="{c[0] - 5:.1f}" y="{c[1] - 5:.1f}" width="10" height="10" class="fx" fill="#fff"/>')
    tx, ty = P_(*wall_pt(fx['wall'], fx['offset'], 10))
    T_(tx, ty + 3, f'{"S" if fx["type"] == "socket" else "Sw"} {fx["offset"]}/h{fx.get("z", 25)}', 8, 'start' if fx['wall'] == 'W' else 'end' if fx['wall'] == 'E' else 'middle', cls='c')
dim(P_(0, 0), P_(L, 0), 34, f'{L}')
dim(P_(L, 0), P_(L, D), 44, f'{D}', vertical=True)
for k, v in (r.get('wallNames') or {}).items():
    pos = {'S': P_(L / 2, -36), 'N': P_(L / 2, D + 8), 'W': P_(-30, D / 2), 'E': P_(L + 58, D / 2)}[k]
    T_(pos[0], pos[1], f'{k} – {v}', 10, 'middle', -90 if k in 'WE' else 0, 'h2')

# cross-section (seen from W): y to the right, z up
sx0, sz0 = pad + L * S + 200, pad + H * S + 40
Q = lambda y, z: (sx0 + y * S, sz0 - z * S)
T_(sx0 + D * S / 2, 40, 'Cross-section through the slope (seen from wall W)', 15, cls='h')
Pl([Q(0, 0), Q(D, 0), Q(D, ceil(D)), Q(YS, H), Q(0, K)], 'wall', '#faf8f4')
for ob in m['obstacles']:
    if ob['type'] == 'strut':
        Ln(Q(ob['y'], ob['z']), Q(ob['y2'], ob['z2']), 'beamL', ob.get('d', 14) * S)
        T_(*Q((ob['y'] + ob['y2']) / 2 + 12, (ob['z'] + ob['z2']) / 2), ob['name'], 9, 'start', cls='c')
    else:
        rot = ob.get('rot', 0) % 180
        d = ob['w'] if rot == 90 else ob['d']
        z = ob.get('z', 0)
        Pl([Q(ob['y'], z), Q(ob['y'] + d, z), Q(ob['y'] + d, z + ob['h']), Q(ob['y'], z + ob['h'])], 'beam' if ob['type'] != 'radiator' else 'rad', '#e9d3b8' if ob['type'] != 'radiator' else '#e3e6ea')
for o in wins:
    Pq = o.get('section')
    if Pq:
        Pl([Q(*p) for p in Pq], 'win', '#cfe6f6')
        Ln(Q(*Pq[1]), Q(*Pq[2]), 'glass', 3)
dim(Q(0, 0), Q(0, K), -30, f'{K}', vertical=True)
dim(Q(D, 0), Q(D, H), 34, f'{H}', vertical=True)
dim(Q(0, H), Q(YS, H), -22, f'{round(YS)}')
dim(Q(YS, H), Q(D, H), -22, f'{round(D - YS)}')
dim(Q(0, 0), Q(D, 0), 30, f'{D}')
T_(*Q(YS * .35, ceil(YS * .35) + 16), f'slope {round(math.degrees(math.atan(T)), 1)}°', 11, cls='c', rot=-math.degrees(math.atan(T)))

# window recess detail (section)
for o in wins:
    Pq = o.get('section')
    if not Pq:
        continue
    S2 = 1.9
    dx0, dz0 = sx0 + 60, sz0 + 110
    y_a, y_b = Pq[0][0] - 25, Pq[3][0] + 15
    z_a = Pq[0][1] - 40
    W_ = lambda y, z: (dx0 + (y - y_a) * S2, dz0 + 20 + (Pq[3][1] + 10 - z) * S2)
    z_bot = dz0 + 20 + (Pq[3][1] + 10 - z_a) * S2
    T_(dx0 + (y_b - y_a) * S2 / 2, dz0 - 10, f'Section through the window recess ({o["name"]})', 15, cls='h')
    Pl([W_(y_a, z_a), W_(y_a, ceil(y_a)), *[W_(*p) for p in Pq], W_(y_b, ceil(y_b)), W_(y_b, z_a)], 'wall', '#faf8f4')
    Pl([W_(*p) for p in Pq], 'win', '#cfe6f6')
    Ln(W_(y_a, ceil(y_a)), W_(y_b, ceil(y_b)), 'contour', .6)
    Ln(W_(*Pq[1]), W_(*Pq[2]), 'glass', 4)
    for p in Pq:
        c = W_(*p)
        svg.append(f'<circle cx="{c[0]:.1f}" cy="{c[1]:.1f}" r="3" class="fx" fill="#c33"/>')
    lab = ['A bottom edge of the opening', 'B bottom edge of the frame', 'C top edge of the frame', 'D top edge of the opening']
    for i, p in enumerate(Pq):
        c = W_(*p)
        off = [(-8, 4), (-8, -4), (-8, -8), (8, 16)][i]
        T_(c[0] + off[0], c[1] + off[1], f'{lab[i]}: z={p[1]:g}, y={p[0]:g}', 10, 'start' if i == 3 else 'end')
    dim(W_(Pq[0][0], Pq[0][1]), W_(Pq[0][0], Pq[1][1]), 20, f'{Pq[1][1] - Pq[0][1]:g}', vertical=True)
    dim(W_(Pq[2][0], Pq[2][1]), W_(Pq[3][0], Pq[3][1]), -16, f'{Pq[3][0] - Pq[2][0]:g}')
    T_(*W_((Pq[1][0] + Pq[2][0]) / 2 - 6, (Pq[1][1] + Pq[2][1]) / 2 + 6), 'glass / frame', 10, 'middle', -math.degrees(math.atan2(Pq[2][1] - Pq[1][1], Pq[2][0] - Pq[1][0])), 'w')
    T_(dx0, z_bot + 24, 'y = horizontal distance from the knee wall S, z = height above the floor. Recess width ' + f'{o["width"]} cm, {o["offset"]} cm from wall W.', 10, 'start')
    if o.get('note'):
        lines = textwrap.wrap(o['note'], 120)
        for j, ln in enumerate(lines):
            T_(dx0, z_bot + 40 + 14 * j, ln, 9, 'start', cls='c')
        z_bot += 14 * max(0, len(lines) - 2)
    Ht_det = z_bot + 70

Wt = sx0 + D * S + 120
Ht = max(pad + D * S + 110, globals().get('Ht_det', 0))
style = ('text{font-family:DejaVu Sans,Arial,sans-serif;fill:#222}.h{font-weight:bold}.h2{fill:#555}.c{fill:#6b5a44}.w{fill:#2b5d80}'
         '.wall{stroke:#222;stroke-width:2}.contour{stroke:#b9a27e;stroke-dasharray:4 3}.break{stroke:#8b5a2b;stroke-dasharray:10 4}'
         '.win{stroke:#2b6c99;stroke-width:1.2}.glass{stroke:#2b6c99}.door{stroke:#7a5a3a}.beam{stroke:#8b5a2b;stroke-width:1}'
         '.beamL{stroke:#c9a27a;stroke-opacity:.8}.rad{stroke:#666}.fx{stroke:#444}.dim{stroke:#c33}.ext{stroke:#c33}')
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{Wt:.0f}" height="{Ht:.0f}" viewBox="0 0 {Wt:.0f} {Ht:.0f}">',
       f'<style>{style}</style><rect width="100%" height="100%" fill="#fff"/>',
       f'<text x="{pad}" y="18" font-size="12" class="h2">{html.escape(m.get("meta", {}).get("name", "Room"))} – empty room survey (source {html.escape(os.path.basename(src))}); all dimensions in cm – check on site before manufacturing</text>',
       *svg, '</svg>']
svg_path, pdf_path = f'{OUT}/{name}-drawing.svg', f'{OUT}/{name}-drawing.pdf'
open(svg_path, 'w', encoding='utf-8').write('\n'.join(out))
if shutil.which('inkscape'):
    cmd = ['inkscape', svg_path, '--export-type=pdf', f'--export-filename={pdf_path}']
elif shutil.which('rsvg-convert'):
    cmd = ['rsvg-convert', '-f', 'pdf', '-o', pdf_path, svg_path]
else:
    cmd = None
    print('PDF skipped: install Inkscape or rsvg-convert (or print the SVG from a browser).')
if cmd:
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as e:
        print('PDF conversion failed:', e)
print('written:', *(f'{OUT}/{f}' for f in sorted(os.listdir(OUT)) if f.startswith(name + '-')))
