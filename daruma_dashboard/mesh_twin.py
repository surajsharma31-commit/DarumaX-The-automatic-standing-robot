from __future__ import annotations

import math
import struct
from pathlib import Path
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk


PIVOT_LOWER = (0.06070, -0.07900, 0.099606)
PIVOT_UPPER = (0.07810, -0.09640, 0.144606)
AXIS_LOWER = (1.0, 0.0, 0.0)
AXIS_UPPER = (0.0, 1.0, 0.0)

PARTS = (
    # Axis palette: base/foot = Z blue, lower link = X red, upper link = Y green.
    ("foot", (18, 22, 29)),
    ("ATOM", (18, 22, 29)),
    ("servo1", (142, 43, 58)),
    ("arm1", (255, 83, 101)),
    ("servo2", (31, 119, 82)),
    ("arm2", (52, 211, 137)),
)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v):
    return math.sqrt(_dot(v, v))


def _unit(v):
    n = _norm(v)
    if n < 1e-12:
        return (0.0, 0.0, 1.0)
    return (v[0] / n, v[1] / n, v[2] / n)


def _rotate_about(point, pivot, axis, angle):
    axis = _unit(axis)
    v = (point[0] - pivot[0], point[1] - pivot[1], point[2] - pivot[2])
    c, s = math.cos(angle), math.sin(angle)
    av = _cross(axis, v)
    d = _dot(axis, v) * (1.0 - c)
    return (
        pivot[0] + v[0] * c + av[0] * s + axis[0] * d,
        pivot[1] + v[1] * c + av[1] * s + axis[1] * d,
        pivot[2] + v[2] * c + av[2] * s + axis[2] * d,
    )


def _body_rotation_from_up(up):
    # Find the shortest rotation that takes the measured body-frame up vector
    # onto world +Z. Absolute yaw is not observable from this IMU alone.
    a = _unit(up)
    b = (0.0, 0.0, 1.0)
    v = _cross(a, b)
    s = _norm(v)
    c = max(-1.0, min(1.0, _dot(a, b)))
    if s < 1e-9:
        if c > 0:
            return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        return ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))

    k = (
        (0.0, -v[2], v[1]),
        (v[2], 0.0, -v[0]),
        (-v[1], v[0], 0.0),
    )
    k2 = tuple(
        tuple(sum(k[i][m] * k[m][j] for m in range(3)) for j in range(3))
        for i in range(3)
    )
    factor = (1.0 - c) / (s * s)
    return tuple(
        tuple((1.0 if i == j else 0.0) + k[i][j] + k2[i][j] * factor for j in range(3))
        for i in range(3)
    )


def _mat_vec(matrix, v):
    return tuple(sum(matrix[i][j] * v[j] for j in range(3)) for i in range(3))


def _load_stl(path: Path):
    data = path.read_bytes()
    triangles = []
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if len(data) == 84 + count * 50:
            for i in range(count):
                values = struct.unpack_from("<12fH", data, 84 + i * 50)
                triangles.append((values[3:6], values[6:9], values[9:12]))
            return triangles

    # ASCII STL fallback.
    vertices = []
    for line in data.decode("ascii", errors="ignore").splitlines():
        fields = line.strip().split()
        if len(fields) == 4 and fields[0].lower() == "vertex":
            vertices.append(tuple(float(x) for x in fields[1:4]))
            if len(vertices) == 3:
                triangles.append(tuple(vertices))
                vertices = []
    return triangles


def _shade(rgb, normal, light):
    n = _unit(normal)
    diffuse = abs(_dot(n, light))
    factor = 0.68 + 0.32 * diffuse
    vals = [max(0, min(255, int(channel * factor))) for channel in rgb]
    return "#%02x%02x%02x" % tuple(vals)


class MeshTwin(tk.Canvas):
    """Simple software-rendered live twin from the project's own binary STL meshes."""

    def __init__(self, parent, asset_dir: Path, height=330):
        super().__init__(parent, height=height, bg="#101722",
                         highlightthickness=0)
        self.asset_dir = Path(asset_dir)
        self.meshes = {}
        self.load_error = None
        self.pose = (0.0, 0.0, 1.0, 0.0, 0.0)
        self.target_pose = self.pose
        self.camera_yaw = math.atan2(-2.4, 1.6)
        self.camera_elev = math.atan2(1.7, math.sqrt(1.6 * 1.6 + 2.4 * 2.4))
        self.zoom = 1.0
        self._drag = None
        self._photo = None
        self._image_item = None
        self._anim_pending = False
        self._redraw_pending = False
        self.bind("<Configure>", lambda _event: self._schedule_redraw())
        self.bind("<ButtonPress-1>", self._start_drag)
        self.bind("<B1-Motion>", self._drag_camera)
        self.bind("<ButtonRelease-1>", lambda _event: setattr(self, "_drag", None))
        self.bind("<MouseWheel>", self._zoom_camera)
        try:
            for name, _color in PARTS:
                file = self.asset_dir / f"{name}.stl"
                self.meshes[name] = _load_stl(file)
                if not self.meshes[name]:
                    raise ValueError(f"No triangles found in {file.name}")
        except Exception as exc:
            self.load_error = str(exc)
        self._schedule_animation()

    def set_pose(self, up_x, up_y, up_z, lower_rad, upper_rad):
        self.target_pose = (up_x, up_y, up_z, lower_rad, upper_rad)
        self._schedule_animation()

    def _schedule_animation(self, delay=33):
        if not self._anim_pending:
            self._anim_pending = True
            self.after(delay, self._animate)

    def _animate(self):
        self._anim_pending = False
        # Ease toward the latest sensor frame so packet timing is not visible
        # as jerky jumps. The IMU remains the source of pose data.
        current, target = self.pose, self.target_pose
        difference = max(abs(t - c) for c, t in zip(current, target))
        if difference < 0.002:
            self.pose = target
        else:
            alpha = 0.34
            self.pose = tuple(c + (t - c) * alpha for c, t in zip(current, target))
        if difference >= 0.002:
            self.redraw()
            self._schedule_animation()
        elif difference > 0:
            self.redraw()

    def _schedule_redraw(self):
        if not self._redraw_pending:
            self._redraw_pending = True
            self.after_idle(self._redraw_idle)

    def _redraw_idle(self):
        self._redraw_pending = False
        self.redraw()

    def _start_drag(self, event):
        self._drag = (event.x, event.y, self.camera_yaw, self.camera_elev)

    def _drag_camera(self, event):
        if self._drag is None:
            return
        x, y, yaw, elev = self._drag
        self.camera_yaw = yaw + (event.x - x) * 0.012
        self.camera_elev = max(-1.35, min(1.35, elev + (event.y - y) * 0.009))
        self._schedule_redraw()

    def _zoom_camera(self, event):
        self.zoom = max(0.55, min(2.6, self.zoom * (1.12 if event.delta > 0 else 0.89)))
        self._schedule_redraw()

    def _joint_transform(self, name, point, lower, upper):
        if name in ("arm1", "servo2"):
            return _rotate_about(point, PIVOT_LOWER, AXIS_LOWER, lower)
        if name == "arm2":
            p = _rotate_about(point, PIVOT_UPPER, AXIS_UPPER, upper)
            return _rotate_about(p, PIVOT_LOWER, AXIS_LOWER, lower)
        return point

    def redraw(self):
        self.delete("overlay")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 100 or height < 100:
            return

        if self.load_error:
            if self._image_item is not None:
                self.delete(self._image_item)
                self._image_item = None
            self.create_text(width / 2, height / 2, text=f"Could not load robot meshes:\n{self.load_error}",
                             fill="#ff8e8e", font=("Segoe UI", 10), justify="center",
                             tags="overlay")
            return

        up_x, up_y, up_z, lower, upper = self.pose
        body_rotation = _body_rotation_from_up((up_x, up_y, up_z))

        # Camera looking from front-right and slightly above; orthographic projection.
        horizontal = math.cos(self.camera_elev)
        camera_dir = _unit((horizontal * math.cos(self.camera_yaw),
                            horizontal * math.sin(self.camera_yaw),
                            math.sin(self.camera_elev)))
        forward = (-camera_dir[0], -camera_dir[1], -camera_dir[2])
        world_up = (0.0, 0.0, 1.0)
        right = _unit(_cross(forward, world_up))
        view_up = _unit(_cross(right, forward))
        light = _unit((0.35, -0.45, 0.82))

        projected_tris = []
        all_xy = []
        for name, color in PARTS:
            triangles = self.meshes.get(name, ())
            for tri in triangles:
                world = []
                for vertex in tri:
                    p = self._joint_transform(name, vertex, lower, upper)
                    world.append(_mat_vec(body_rotation, p))
                normal = _cross(
                    (world[1][0] - world[0][0], world[1][1] - world[0][1], world[1][2] - world[0][2]),
                    (world[2][0] - world[0][0], world[2][1] - world[0][1], world[2][2] - world[0][2]),
                )
                center = tuple(sum(p[k] for p in world) / 3.0 for k in range(3))
                depth = _dot(center, camera_dir)
                camera_points = [( _dot(p, right), _dot(p, view_up) ) for p in world]
                all_xy.extend(camera_points)
                projected_tris.append((depth, camera_points, _shade(color, normal, light)))

        if not projected_tris:
            return

        min_x = min(p[0] for p in all_xy)
        max_x = max(p[0] for p in all_xy)
        min_y = min(p[1] for p in all_xy)
        max_y = max(p[1] for p in all_xy)
        span_x = max(max_x - min_x, 1e-6)
        span_y = max(max_y - min_y, 1e-6)
        scale = min((width - 36) / span_x, (height - 42) / span_y) * self.zoom
        center_x = (min_x + max_x) / 2.0
        center_y = (min_y + max_y) / 2.0
        screen_cx, screen_cy = width / 2.0, height / 2.0 + 2

        # Painter's order: far triangles first, near triangles last.
        projected_tris.sort(key=lambda item: item[0])
        # Pillow composites the STL facets into one image; this avoids creating
        # and deleting thousands of Tk canvas objects on every frame.
        image = Image.new("RGB", (width, height), "#101722")
        draw = ImageDraw.Draw(image)
        for _depth, points, fill in projected_tris:
            coords = [(screen_cx + (x - center_x) * scale,
                       screen_cy - (y - center_y) * scale) for x, y in points]
            area = abs((coords[1][0] - coords[0][0]) * (coords[2][1] - coords[0][1])
                       - (coords[2][0] - coords[0][0]) * (coords[1][1] - coords[0][1]))
            if area < 0.18:
                continue
            draw.polygon(coords, fill=fill, outline="#b8c4d3")

        self._photo = ImageTk.PhotoImage(image=image)
        if self._image_item is None:
            self._image_item = self.create_image(0, 0, anchor="nw", image=self._photo)
            self.tag_lower(self._image_item)
        else:
            self.itemconfigure(self._image_item, image=self._photo)
        self.delete("overlay")
        self.create_text(12, 10, anchor="nw", text="LIVE 3D TWIN   •   drag to orbit  •  wheel to zoom",
                         fill="#c5d2e2", font=("Segoe UI", 9, "bold"), tags="overlay")
        self.create_text(width - 12, height - 10, anchor="se",
                         text=f"LOWER {lower:+.2f} rad     UPPER {upper:+.2f} rad    •    yaw unreferenced",
                         fill="#aab9cc", font=("Segoe UI", 9), tags="overlay")


        # Fixed world-axis compass: X red, Y green, Z blue.
        axis_origin = (48, height - 48)
        axis_len = 27
        for label, axis, color in (("X", (1.0, 0.0, 0.0), "#ff6f7d"),
                                   ("Y", (0.0, 1.0, 0.0), "#53df9b"),
                                   ("Z", (0.0, 0.0, 1.0), "#62aaff")):
            endpoint = (axis_origin[0] + axis_len * _dot(axis, right),
                        axis_origin[1] - axis_len * _dot(axis, view_up))
            self.create_line(*axis_origin, *endpoint, fill=color, width=3,
                             arrow=tk.LAST, tags="overlay")
            self.create_text(endpoint[0] + 7, endpoint[1], text=label, fill=color,
                             font=("Segoe UI", 9, "bold"), tags="overlay")
        # Part-color legend, paired with the XYZ compass.
        legend = (("BASE", "#667080"), ("LOWER ARM / SERVO • X", "#ff5365"),
                  ("UPPER ARM / SERVO • Y", "#34d389"), ("Z AXIS", "#62aaff"))
        lx, ly = width - 205, 36
        for index, (label, color) in enumerate(legend):
            y = ly + index * 17
            self.create_rectangle(lx, y, lx + 9, y + 9, fill=color, outline=color, tags="overlay")
            self.create_text(lx + 15, y + 4, anchor="w", text=label, fill="#dce8f7",
                             font=("Segoe UI", 8, "bold"), tags="overlay")
class ServoPreview(tk.Canvas):
    """Small interactive 3D preview of one servo STL beside its controls."""

    def __init__(self, parent, stl_path: Path, title: str, height=156):
        super().__init__(parent, width=94, height=height, bg="#101722", highlightthickness=0)
        self.title = title
        self.triangles = []
        self.load_error = None
        self.azimuth = -0.75
        self.elevation = 0.48
        self.drag = None
        self.photo = None
        self.image_item = None
        self.bind("<Configure>", lambda _event: self.redraw())
        self.bind("<ButtonPress-1>", self._start_drag)
        self.bind("<B1-Motion>", self._drag_camera)
        self.bind("<ButtonRelease-1>", lambda _event: setattr(self, "drag", None))
        try:
            self.triangles = _load_stl(Path(stl_path))
            if not self.triangles:
                raise ValueError(f"No triangles in {Path(stl_path).name}")
        except Exception as exc:
            self.load_error = str(exc)

    def _start_drag(self, event):
        self.drag = (event.x, event.y, self.azimuth, self.elevation)

    def _drag_camera(self, event):
        if self.drag:
            x, y, az, el = self.drag
            self.azimuth = az + (event.x - x) * 0.014
            self.elevation = max(-1.25, min(1.25, el + (event.y - y) * 0.012))
            self.redraw()

    def redraw(self):
        self.delete("preview-label")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 80 or height < 100:
            return
        if self.load_error:
            self.create_text(width / 2, height / 2, text=self.load_error,
                             fill="#ff9999", width=width - 12, tags="preview-label")
            return
        camera = _unit((math.cos(self.elevation) * math.cos(self.azimuth),
                        math.cos(self.elevation) * math.sin(self.azimuth),
                        math.sin(self.elevation)))
        forward = (-camera[0], -camera[1], -camera[2])
        right = _unit(_cross(forward, (0.0, 0.0, 1.0)))
        view_up = _unit(_cross(right, forward))
        projected = []
        all_xy = []
        light = _unit((0.35, -0.45, 0.82))
        for tri in self.triangles:
            points = [( _dot(p, right), _dot(p, view_up) ) for p in tri]
            all_xy.extend(points)
            normal = _cross((tri[1][0] - tri[0][0], tri[1][1] - tri[0][1], tri[1][2] - tri[0][2]),
                            (tri[2][0] - tri[0][0], tri[2][1] - tri[0][1], tri[2][2] - tri[0][2]))
            center = tuple(sum(p[k] for p in tri) / 3 for k in range(3))
            projected.append((_dot(center, camera), points, _shade((241, 246, 252), normal, light)))
        min_x, max_x = min(p[0] for p in all_xy), max(p[0] for p in all_xy)
        min_y, max_y = min(p[1] for p in all_xy), max(p[1] for p in all_xy)
        span_x, span_y = max(max_x - min_x, 1e-6), max(max_y - min_y, 1e-6)
        scale = min((width - 24) / span_x, (height - 36) / span_y)
        cx, cy = (min_x + max_x) / 2, (min_y + max_y) / 2
        image = Image.new("RGB", (width, height), "#101722")
        draw = ImageDraw.Draw(image)
        projected.sort(key=lambda item: item[0])
        for _depth, points, fill in projected:
            coords = [(width / 2 + (x - cx) * scale, height / 2 + 5 - (y - cy) * scale)
                      for x, y in points]
            draw.polygon(coords, fill=fill, outline="#b8c4d3")
        self.photo = ImageTk.PhotoImage(image=image)
        if self.image_item is None:
            self.image_item = self.create_image(0, 0, anchor="nw", image=self.photo)
        else:
            self.itemconfigure(self.image_item, image=self.photo)
        self.tag_lower(self.image_item)
        self.create_text(width / 2, height - 8, text=self.title,
                         fill="#c4d2e4", font=("Segoe UI", 8), tags="preview-label")





