"""低模木偶角色。每人一套分件网格，导出一份 characters.glb，供游戏按名字取用。

比例靠近二头身：头大、四肢短、衣服用旋转体做出轮廓。朝向是 glTF 的 +Z。
"""
import gzip
import json
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "world"
CAST = ("santa", "nora", "finn", "rose", "hank", "ada", "gwen", "pip", "archie", "didi")


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def mag(a):
    return math.sqrt(dot(a, a))


def norm(a):
    length = mag(a)
    if length < 1e-8:
        return (0.0, 1.0, 0.0)
    return (a[0] / length, a[1] / length, a[2] / length)


def rotate(p, rot):
    x, y, z = p
    rx, ry, rz = rot
    c, s = math.cos(ry), math.sin(ry)
    x, z = c * x + s * z, -s * x + c * z
    c, s = math.cos(rx), math.sin(rx)
    y, z = c * y - s * z, s * y + c * z
    c, s = math.cos(rz), math.sin(rz)
    x, y = c * x - s * y, s * x + c * y
    return (x, y, z)


def linearize(hex_color):
    value = hex_color.lstrip("#")
    channels = []
    for index in range(0, 6, 2):
        channel = int(value[index:index + 2], 16) / 255
        if channel <= 0.04045:
            channels.append(channel / 12.92)
        else:
            channels.append(((channel + 0.055) / 1.055) ** 2.4)
    return channels


class Part:
    def __init__(self, name, color, rough, metal, alpha):
        self.name = name
        self.color = color
        self.rough = rough
        self.metal = metal
        self.alpha = alpha
        self.positions = []
        self.normals = []
        self.indices = []

    def triangle(self, corners):
        face = cross(sub(corners[1][0], corners[0][0]), sub(corners[2][0], corners[0][0]))
        if mag(face) < 1e-10:
            return
        if dot(face, corners[0][1]) < 0:
            corners = (corners[0], corners[2], corners[1])
        start = len(self.positions) // 3
        for position, normal in corners:
            self.positions.extend(position)
            self.normals.extend(norm(normal))
        self.indices.extend((start, start + 1, start + 2))


class Figure:
    def __init__(self, name):
        self.name = name
        self.parts = []
        self.group = None

    def begin(self, group):
        self.group = group

    def end(self):
        self.group = None

    def part(self, name, color, rough=0.82, metal=0.0, alpha=1.0):
        part = Part(name, color, rough, metal, alpha)
        part.group = self.group
        self.parts.append(part)
        return part

    def ellipsoid(self, name, color, center, radii, lat=6, lon=9, phi0=0.0, phi1=math.pi, **material):
        part = self.part(name, color, **material)
        rx, ry, rz = radii

        def ring(phi):
            if phi < 1e-4 or abs(phi - math.pi) < 1e-4:
                pos = (center[0], center[1] + ry * math.cos(phi), center[2])
                return [(pos, (0.0, 1.0 if phi < 1 else -1.0, 0.0))]
            points = []
            for index in range(lon):
                theta = math.tau * index / lon
                sp, cp = math.sin(phi), math.cos(phi)
                ct, st = math.cos(theta), math.sin(theta)
                pos = (center[0] + rx * sp * ct, center[1] + ry * cp, center[2] + rz * sp * st)
                points.append((pos, norm((sp * ct / rx, cp / ry, sp * st / rz))))
            return points

        steps = max(2, lat)
        rings = [ring(phi0 + (phi1 - phi0) * i / steps) for i in range(steps + 1)]
        for upper, lower in zip(rings, rings[1:]):
            if len(upper) == 1:
                for index in range(len(lower)):
                    part.triangle((upper[0], lower[index], lower[(index + 1) % len(lower)]))
            elif len(lower) == 1:
                for index in range(len(upper)):
                    part.triangle((lower[0], upper[(index + 1) % len(upper)], upper[index]))
            else:
                for index in range(lon):
                    nxt = (index + 1) % lon
                    part.triangle((upper[index], lower[index], lower[nxt]))
                    part.triangle((upper[index], lower[nxt], upper[nxt]))

    def lathe(self, name, color, profile, sx=1.0, sz=1.0, sides=10, **material):
        part = self.part(name, color, **material)
        rings = []
        for y, radius in profile:
            ring = []
            for index in range(sides):
                theta = math.tau * index / sides
                ct, st = math.cos(theta), math.sin(theta)
                ring.append((radius * sx * ct, y, radius * sz * st))
            rings.append(ring)
        normals = []
        for i, ring in enumerate(rings):
            row = []
            above = rings[min(i + 1, len(rings) - 1)]
            below = rings[max(i - 1, 0)]
            for index, pos in enumerate(ring):
                tangent_y = sub(above[index], below[index])
                tangent_x = sub(ring[(index + 1) % sides], pos)
                outward = norm(cross(tangent_y, tangent_x))
                if dot(outward, (pos[0], 0.0, pos[2])) < 0:
                    outward = mul(outward, -1)
                row.append(outward)
            normals.append(row)
        for i in range(len(rings) - 1):
            for index in range(sides):
                nxt = (index + 1) % sides
                a = (rings[i][index], normals[i][index])
                b = (rings[i + 1][index], normals[i + 1][index])
                c = (rings[i + 1][nxt], normals[i + 1][nxt])
                d = (rings[i][nxt], normals[i][nxt])
                part.triangle((a, b, c))
                part.triangle((a, c, d))
        if profile[0][1] > 0.001:
            self._cap(part, rings[0], (0.0, profile[0][0] - 0.01, 0.0), down=True)
        if profile[-1][1] > 0.001:
            self._cap(part, rings[-1], (0.0, profile[-1][0] + 0.01, 0.0), down=False)

    def _cap(self, part, ring, center, down):
        normal = (0.0, -1.0 if down else 1.0, 0.0)
        for index in range(len(ring)):
            nxt = (index + 1) % len(ring)
            a = (center, normal)
            b = (ring[index], normal)
            c = (ring[nxt], normal)
            part.triangle((a, c, b) if down else (a, b, c))

    def limb(self, name, color, start, end, r0, r1, sides=7, **material):
        part = self.part(name, color, **material)
        axis = sub(end, start)
        direction = norm(axis)
        helper = (0.0, 1.0, 0.0) if abs(direction[1]) < 0.86 else (1.0, 0.0, 0.0)
        u = norm(cross(direction, helper))
        v = cross(direction, u)
        rings = []
        for origin, radius in ((start, r0), (end, r1)):
            ring = []
            for index in range(sides):
                angle = math.tau * index / sides
                offset = add(mul(u, math.cos(angle) * radius), mul(v, math.sin(angle) * radius))
                ring.append((add(origin, offset), norm(offset)))
            rings.append(ring)
        for index in range(sides):
            nxt = (index + 1) % sides
            part.triangle((rings[0][index], rings[1][index], rings[1][nxt]))
            part.triangle((rings[0][index], rings[1][nxt], rings[0][nxt]))

    def box(self, name, color, center, size, rot=(0, 0, 0), **material):
        part = self.part(name, color, **material)
        hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        faces = (
            ((1, 0, 0), ((hx, -hy, -hz), (hx, -hy, hz), (hx, hy, hz), (hx, hy, -hz))),
            ((-1, 0, 0), ((-hx, -hy, hz), (-hx, -hy, -hz), (-hx, hy, -hz), (-hx, hy, hz))),
            ((0, 1, 0), ((-hx, hy, -hz), (hx, hy, -hz), (hx, hy, hz), (-hx, hy, hz))),
            ((0, -1, 0), ((-hx, -hy, hz), (hx, -hy, hz), (hx, -hy, -hz), (-hx, -hy, -hz))),
            ((0, 0, 1), ((-hx, -hy, hz), (-hx, hy, hz), (hx, hy, hz), (hx, -hy, hz))),
            ((0, 0, -1), ((hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz), (-hx, -hy, -hz))),
        )
        for normal, corners in faces:
            turned = []
            turned_n = rotate(normal, rot)
            for corner in corners:
                turned.append((add(center, rotate(corner, rot)), turned_n))
            part.triangle((turned[0], turned[1], turned[2]))
            part.triangle((turned[0], turned[2], turned[3]))

    def torus(self, name, color, center, major, minor, sides=8, tubes=5, plane="xy", **material):
        part = self.part(name, color, **material)

        def sample(angle, tube):
            cr, sr = math.cos(tube), math.sin(tube)
            ca, sa = math.cos(angle), math.sin(angle)
            radial = major + minor * cr
            if plane == "xy":
                pos = (radial * ca, radial * sa, minor * sr)
                nor = (cr * ca, cr * sa, sr)
            else:
                pos = (radial * ca, minor * sr, radial * sa)
                nor = (cr * ca, sr, cr * sa)
            return add(center, pos), nor

        for i in range(sides):
            for j in range(tubes):
                a0 = math.tau * i / sides
                a1 = math.tau * (i + 1) / sides
                b0 = math.tau * j / tubes
                b1 = math.tau * (j + 1) / tubes
                part.triangle((sample(a0, b0), sample(a1, b0), sample(a1, b1)))
                part.triangle((sample(a0, b0), sample(a1, b1), sample(a0, b1)))

    def bounds(self):
        xs, ys, zs = [], [], []
        for part in self.parts:
            xs.extend(part.positions[0::3])
            ys.extend(part.positions[1::3])
            zs.extend(part.positions[2::3])
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def triangles(self):
        return sum(len(part.indices) // 3 for part in self.parts)


def face(fig, skin, center, radii, mood="soft", brow="#6a4a38"):
    rx, ry, rz = radii
    hy = center[1]
    def place(lx, ly, lz):
        return (center[0] + lx * rx, hy + ly * ry, center[2] + lz * rz)

    eye_lift = 0.12 if mood == "open" else 0.04
    eye_scale = 0.78 if mood == "quiet" else 1.0
    for side, name in ((-1, "l"), (1, "r")):
        eye = place(side * 0.33, eye_lift, 0.90)
        fig.ellipsoid("eye" + name, "#f6f1e8", eye, (rx * 0.16 * eye_scale, ry * 0.17 * eye_scale, rz * 0.07), lat=3, lon=6)
        fig.ellipsoid("pupil" + name, "#2c261f", add(eye, (0, -ry * 0.01, rz * 0.05)), (rx * 0.075 * eye_scale, ry * 0.085 * eye_scale, rz * 0.035), lat=3, lon=5)
        if mood != "beard":
            brow_at = place(side * 0.34, 0.30 if mood == "open" else 0.24, 0.86)
            fig.box("brow" + name, brow, brow_at, (rx * 0.22, ry * 0.035, rz * 0.04), rot=(0, 0, side * -0.25))
    fig.ellipsoid("nose", skin, place(0, -0.06, 1.02), (rx * 0.09, ry * 0.07, rz * 0.07), lat=3, lon=5)
    if mood == "beard":
        return
    mouth = place(0, -0.40, 0.92)
    if mood == "open":
        fig.ellipsoid("mouth", "#7a3d42", mouth, (rx * 0.16, ry * 0.09, rz * 0.05), lat=3, lon=6)
    else:
        wide = 0.16 if mood == "soft" else 0.10
        fig.box("mouth", "#b46a66", mouth, (rx * wide, ry * 0.03, rz * 0.035))
    for side, name in ((-1, "l"), (1, "r")):
        fig.ellipsoid("blush" + name, "#e7a090", place(side * 0.48, -0.16, 0.78), (rx * 0.12, ry * 0.07, rz * 0.05), lat=3, lon=5)


def hair_cap(fig, color, center, radii, phi1=1.2):
    grown = (radii[0] * 1.06, radii[1] * 1.08, radii[2] * 1.05)
    lifted = (center[0], center[1] + radii[1] * 0.04, center[2] - radii[2] * 0.04)
    fig.ellipsoid("hair", color, lifted, grown, lat=5, lon=10, phi0=0.0, phi1=phi1)


def arms(fig, color, skin, shoulder_y, span, pose="down", length=0.30, radius=0.045):
    """span 是躯干在肩膀处的半宽，手臂从这里伸到身体外侧。"""
    hands = {}
    for side, name in ((-1, "l"), (1, "r")):
        shoulder = (side * span, shoulder_y, 0.02)
        if pose == "out":
            elbow = (side * (span + length * 0.85), shoulder_y - length * 0.08, 0.06)
            hand = (side * (span + length), shoulder_y - length * 0.48, 0.10)
        elif pose == "offer" and side > 0:
            elbow = (side * span * 0.7, shoulder_y - length * 0.22, length * 0.5)
            hand = (side * span * 0.22, shoulder_y - length * 0.38, length * 0.95)
        elif pose == "hug":
            elbow = (side * span * 0.5, shoulder_y - length * 0.32, length * 0.4)
            hand = (side * span * 0.12, shoulder_y - length * 0.5, length * 0.72)
        else:
            elbow = (side * (span + length * 0.22), shoulder_y - length * 0.42, 0.08)
            hand = (side * (span + length * 0.1), shoulder_y - length * 0.9, 0.14)
        fig.limb("arm" + name, color, shoulder, elbow, radius, radius * 0.82)
        fig.limb("fore" + name, color, elbow, hand, radius * 0.82, radius * 0.62)
        fig.ellipsoid("hand" + name, skin, hand, (radius * 0.85, radius * 0.72, radius * 0.75), lat=3, lon=5)
        hands[name] = hand
    return hands


def legs(fig, color, shoe, hip, span):
    for side, name in ((-1, "l"), (1, "r")):
        top = (side * span, hip, 0.0)
        ankle = (side * span * 0.92, 0.07, 0.02)
        fig.limb("leg" + name, color, top, ankle, span * 0.55, span * 0.42)
        fig.ellipsoid("shoe" + name, shoe, (ankle[0], 0.045, 0.035), (span * 0.48, 0.045, span * 0.72), lat=3, lon=6)


def glasses(fig, center, radii, dark=False, group=None):
    if group:
        fig.begin(group)
    frame = "#1c1e22" if dark else "#8d6a45"
    rx, ry, rz = radii
    z = center[2] + rz * 0.96
    y = center[1] + ry * 0.04
    span = rx * 0.34
    ring = rx * 0.20
    for side in (-1, 1):
        fig.torus("ring" + ("l" if side < 0 else "r"), frame, (center[0] + side * span, y, z), ring, rx * 0.035, sides=8, tubes=4, plane="xy", metal=0.35, rough=0.28)
        if dark:
            fig.ellipsoid("lens" + ("l" if side < 0 else "r"), "#15181c", (center[0] + side * span, y, z - 0.004), (ring * 0.82, ring * 0.72, 0.006), lat=3, lon=6, alpha=0.62, rough=0.08, metal=0.2)
    fig.box("bridge", frame, (center[0], y + ring * 0.15, z), (span * 0.7, rx * 0.04, rx * 0.04), metal=0.35, rough=0.28)
    if group:
        fig.end()


def book(fig, hand, cover, page="#f4efe4", tilt=-0.5):
    fig.box("book", cover, hand, (0.11, 0.15, 0.02), rot=(tilt, 0.3, 0.15))
    fig.box("page", page, add(hand, (0.0, 0.0, 0.012)), (0.09, 0.13, 0.008), rot=(tilt, 0.3, 0.15))


def blossom(fig, origin, color, scale=1.0):
    fig.limb("stem", "#3f6b45", origin, add(origin, (0.0, 0.11 * scale, 0.0)), 0.01, 0.01, sides=5)
    fig.ellipsoid("leaf", "#3f6b45", add(origin, (0.035 * scale, 0.05 * scale, 0.0)), (0.045 * scale, 0.014 * scale, 0.02 * scale), lat=2, lon=4)
    fig.ellipsoid("bloom", color, add(origin, (0.0, 0.14 * scale, 0.0)), (0.055 * scale, 0.04 * scale, 0.05 * scale), lat=3, lon=6)


def build_santa():
    fig = Figure("santa")
    skin, red, fur = "#f0c2a4", "#9d3034", "#f3efe4"
    boot, belt, brass = "#241e1c", "#2a241f", "#d2ae62"
    legs(fig, boot, boot, 0.34, 0.11)
    fig.lathe("coat", red, [(0.26, 0.30), (0.48, 0.40), (0.78, 0.36), (1.00, 0.28)], sx=1.08, sz=0.82, sides=10)
    fig.lathe("hem", fur, [(0.24, 0.32), (0.32, 0.33)], sx=1.12, sz=0.86, sides=10)
    fig.lathe("belt", belt, [(0.58, 0.375), (0.66, 0.375)], sx=1.14, sz=0.90, sides=10)
    fig.box("buckle", brass, (0, 0.62, 0.35), (0.09, 0.07, 0.025), metal=0.7, rough=0.3)
    fig.ellipsoid("collar", fur, (0, 1.02, 0), (0.30, 0.055, 0.22), lat=4, lon=8)
    hands = arms(fig, red, fur, 0.90, 0.44, length=0.32, radius=0.055)
    for name in ("l", "r"):
        fig.ellipsoid("cuff" + name, fur, add(hands[name], (0, 0.04, -0.01)), (0.06, 0.028, 0.05), lat=3, lon=5)
    for index, y in enumerate((0.86, 0.74)):
        fig.ellipsoid("button" + str(index), fur, (0, y, 0.32), (0.026, 0.026, 0.012), lat=3, lon=5)
    center, radii = (0, 1.20, 0), (0.25, 0.26, 0.23)
    fig.ellipsoid("head", skin, center, radii, lat=7, lon=12)
    face(fig, skin, center, radii, "beard")
    fig.ellipsoid("browl", fur, (-0.085, 1.30, 0.22), (0.06, 0.018, 0.025), lat=2, lon=4)
    fig.ellipsoid("browr", fur, (0.085, 1.30, 0.22), (0.06, 0.018, 0.025), lat=2, lon=4)
    fig.ellipsoid("beard", fur, (0, 1.00, 0.20), (0.20, 0.20, 0.12), lat=5, lon=8)
    fig.ellipsoid("beardtip", fur, (0, 0.84, 0.22), (0.13, 0.11, 0.09), lat=4, lon=6)
    fig.ellipsoid("mustache", fur, (0, 1.15, 0.27), (0.13, 0.032, 0.045), lat=3, lon=6)
    fig.lathe("hat", red, [(1.36, 0.24), (1.46, 0.14), (1.60, 0.035)], sides=8)
    fig.ellipsoid("brim", fur, (0, 1.36, 0), (0.27, 0.04, 0.24), lat=3, lon=8)
    fig.ellipsoid("pompom", fur, (0.06, 1.62, 0.02), (0.05, 0.05, 0.05), lat=4, lon=6)
    glasses(fig, center, radii, dark=True, group="sunglasses")
    return fig


def build_nora():
    fig = Figure("nora")
    skin, hair, knit, skirt = "#f3d0b6", "#6b4228", "#6e8f72", "#7a3e48"
    legs(fig, "#c4a574", "#4a342c", 0.36, 0.07)
    fig.lathe("skirt", skirt, [(0.22, 0.20), (0.36, 0.18), (0.50, 0.14)], sx=1.15, sz=0.9, sides=8)
    fig.lathe("jumper", knit, [(0.46, 0.15), (0.62, 0.18), (0.82, 0.15)], sx=1.05, sz=0.82, sides=8)
    center, radii = (0, 0.98, 0), (0.20, 0.21, 0.19)
    fig.ellipsoid("head", skin, center, radii, lat=7, lon=11)
    face(fig, skin, center, radii, "soft")
    hair_cap(fig, hair, center, radii, 1.2)
    fig.ellipsoid("bangs", hair, (0.03, 1.10, 0.12), (0.13, 0.04, 0.055), lat=3, lon=5)
    fig.ellipsoid("puffl", hair, (-0.18, 0.96, 0.0), (0.075, 0.065, 0.07), lat=3, lon=5)
    fig.ellipsoid("puffr", hair, (0.16, 1.02, -0.02), (0.05, 0.055, 0.05), lat=3, lon=5)
    fig.ellipsoid("tail", hair, (0.07, 0.74, -0.15), (0.065, 0.15, 0.065), lat=4, lon=6)
    fig.ellipsoid("strand", hair, (0.15, 0.88, 0.12), (0.022, 0.09, 0.022), lat=3, lon=4)
    hands = arms(fig, knit, skin, 0.78, 0.20, pose="offer", length=0.26, radius=0.034)
    book(fig, add(hands["r"], (0.02, -0.02, 0.02)), "#6b4228", "#f7f1e2", tilt=-0.7)
    return fig


def build_finn():
    fig = Figure("finn")
    skin, hair, wool, apron = "#e6c0a4", "#5c4034", "#3f5c49", "#f3efe4"
    legs(fig, "#4a4038", "#3a302c", 0.48, 0.09)
    fig.lathe("sweater", wool, [(0.42, 0.20), (0.70, 0.26), (1.02, 0.22)], sx=1.12, sz=0.82, sides=9)
    fig.box("apron", apron, (0, 0.70, 0.20), (0.28, 0.58, 0.018))
    fig.box("strap", apron, (0, 1.02, 0.12), (0.06, 0.16, 0.016))
    fig.box("pocket", "#e4d8c4", (0.06, 0.58, 0.214), (0.08, 0.07, 0.012))
    center, radii = (0, 1.24, 0), (0.22, 0.23, 0.21)
    fig.ellipsoid("head", skin, center, radii, lat=7, lon=11)
    face(fig, skin, center, radii, "quiet")
    hair_cap(fig, hair, center, radii, 1.05)
    hands = arms(fig, wool, skin, 0.98, 0.30, length=0.32, radius=0.048)
    blossom(fig, add(hands["r"], (0.0, 0.02, 0.02)), "#d98aa8", 1.35)
    return fig


def build_rose():
    fig = Figure("rose")
    skin, hair, dress = "#f0c4b0", "#8a4030", "#8e3a48"
    legs(fig, skin, "#5c3a34", 0.22, 0.07)
    fig.lathe("dress", dress, [(0.16, 0.26), (0.40, 0.22), (0.62, 0.16), (0.92, 0.18)], sx=1.05, sz=0.82, sides=10)
    fig.box("apron", "#f7f1e6", (0, 0.62, 0.16), (0.22, 0.36, 0.016))
    fig.ellipsoid("collar", "#f3e2c4", (0, 0.96, 0.04), (0.16, 0.04, 0.12), lat=3, lon=6)
    center, radii = (0, 1.16, 0), (0.21, 0.22, 0.20)
    fig.ellipsoid("head", skin, center, radii, lat=7, lon=11)
    face(fig, skin, center, radii, "soft")
    hair_cap(fig, hair, center, radii, 1.15)
    fig.ellipsoid("bun", hair, (0.0, 1.22, -0.14), (0.08, 0.07, 0.07), lat=4, lon=6)
    fig.ellipsoid("curl", hair, (0.14, 1.05, 0.08), (0.03, 0.07, 0.03), lat=3, lon=4)
    for side, name in ((-1, "l"), (1, "r")):
        fig.ellipsoid("earring" + name, "#d2ae62", (side * 0.20, 1.12, 0.04), (0.012, 0.018, 0.012), lat=3, lon=4, metal=0.65, rough=0.3)
    hands = arms(fig, dress, skin, 0.90, 0.22, pose="offer", length=0.28, radius=0.038)
    origin = add(hands["r"], (0.0, 0.0, 0.02))
    for offset, color, scale in (((-0.05, 0.0, 0.0), "#d98aa8", 1.05), ((0.05, 0.03, 0.02), "#e7c15a", 0.9), ((0.0, 0.06, 0.0), "#f4f0e8", 0.85)):
        blossom(fig, add(origin, offset), color, scale)
    return fig


def build_hank():
    fig = Figure("hank")
    skin, hair, shirt, apron = "#e4b898", "#8a6844", "#b8895c", "#f4f0e8"
    legs(fig, "#4a4038", "#2e2824", 0.42, 0.11)
    fig.lathe("shirt", shirt, [(0.36, 0.24), (0.62, 0.34), (1.00, 0.30)], sx=1.16, sz=0.84, sides=9)
    fig.box("apron", apron, (0, 0.68, 0.30), (0.26, 0.52, 0.016))
    fig.box("pocket", "#e7dfd2", (-0.06, 0.56, 0.312), (0.08, 0.07, 0.01))
    center, radii = (0, 1.22, 0), (0.23, 0.22, 0.21)
    fig.ellipsoid("head", skin, center, radii, lat=7, lon=11)
    face(fig, skin, center, radii, "quiet")
    hair_cap(fig, hair, (0, 1.20, 0), (0.23, 0.16, 0.21), 1.15)
    fig.lathe("toque", "#f7f4ee", [(1.36, 0.16), (1.48, 0.15), (1.52, 0.10)], sides=8)
    fig.ellipsoid("toquepuff", "#f7f4ee", (0, 1.56, 0), (0.07, 0.05, 0.07), lat=3, lon=6)
    hands = arms(fig, shirt, skin, 0.98, 0.40, length=0.30, radius=0.062)
    fig.limb("pin", "#d8c4a4", (0.34, 0.70, 0.22), (0.56, 0.68, 0.30), 0.026, 0.026, sides=7)
    fig.ellipsoid("pinl", "#a67c52", (0.34, 0.70, 0.22), (0.028, 0.028, 0.028), lat=3, lon=5)
    fig.ellipsoid("pinr", "#a67c52", (0.56, 0.68, 0.30), (0.028, 0.028, 0.028), lat=3, lon=5)
    return fig


def build_ada():
    fig = Figure("ada")
    skin, hair, cardigan, skirt = "#e8c8b0", "#8a8078", "#6d7f92", "#5c4a3e"
    legs(fig, skirt, "#3e342e", 0.40, 0.07)
    fig.lathe("skirt", skirt, [(0.20, 0.20), (0.46, 0.18)], sx=1.05, sz=0.88, sides=8)
    fig.lathe("cardigan", cardigan, [(0.42, 0.20), (0.70, 0.22), (1.00, 0.18)], sx=1.02, sz=0.80, sides=9)
    center, radii = (0, 1.20, 0), (0.20, 0.21, 0.19)
    fig.ellipsoid("head", skin, center, radii, lat=7, lon=11)
    face(fig, skin, center, radii, "quiet")
    hair_cap(fig, hair, center, radii, 1.12)
    fig.ellipsoid("bun", hair, (0, 1.22, -0.13), (0.07, 0.06, 0.065), lat=4, lon=6)
    glasses(fig, center, radii, dark=False)
    hands = arms(fig, cardigan, skin, 0.96, 0.24, pose="hug", length=0.28, radius=0.038)
    book(fig, (0.0, 0.78, 0.24), "#6a3a3a", "#f4efe4", tilt=0.15)
    return fig


def build_gwen():
    fig = Figure("gwen")
    skin, hair, blouse, apron = "#efcbb4", "#3a2e2a", "#f3ece2", "#7a4450"
    legs(fig, "#5c463c", "#3a302c", 0.46, 0.075)
    fig.lathe("blouse", blouse, [(0.48, 0.16), (0.72, 0.18), (0.98, 0.15)], sx=1.0, sz=0.80, sides=8)
    fig.box("apron", apron, (0, 0.64, 0.16), (0.26, 0.50, 0.016))
    fig.box("strap", apron, (0, 0.96, 0.10), (0.05, 0.14, 0.014))
    center, radii = (0, 1.18, 0), (0.20, 0.21, 0.19)
    fig.ellipsoid("head", skin, center, radii, lat=7, lon=11)
    face(fig, skin, center, radii, "soft")
    hair_cap(fig, hair, center, radii, 1.35)
    fig.ellipsoid("bangs", hair, (0, 1.28, 0.10), (0.16, 0.05, 0.08), lat=3, lon=6)
    hands = arms(fig, blouse, skin, 0.94, 0.20, pose="offer", length=0.28, radius=0.036)
    spool = add(hands["r"], (0, 0.02, 0.02))
    fig.limb("spool", "#e6d3a8", add(spool, (0, -0.035, 0)), add(spool, (0, 0.035, 0)), 0.022, 0.022, sides=7)
    fig.limb("thread", "#8e3e4c", add(spool, (0, -0.022, 0)), add(spool, (0, 0.022, 0)), 0.036, 0.036, sides=7)
    return fig


def build_pip():
    fig = Figure("pip")
    skin, hair, knit = "#f2d2b8", "#3e342c", "#c4a06a"
    legs(fig, "#5d6e58", "#3a302c", 0.40, 0.065)
    fig.lathe("jumper", knit, [(0.36, 0.13), (0.58, 0.15), (0.78, 0.13)], sx=0.95, sz=0.78, sides=8)
    fig.lathe("scarf", "#2f6a4a", [(0.74, 0.10), (0.82, 0.12)], sx=1.15, sz=0.95, sides=8)
    fig.box("scarftail", "#2f6a4a", (0.10, 0.58, 0.12), (0.04, 0.22, 0.012))
    center, radii = (0, 0.98, 0), (0.18, 0.19, 0.17)
    fig.ellipsoid("head", skin, center, radii, lat=6, lon=10)
    face(fig, skin, center, radii, "soft")
    hair_cap(fig, hair, center, radii, 1.15)
    for index, pos in enumerate(((0.0, 1.22, 0.02), (-0.07, 1.16, 0.04), (0.08, 1.15, 0.03))):
        fig.ellipsoid("spike" + str(index), hair, pos, (0.028, 0.07, 0.028), lat=3, lon=4)
    hands = arms(fig, knit, skin, 0.76, 0.16, pose="offer", length=0.26, radius=0.03)
    fig.box("plan", "#f7f3ea", add(hands["r"], (0.01, 0.0, 0.02)), (0.08, 0.10, 0.006), rot=(-0.6, 0.2, 0.2))
    return fig


def build_archie():
    fig = Figure("archie")
    skin, knit = "#f0c8a8", "#c45a48"
    legs(fig, "#4a4038", "#2e2824", 0.30, 0.08)
    fig.lathe("jumper", knit, [(0.26, 0.16), (0.46, 0.20), (0.66, 0.17)], sx=1.12, sz=0.9, sides=8)
    center, radii = (0, 0.84, 0), (0.19, 0.19, 0.18)
    fig.ellipsoid("head", skin, center, radii, lat=6, lon=10)
    face(fig, skin, center, radii, "open")
    fig.ellipsoid("cap", "#5c3a32", (0, 0.98, -0.01), (0.18, 0.08, 0.17), lat=4, lon=8, phi0=0, phi1=1.35)
    fig.ellipsoid("brim", "#5c3a32", (0, 0.94, 0.12), (0.12, 0.02, 0.08), lat=2, lon=5)
    arms(fig, knit, skin, 0.62, 0.24, pose="out", length=0.22, radius=0.04)
    return fig


def build_didi():
    fig = Figure("didi")
    skin, coat = "#f6d8c0", "#f4f0e8"
    fig.ellipsoid("shoel", "#c45a48", (-0.06, 0.04, 0.03), (0.035, 0.03, 0.05), lat=3, lon=5)
    fig.ellipsoid("shoer", "#c45a48", (0.06, 0.04, 0.03), (0.035, 0.03, 0.05), lat=3, lon=5)
    fig.lathe("coat", coat, [(0.08, 0.16), (0.28, 0.18), (0.50, 0.15)], sx=1.1, sz=0.88, sides=8)
    for index, y in enumerate((0.40, 0.30)):
        fig.ellipsoid("button" + str(index), "#d2ae62", (0, y, 0.16), (0.016, 0.016, 0.008), lat=2, lon=4, metal=0.6, rough=0.32)
    center, radii = (0, 0.68, 0), (0.18, 0.18, 0.17)
    fig.ellipsoid("head", skin, center, radii, lat=6, lon=10)
    face(fig, skin, center, radii, "soft")
    fig.ellipsoid("hood", "#a33b3a", (0, 0.70, -0.03), (0.20, 0.16, 0.15), lat=5, lon=8, phi0=0.15, phi1=2.2)
    fig.ellipsoid("tuft", "#d8b07a", (0.0, 0.84, 0.08), (0.04, 0.04, 0.035), lat=3, lon=5)
    arms(fig, coat, skin, 0.50, 0.18, length=0.20, radius=0.03)
    return fig


BUILDERS = {
    "santa": build_santa, "nora": build_nora, "finn": build_finn, "rose": build_rose,
    "hank": build_hank, "ada": build_ada, "gwen": build_gwen, "pip": build_pip,
    "archie": build_archie, "didi": build_didi,
}


def pack(figures):
    blob = bytearray()
    views = []
    accessors = []
    meshes = []
    materials = []
    material_of = {}
    nodes = []
    mesh_node_of = []

    def view(data, target):
        while len(blob) % 4:
            blob.append(0)
        offset = len(blob)
        blob.extend(data)
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
        return len(views) - 1

    def accessor(view_index, count, kind, ctype, min_value=None, max_value=None):
        entry = {"bufferView": view_index, "componentType": ctype, "count": count, "type": kind}
        if min_value is not None:
            entry["min"] = min_value
            entry["max"] = max_value
        accessors.append(entry)
        return len(accessors) - 1

    for figure in figures:
        child_nodes = []
        grouped = {}
        for part in figure.parts:
            if not part.indices:
                continue
            key = (part.color, part.rough, part.metal, round(part.alpha, 3))
            if key not in material_of:
                red, green, blue = linearize(part.color)
                entry = {
                    "name": part.color,
                    "pbrMetallicRoughness": {
                        "baseColorFactor": [red, green, blue, part.alpha],
                        "metallicFactor": part.metal,
                        "roughnessFactor": part.rough,
                    },
                }
                if part.alpha < 0.999:
                    entry["alphaMode"] = "BLEND"
                material_of[key] = len(materials)
                materials.append(entry)
            positions = struct.pack("<" + "f" * len(part.positions), *part.positions)
            normals = struct.pack("<" + "f" * len(part.normals), *part.normals)
            indices = struct.pack("<" + "I" * len(part.indices), *part.indices)
            position_view = view(positions, 34962)
            normal_view = view(normals, 34962)
            index_view = view(indices, 34963)
            count = len(part.positions) // 3
            xs, ys, zs = part.positions[0::3], part.positions[1::3], part.positions[2::3]
            position_acc = accessor(position_view, count, "VEC3", 5126, [min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)])
            normal_acc = accessor(normal_view, count, "VEC3", 5126)
            index_acc = accessor(index_view, len(part.indices), "SCALAR", 5125)
            meshes.append({"name": figure.name + "_" + part.name, "primitives": [{
                "attributes": {"POSITION": position_acc, "NORMAL": normal_acc},
                "indices": index_acc,
                "material": material_of[key],
            }]})
            node = {"name": part.name, "mesh": len(meshes) - 1}
            if part.group:
                grouped.setdefault(part.group, []).append(len(nodes))
            else:
                child_nodes.append(len(nodes))
            nodes.append(node)
        for group, members in grouped.items():
            nodes.append({"name": group, "children": members})
            child_nodes.append(len(nodes) - 1)
        nodes.append({"name": figure.name, "children": child_nodes})
        mesh_node_of.append(len(nodes) - 1)

    document = {
        "asset": {"version": "2.0", "generator": "apple-town-characters"},
        "scene": 0,
        "scenes": [{"name": "cast", "nodes": mesh_node_of}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    payload = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    while len(payload) % 4:
        payload += b" "
    while len(blob) % 4:
        blob.append(0)
    chunks = b"".join((
        struct.pack("<II", len(payload), 0x4E4F534A), payload,
        struct.pack("<II", len(blob), 0x004E4942), bytes(blob),
    ))
    return struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks


def render_sheet(figures, path):
    cols = len(figures)
    cell_w, cell_h = 160, 230
    width, height = cols * cell_w, cell_h * 2
    image = bytearray([236, 228, 214]) * (width * height)
    light = norm((-0.35, 0.75, 0.55))
    side_light = norm((-0.2, 0.7, 0.2))

    def paint(fig, ox, oy, mode):
        low, high = fig.bounds()
        span = max(high[0] - low[0], high[1] - low[1], high[2] - low[2], 0.01)
        scale = (cell_h - 36) / max(high[1] - low[1], 0.01)
        depth = [1e9] * (cell_w * cell_h)
        tris = []
        for part in fig.parts:
            color = [int(part.color[i:i + 2], 16) for i in (1, 3, 5)]
            positions = part.positions
            normals = part.normals
            for index in range(0, len(part.indices), 3):
                pts = []
                for corner in part.indices[index:index + 3]:
                    pts.append((
                        (positions[corner * 3], positions[corner * 3 + 1], positions[corner * 3 + 2]),
                        (normals[corner * 3], normals[corner * 3 + 1], normals[corner * 3 + 2]),
                    ))
                tris.append((pts, color, part.alpha))
        for pts, color, alpha in tris:
            surface = cross(sub(pts[1][0], pts[0][0]), sub(pts[2][0], pts[0][0]))
            if mode == "front":
                if surface[2] <= 0:
                    continue
            elif surface[0] <= 0:
                continue
            screen = []
            for (x, y, z), normal in pts:
                if mode == "front":
                    sx, sy, sz = x, y, -z
                    shade = dot(normal, light)
                else:
                    sx, sy, sz = z, y, -x
                    shade = dot(normal, side_light)
                px = cell_w * 0.5 + sx * scale
                py = cell_h - 16 - (y - low[1]) * scale
                screen.append((px, py, sz, max(0.18, min(1.0, 0.38 + 0.72 * shade))))
            if len(screen) < 3:
                continue
            xs = [p[0] for p in screen]
            ys = [p[1] for p in screen]
            minx, maxx = max(int(min(xs)), 0), min(int(max(xs)) + 1, cell_w - 1)
            miny, maxy = max(int(min(ys)), 0), min(int(max(ys)) + 1, cell_h - 1)
            area = (screen[1][0] - screen[0][0]) * (screen[2][1] - screen[0][1]) - (screen[2][0] - screen[0][0]) * (screen[1][1] - screen[0][1])
            if abs(area) < 1e-6:
                continue
            for py in range(miny, maxy + 1):
                for px in range(minx, maxx + 1):
                    w0 = ((screen[1][0] - px) * (screen[2][1] - py) - (screen[2][0] - px) * (screen[1][1] - py)) / area
                    w1 = ((screen[2][0] - px) * (screen[0][1] - py) - (screen[0][0] - px) * (screen[2][1] - py)) / area
                    w2 = 1 - w0 - w1
                    if w0 < 0 or w1 < 0 or w2 < 0:
                        continue
                    z = w0 * screen[0][2] + w1 * screen[1][2] + w2 * screen[2][2]
                    slot = py * cell_w + px
                    if z >= depth[slot]:
                        continue
                    depth[slot] = z
                    shade = w0 * screen[0][3] + w1 * screen[1][3] + w2 * screen[2][3]
                    pixel = ((oy + py) * width + (ox + px)) * 3
                    for channel in range(3):
                        ink = int(color[channel] * shade)
                        base = image[pixel + channel]
                        image[pixel + channel] = int(base * (1 - alpha) + ink * alpha)

    for index, fig in enumerate(figures):
        paint(fig, index * cell_w, 0, "front")
        paint(fig, index * cell_w, cell_h, "side")
    raw = b"".join(b"\x00" + bytes(image[y * width * 3:(y + 1) * width * 3]) for y in range(height))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


def main():
    figures = [BUILDERS[name]() for name in CAST]
    manifest = {"asset": "characters.glb", "cast": {}}
    for fig in figures:
        low, high = fig.bounds()
        manifest["cast"][fig.name] = {"height": round(high[1], 3), "triangles": fig.triangles()}
        if low[1] < -0.02 or high[1] < 0.6:
            raise SystemExit(f"{fig.name} 比例异常：y {low[1]:.3f}..{high[1]:.3f}")
        print(f"{fig.name:8} height {high[1]:.2f}  tris {fig.triangles():4d}  y {low[1]:.3f}")
    glb = pack(figures)
    OUT.mkdir(parents=True, exist_ok=True)
    packed = OUT / "characters.glb.gz"
    with gzip.open(packed, "wb", compresslevel=6) as handle:
        handle.write(glb)
    (OUT / "characters.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    preview = Path(__file__).resolve().parent / "_characters_preview.png"
    render_sheet(figures, preview)
    print("GLB", packed.stat().st_size, "preview", preview)


if __name__ == "__main__":
    main()
