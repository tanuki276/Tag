"""Instanced OpenGL 3.3 scene, including off-screen Mesa/EGL on Linux CI."""

import sys
from collections import defaultdict
from functools import lru_cache
from math import cos, sin

import moderngl as gl
import numpy as np
from PIL import Image

from pkg.render.geometry import meshes

# World Y points up. Positive Z points toward the viewer.
IDENTITY = np.eye(3)
ZERO = np.zeros(3)


@lru_cache(maxsize=256)
def rgb(hex_color):
    return tuple(n / 255 for n in bytes.fromhex(hex_color.lstrip("#")))


def rotation(yaw=0, pitch=0, roll=0):
    c, s = cos(yaw), sin(yaw)
    a, b = cos(pitch), sin(pitch)
    u, v = cos(roll), sin(roll)
    return np.array(
        [
            (c * u + s * b * v, -c * v + s * b * u, s * a),
            (a * v, a * u, -b),
            (-s * u + c * b * v, s * v + c * b * u, c * a),
        ]
    )


def unit(v):
    return v / np.linalg.norm(v)


def view(eye, target):
    back = unit(eye - target)
    right = unit(np.cross([0, 1, 0], back))
    up = np.cross(back, right)
    matrix = np.eye(4)
    matrix[:3, :3] = [right, up, back]
    matrix[:3, 3] = -matrix[:3, :3] @ eye
    return matrix


def camera(target, height, yaw, elevation, aspect, distance_factor=3.4):
    """Perspective projection with the specified vertical span at the focal plane."""
    distance = height * distance_factor
    eye = np.array(target) + distance * np.array(
        [
            cos(elevation) * sin(yaw),
            sin(elevation),
            cos(elevation) * cos(yaw),
        ]
    )
    focal = 2 * distance_factor
    near, far = distance * 0.25, distance + 65
    projection = np.array(
        [
            [focal / aspect, 0, 0, 0],
            [0, focal, 0, 0],
            [0, 0, (far + near) / (near - far), 2 * near * far / (near - far)],
            [0, 0, -1, 0],
        ]
    )
    return projection @ view(eye, target), eye


class Scene:
    """Groups turn local transformations into per-instance matrices."""

    def __init__(self, data=None, pos=ZERO, basis=IDENTITY):
        self.data = data if data is not None else defaultdict(list)
        self.pos = pos
        self.basis = basis

    def group(self, pos, rot=IDENTITY, scale=1.0):
        return Scene(self.data, self.pos + self.basis @ pos, self.basis @ rot * scale)

    def add(self, shape, pos, scale, color, rot=IDENTITY, material=0):
        basis = self.basis @ rot
        center = self.pos + self.basis @ pos
        # Store each scaled basis vector as a column, followed by the translation.
        self.data[shape].append((*(basis * scale).T.flat, *center, *rgb(color), material))


VERTEX = """
#version 330
in vec3 position;
in vec3 normal;
in vec3 axisX, axisY, axisZ, center;
in vec4 paint;
uniform mat4 vp;
out vec3 world, norm, local;
flat out vec4 pigment;
void main() {
    mat3 model = mat3(axisX, axisY, axisZ);
    local = position;
    world = center + model * position;
    // Orthogonal scaled axes allow a cheap inverse-transpose normal transform.
    norm = normalize(model * (normal / vec3(dot(axisX, axisX), dot(axisY, axisY), dot(axisZ, axisZ))));
    gl_Position = vp * vec4(world, 1.0);
    pigment = paint;
}
"""

SHADOW_VERTEX = """
#version 330
in vec3 position, axisX, axisY, axisZ, center;
uniform mat4 vp;
void main() {
    vec3 world = center + mat3(axisX, axisY, axisZ) * position;
    gl_Position = vp * vec4(world, 1.0);
}
"""

FRAGMENT = """
#version 330
in vec3 world, norm, local;
flat in vec4 pigment;
uniform vec3 eye, sun;
uniform mat4 light;
uniform sampler2DShadow shadowmap;
uniform sampler2DShadow actors;
uniform float seconds;
uniform bool characterPass;
out vec4 frag;
float shadow(vec3 n, sampler2DShadow depth) {
    vec3 q = (light * vec4(world + 0.018 * n, 1.0)).xyz * 0.5 + 0.5;
    if (max(abs(q.x - 0.5), abs(q.y - 0.5)) > 0.498) return 1.0;
    float result = 0.0;
    vec2 texel = 1.35 / vec2(textureSize(depth, 0));
    for (int x = -1; x <= 1; x++)
        for (int y = -1; y <= 1; y++)
            result += texture(depth, vec3(q.xy + vec2(x,y) * texel, q.z - 0.00075));
    return result / 9.0;
}
void main() {
    vec3 n = normalize(norm);
    vec3 v = normalize(eye - world);
    vec3 base = pigment.rgb;
    float mat = pigment.a;
    float facing = clamp(dot(n,v), 0.0, 1.0);
    if (mat == 7.0) {
        frag = vec4(mix(base*(0.92+0.08*n.y), vec3(0.95,1.0,1.0), 0.30), 1.0);
        return;
    }
    if (mat == 4.0) {  // Pastel water, animated caustics
        vec2 q = world.xz;
        float t = seconds * 0.58;
        float w = sin(q.x*1.9+t + sin(q.y*3.1))*0.27 + sin(q.y*3.0-t + sin(q.x*2.1))*0.32;
        float glint = smoothstep(0.38,0.64,w);
        frag = vec4(mix(base, vec3(0.91,1.0,1.0), 0.17 + 0.2 * glint
                     + 0.14 * sin(q.y * 0.18) + 0.10 * sin(q.x * 0.23)),1.0);
        return;
    }
    if (mat == 6.0) {
        // Tiny receiver planes project the moving cast onto the cached park.
        float caster = (1.0 - shadow(n, actors));
        float contact = 1.0 - smoothstep(0.04, 0.49, length(local.xz));
        float mask = 1.0 - smoothstep(0.74, 1.0, length(local.xz));
        frag = vec4(0.082,0.113,0.203,mask * caster * 0.225 + contact * 0.18);
        return;
    }
    float lightFactor = shadow(n, shadowmap);
    if (characterPass) lightFactor = min(lightFactor, shadow(n, actors));
    float diffuse = max(0.0, dot(n,sun)*0.77 + 0.23);
    vec3 hemi = mix(vec3(0.72,0.68,0.74),vec3(0.82,0.87,0.96),n.y*0.5+0.5);
    vec3 color = base * (hemi * 0.91 + vec3(0.41,0.373,0.29) * diffuse * lightFactor);
    // Soft sky rim and a broad satin sheen on the toys.
    float rim = pow(1.0-facing, 2.8) * (0.32+0.68*max(0.0,n.y));
    float spec = max(0.0,dot(n,normalize(sun+v)));
    color += 0.16 * rim + 0.046 * pow(spec,14.0) * lightFactor;
    if (mat == 1.0) { // mochi
        color += 0.089 * rim + 0.07 * pow(spec,20.0) * lightFactor;
        color = mix(color, base, 0.12);
    } else if (mat == 2.0) { // glossy eyes
        color = base * (0.85 + 0.24 * n.y) + 0.42 * pow(spec,65.0) + 0.025 * rim;
    } else if (mat == 3.0) { // golden prizes
        color += vec3(0.16,0.105,0.04) + 0.32 * pow(spec,22.0);
    } else if (mat == 5.0) { // garden floor
        vec2 tile = abs(fract(world.xz+0.5)-0.5);
        color *= 1.0 - 0.034 * smoothstep(0.46,0.5,max(tile.x,tile.y));
        color += 0.015 * (sin(world.x * 2.0)+cos(world.z * 1.7));
    }
    frag = vec4(color, 1.0);
}
"""


class Graphics:
    """Use the same 3D pipeline for a laptop GPU and a headless software driver."""

    def __init__(self, width, height, samples=4):
        self.width, self.height = width, height
        self.ctx = ctx = gl.create_standalone_context(
            require=330, **({"backend": "egl"} if sys.platform.startswith("linux") else {})
        )
        self.program = ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.depth_program = ctx.program(
            vertex_shader=SHADOW_VERTEX, fragment_shader="#version 330\nvoid main(){}"
        )
        self.output = ctx.simple_framebuffer((width, height), components=4)
        self.target = ctx.simple_framebuffer((width, height), samples=min(samples, ctx.max_samples))
        self.backdrop = ctx.simple_framebuffer((width, height), samples=self.target.samples)
        self.background_key = None
        self.moving = ctx.depth_texture((1024, 1024))
        self.moving.repeat_x = self.moving.repeat_y = False
        self.moving_target = ctx.framebuffer(depth_attachment=self.moving)
        self.shadow = ctx.depth_texture((1536, 1536))
        self.shadow.repeat_x = self.shadow.repeat_y = False
        self.shadow.filter = (gl.LINEAR, gl.LINEAR)
        self.depth_target = ctx.framebuffer(depth_attachment=self.shadow)
        self.resources = {}
        for name, (vertices, triangles) in meshes().items():
            vb = ctx.buffer(np.asarray(vertices, "f4"))
            ib = ctx.buffer(np.asarray(triangles, "i4"))
            self.resources[name] = vb, ib
        self.sun = unit(np.array([-0.55, 1.0, 0.38]))
        self.light = np.diag([0.087, 0.087, -0.033, 1]) @ view(20 * self.sun, ZERO)
        self.light[2, 3] -= 0.66
        self.program["sun"].value = tuple(self.sun)
        self.program["light"].write(self.light.T.astype("f4").tobytes())
        self.depth_program["vp"].write(self.light.T.astype("f4").tobytes())
        self.program["shadowmap"].value = 0
        self.program["actors"].value = 1
        self.batches = {}
        ctx.enable(gl.DEPTH_TEST)

    def upload(self, key, scene):
        """Static board remains resident. Reuse buffers for animated characters."""
        if self.background_key and self.background_key[0] == key:
            self.background_key = None
        batch = self.batches.setdefault(key, {})
        for kind in batch:
            batch[kind]["count"] = 0
        for kind, entries in scene.data.items():
            if not entries:
                continue
            data = np.asarray(entries, "f4")
            if kind not in batch:
                vb, ib = self.resources[kind]
                instances = self.ctx.buffer(reserve=max(1024, data.nbytes), dynamic=True)
                common = ("axisX", "axisY", "axisZ", "center")
                regular = self.ctx.vertex_array(
                    self.program,
                    [
                        (vb, "3f 3f", "position", "normal"),
                        (instances, "3f 3f 3f 3f 4f /i", *common, "paint"),
                    ],
                    ib,
                )
                depth = self.ctx.vertex_array(
                    self.depth_program,
                    [
                        (vb, "3f 12x", "position"),
                        (instances, "3f 3f 3f 3f 16x /i", *common),
                    ],
                    ib,
                )
                batch[kind] = {"buffer": instances, "depth": depth, "scene": regular}
            obj = batch[kind]
            if data.nbytes > obj["buffer"].size:
                obj["buffer"].orphan(data.nbytes * 2)
            obj["buffer"].write(data)
            obj["count"] = len(entries)

    def _draw(self, keys, stage):
        for key in keys:
            for obj in self.batches[key].values():
                if obj["count"]:
                    obj[stage].render(instances=obj["count"])

    def render(self, layers, camera_view, seconds, *, background=None, shadows=None):
        """Cache both color and depth of a fixed shot, keeping real 3D occlusion."""
        vp, eye = camera_view
        matrix = vp.T.astype("f4").tobytes()
        self.program["vp"].write(matrix)
        self.program["eye"].value = tuple(eye)
        self.program["seconds"].value = seconds
        self.program["characterPass"].value = False
        if not background or self.background_key != (background, matrix):
            static = [background] if background else layers
            self.depth_target.use()
            self.depth_target.clear()
            self._draw(static, "depth")
            self.backdrop.use()
            self.backdrop.clear(0.68, 0.9, 1.0, 1.0)
            self.shadow.use(0)
            self.moving.use(1)
            self._draw(static, "scene")
            self.background_key = (background, matrix)
        if background:
            self.ctx.copy_framebuffer(self.target, self.backdrop)
            if "paint" in layers:
                self.target.use()
                self.shadow.use(0)
                self._draw(["paint"], "scene")
                layers = [key for key in layers if key != "paint"]
            if shadows:
                self.moving_target.use()
                self.moving_target.clear()
                self._draw(layers, "depth")
                self.target.use()
                self.moving.use(1)
                self.ctx.enable(gl.BLEND)
                self.target.depth_mask = False
                self._draw([shadows], "scene")
                self.target.depth_mask = True
                self.ctx.disable(gl.BLEND)
            self.target.use()
            self.shadow.use(0)
            self.program["characterPass"].value = True
            self._draw(layers, "scene")
        self.ctx.copy_framebuffer(self.output, self.target if background else self.backdrop)
        return Image.frombytes(
            "RGB", self.output.size, self.output.read(components=3), "raw", "RGB", 0, -1
        )

    def close(self):
        self.ctx.release()
