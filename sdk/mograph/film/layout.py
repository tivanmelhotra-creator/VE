"""Screen-space layout: text sizes, annotation shapes and 3D-anchored chip placement (1080x1920 pixels).

A rect is (x0, y0, x1, y1).  A capsule is (ax, ay, bx, by, radius)."""
import math

from . import camera, cues

BOUNDS = (40, 90, 1040, 1890)
TEXT_GAP, NOTE_GAP, MAX_REACH = 16, 24, 260

def rect_gap(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return math.hypot(dx, dy)

def point_rect(p, r):
    return math.hypot(max(r[0] - p[0], p[0] - r[2], 0), max(r[1] - p[1], p[1] - r[3], 0))

def capsule_gap(rect, capsule):
    """Distance from the rect to the capsule surface (0 when they touch)."""
    ax, ay, bx, by, radius = capsule
    length = math.hypot(bx - ax, by - ay)
    steps = max(1, int(length / 6))
    best = min(point_rect((ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps), rect)
               for i in range(steps + 1))
    return max(0.0, best - radius)

def note_capsules(film, channels, pose, f, fps):
    """Projected, currently visible annotation shapes: [(name, capsule)]."""
    out = []
    for name, item in film.get('annotations', {}).items():
        if channels.get(f'!{name}', {}).get('visible', {f: 1})[f] == 0:     # hidden by the shot
            continue
        if 't' in item:
            if not item['t'][0] <= f / fps < item['t'][1]:
                continue
        elif not cues.visible_at(channels, name, f):
            continue
        for line in item['lines']:
            pts = [camera.project(pose, p) for p in line]
            if any(p[2] <= 0.05 for p in pts):
                continue
            radius = item.get('radius', 0.1) * camera.focal_px(pose.lens) / (sum(p[2] for p in pts) / len(pts))
            pairs = zip(pts, pts[1:]) if len(pts) > 1 else [(pts[0], pts[0])]
            for a, b in pairs:
                if (max(a[0], b[0]) + radius > 0 and min(a[0], b[0]) - radius < camera.WIDTH
                        and max(a[1], b[1]) + radius > 0 and min(a[1], b[1]) - radius < camera.HEIGHT):
                    out.append((name, (a[0], a[1], b[0], b[1], radius)))
    return out

def anchor_point(film, name):
    return camera.sphere(camera.target_points(film['targets'][name]))[0]

def candidates(anchor, w, h):
    """Chip centres around the anchor, nearest and calmest first."""
    for reach in (50, 80, 115, 150, 190, 230, 258):
        for angle in (-90, 90, -45, -135, 45, 135, 0, 180, -68, -112, 68, 112, -22, -158, 22, 158):
            a = math.radians(angle)
            c, s = math.cos(a), math.sin(a)
            yield (anchor[0] + c * (reach + w / 2 * abs(c)), anchor[1] + s * (reach + h / 2 * abs(s)))

def place(film, shots, poses, channels, chips, fixed):
    """chips: [{'i', 'f0', 'f1', 'w', 'h', 'anchor'}]; fixed: [(f0, f1, rect)] titles, subtitles, note.

    Returns (placed segments, findings).  A chip that spans a cut gets one segment per shot."""
    fps = film['meta']['fps']
    placed, findings = [], []
    for chip in chips:
        for shot in shots:
            a, b = max(chip['f0'], shot['f0']), min(chip['f1'], shot['f1'])
            if b - a < 1:
                continue
            frames = sorted({*range(a, b, 3), b - 1})
            anchors = []
            if chip['anchor'] and not chip.get('pos'):
                world = anchor_point(film, chip['anchor'])
                anchors = [camera.project(poses[f], world) for f in frames]
                inside = [p for p in anchors if p[2] > 0 and 0 <= p[0] <= 1080 and 250 <= p[1] <= 1560]
                if len(inside) < len(anchors):
                    continue                                   # the subject is not on screen in this shot
            obstacles = [r for f0, f1, r in fixed if f0 < b and f1 > a]
            obstacles += [s['rect'] for s in placed if s['f0'] < b and s['f1'] > a]
            notes = [c for f in frames for _, c in note_capsules(film, channels, poses[f], f, fps)]
            w, h = chip['w'], chip['h']
            if chip.get('pos'):                                # manual position: kept as is, the doctor judges it
                cx, cy = chip['pos'][0] * 1080, chip['pos'][1] * 1920
                placed.append({'chip': chip['i'], 'shot': shot['id'], 'f0': a, 'f1': b,
                               'rect': (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)})
                continue
            if anchors:
                mean = (sum(p[0] for p in anchors) / len(anchors), sum(p[1] for p in anchors) / len(anchors))
                options = candidates(mean, w, h)
            else:
                options = ((540 + dx, y) for y in range(300, 1500, 30) for dx in (0, -180, 180))
            for cx, cy in options:
                cx = max(BOUNDS[0] + w / 2 + 1, min(BOUNDS[2] - w / 2 - 1, cx))
                rect = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                if rect[1] < BOUNDS[1] or rect[3] > BOUNDS[3]:
                    continue
                if any(point_rect(p, rect) > MAX_REACH or point_rect(p, rect) < 12 for p in anchors):
                    continue
                if any(rect_gap(rect, r) < TEXT_GAP for r in obstacles):
                    continue
                if any(capsule_gap(rect, c) < NOTE_GAP for c in notes):
                    continue
                placed.append({'chip': chip['i'], 'shot': shot['id'], 'f0': a, 'f1': b, 'rect': rect})
                break
            else:
                findings.append({'id': 'O03', 'chip': chip['i'], 'shot': shot['id'],
                                 'message': f'no legal position for chip {chip["i"]} in {shot["id"]}'})
    return placed, findings
