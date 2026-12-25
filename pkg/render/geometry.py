"""Small indexed meshes shared by every instance in the miniature park."""

from math import cos, pi, sin, tau

import numpy as np


def surface(rows):
    vertices = [v for row in rows for v in row]
    indices = []
    width = len(rows[0])
    for i in range(len(rows) - 1):
        for j in range(width - 1):
            a = i * width + j
            indices.extend([a, a + 1, a + width, a + 1, a + width + 1, a + width])
    return vertices, indices


def lathe(profile, segments):
    rows = []
    for radius, height, nr, ny in profile:
        row = []
        for i in range(segments + 1):
            a = i * tau / segments
            row.append((radius * cos(a), height, radius * sin(a), nr * cos(a), ny, nr * sin(a)))
        rows.append(row)
    return surface(rows)


def ball(segments):
    angles = np.linspace(-pi / 2, pi / 2, segments // 2 + 1)
    return lathe([(cos(a), sin(a), cos(a), sin(a)) for a in angles], segments)


def rounded_box(radius):
    vertices, indices = [], []
    inner = 1 - radius
    coords = [-1, -1 + radius * 0.42, -inner, inner, 1 - radius * 0.42, 1]
    for axis in range(3):
        for sign in (-1, 1):
            rows = []
            for u in coords:
                row = []
                for v in coords:
                    q = np.roll([sign, u, v], axis)
                    c = np.clip(q, -inner, inner)
                    n = (q - c) / np.linalg.norm(q - c)
                    row.append((*c + radius * n, *n))
                rows.append(row)
            verts, tris = surface(rows)
            indices.extend(i + len(vertices) for i in tris)
            vertices.extend(verts)
    return vertices, indices


def ring():
    return lathe(
        [(0.82 + 0.18 * cos(t), sin(t), cos(t), sin(t)) for t in np.linspace(0, tau, 11)],
        32,
    )


def smile():
    rows = []
    for angle in np.linspace(-0.82, 0.82, 19):
        row = []
        for theta in np.linspace(0, tau, 9):
            radius = 1 + 0.161 * cos(theta)
            row.append(
                (
                    radius * sin(angle),
                    -radius * cos(angle),
                    0.16 * sin(theta),
                    cos(theta) * sin(angle),
                    -cos(theta) * cos(angle),
                    sin(theta),
                )
            )
        rows.append(row)
    return surface(rows)


def star():
    """Beveled five-point star, with a slightly domed face on each side."""
    vertices, indices = [], []
    for side in (-1, 1):
        rings = []
        for radius, z, tilt in [(0, 1, 0), (0.84, 0.73, 0.34), (1, 0, 1)]:
            row = []
            for i in range(11):
                t = i * pi / 5
                r = radius * (0.58 if i % 2 else 1)
                row.append(
                    (
                        sin(t) * r,
                        cos(t) * r,
                        side * z,
                        sin(t) * tilt,
                        cos(t) * tilt,
                        side * (1 - tilt),
                    )
                )
            rings.append(row)
        verts, tris = surface(rings)
        indices.extend(i + len(vertices) for i in tris)
        vertices.extend(verts)
    return vertices, indices


def meshes():
    return {
        "plane": ([(x, 0, z, 0, 1, 0) for x in (-1, 1) for z in (-1, 1)], [0, 1, 2, 2, 3, 1]),
        "ball": ball(24),
        "small": ball(12),
        "pearl": ball(40),
        "block": rounded_box(0.26),
        "tile": rounded_box(0.1),
        "drum": lathe(
            [
                (0, -1, 0, -1),
                (0.91, -1, 0, -1),
                (1, -0.9, 1, 0),
                (1, 0.9, 1, 0),
                (0.91, 1, 0, 1),
                (0, 1, 0, 1),
            ],
            24,
        ),
        "horn": lathe(
            [
                (0, -1, 0, -1),
                (1, -1, 0.92, 0.4),
                (0.32, 0.75, 0.92, 0.4),
                (0.18, 0.96, 0.6, 0.8),
                (0, 1, 0, 1),
            ],
            16,
        ),
        "ring": ring(),
        "star": star(),
        "smile": smile(),
    }
