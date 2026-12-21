from __future__ import annotations

import csv
import math
import queue
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

import serial
from mesh_twin import MeshTwin, ServoPreview


APP_DIR = Path(__file__).resolve().parent
PACKAGED_ASSET_DIR = APP_DIR / "assets"
PROJECT_ASSET_DIR = APP_DIR.parent / "RL" / "assets"
ASSET_DIR = PACKAGED_ASSET_DIR if PACKAGED_ASSET_DIR.is_dir() else PROJECT_ASSET_DIR
LOG_DIR = APP_DIR / "logs"
BAUD_RATE = 115200

# Matches the live telemetry line emitted by SelfRisingRobot/src/main.cpp.
TELEMETRY_RE = re.compile(
    r"up\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)"
    r"\s+acc\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)"
    r"\s+gyro\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)"
    r"\s+act\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)"
    r"\s+pol\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)"
    r"\s+([A-Z_]+)\s+bias\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)"
    r"\s+\(policy\s+(\d+)\s+us,\s*imu\s+(\d+)\s+us,\s*fails\s+(\d+)\)"
)


def parse_telemetry(line: str) -> dict | None:
    match = TELEMETRY_RE.search(line)
    if not match:
        return None
    vals = match.groups()
    nums = [float(x) for i, x in enumerate(vals) if i != 13 and i < 17]
    return {
        "up_x": nums[0], "up_y": nums[1], "up_z": nums[2],
        "acc_x": nums[3], "acc_y": nums[4], "acc_z": nums[5],
        "gyro_x": nums[6], "gyro_y": nums[7], "gyro_z": nums[8],
        "act_lower": nums[9], "act_upper": nums[10],
        "pol_lower": nums[11], "pol_upper": nums[12],
        "state": vals[13],
        "bias_x": nums[13], "bias_y": nums[14], "bias_z": nums[15],
        "policy_us": int(vals[17]), "imu_us": int(vals[18]), "fails": int(vals[19]),
    }


def pulse_us(command_rad: float, manual=False) -> float:
    # AUTO keeps 750 us/rad. Manual mode maps +-90 degrees to 500-2500 us.
    us_per_rad = 2000.0 / math.pi if manual else 750.0
    return max(500.0, min(2500.0, 1500.0 + command_rad * us_per_rad))


class ServoControl(ttk.Frame):
    """Vertical applied-command meter with readable angle and pulse details."""

    def __init__(self, parent, title: str, pin: int, accent: str,
                 stl_path: Path, on_change):
        super().__init__(parent, style="Card.TFrame", padding=10)
        self.accent = accent
        self.value = 0.0
        self.angle_var = tk.StringVar(value="+0.0°")
        self.rad_var = tk.StringVar(value="0.00 rad")
        self.pulse_var = tk.StringVar(value="1500 µs")
        self.policy_var = tk.StringVar(value="Policy: +0.00 rad")
        self.target_var = tk.StringVar(value="Target: +0.00 rad (+0°)")
        self.on_change = on_change
        self.enabled = False
        self._syncing = False

        title_label = ttk.Label(self, text=title, style="Card.TLabel",
                                font=("Segoe UI", 11, "bold"))
        title_label.pack(anchor="w")
        title_label.configure(foreground=accent)
        ttk.Label(self, text=f"GPIO {pin}  •  drag model to rotate", style="Muted.Card.TLabel",
                  font=("Segoe UI", 8)).pack(anchor="w")
        body = ttk.Frame(self, style="Card.TFrame")
        body.pack(fill="x", expand=True, pady=(6, 0))
        servo_number = 1 if pin == 4 else 2
        self.preview = ServoPreview(body, stl_path, title=f"SERVO {servo_number}", height=142)
        self.preview.pack(side="left", padx=(0, 8))
        self.meter = tk.Canvas(body, width=40, height=142, bg="#151f2e", highlightthickness=0)
        self.meter.pack(side="left", padx=(0, 8))
        scale_frame = ttk.Frame(body, style="Card.TFrame")
        scale_frame.pack(side="left", padx=(0, 7))
        ttk.Label(scale_frame, text="TARGET", style="Muted.Card.TLabel",
                  font=("Segoe UI", 7, "bold")).pack()
        ttk.Label(scale_frame, text="+90°", style="Muted.Card.TLabel",
                  font=("Segoe UI", 7)).pack()
        self.scale = tk.Scale(scale_frame, from_=1.57, to=-1.57, resolution=0.02,
                              orient=tk.VERTICAL, length=108, width=14, sliderlength=15,
                              showvalue=False, command=self._scale_changed,
                              bg="#151f2e", fg="#aab9cc", troughcolor="#39495e",
                              activebackground=accent, highlightthickness=0,
                              bd=0, state=tk.DISABLED)
        self.scale.pack()
        ttk.Label(scale_frame, text="−90°", style="Muted.Card.TLabel",
                  font=("Segoe UI", 7)).pack()
        details = ttk.Frame(body, style="Card.TFrame", width=130)
        details.pack(side="left", fill="both", expand=True, anchor="n", pady=3)
        details.pack_propagate(False)
        ttk.Label(details, text="APPLIED ANGLE", style="Muted.Card.TLabel",
                  font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.angle_label = ttk.Label(details, textvariable=self.angle_var, style="ServoValue.TLabel",
                                     font=("Segoe UI", 20, "bold"))
        self.angle_label.pack(anchor="w", pady=(0, 3))
        ttk.Label(details, textvariable=self.rad_var, style="Card.TLabel",
                  font=("Segoe UI", 9)).pack(anchor="w", pady=1)
        ttk.Label(details, textvariable=self.pulse_var, style="Card.TLabel",
                  font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=1)
        ttk.Separator(details).pack(fill="x", pady=4)
        ttk.Label(details, textvariable=self.target_var, style="Card.TLabel",
                  font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 2))
        ttk.Label(details, textvariable=self.policy_var, style="Muted.Card.TLabel",
                  wraplength=125, justify="left", font=("Segoe UI", 8)).pack(anchor="w")
        self.angle_label.configure(foreground=accent)
        self.meter.bind("<Configure>", lambda _event: self.redraw())
        self.redraw()

    def _scale_changed(self, value):
        target = float(value)
        self.target_var.set(f"Target: {target:+.2f} rad ({math.degrees(target):+.0f}°)")
        if self.enabled and not self._syncing:
            self.on_change(target)

    def set_enabled(self, enabled: bool):
        self.enabled = enabled
        self.scale.configure(state=tk.NORMAL if enabled else tk.DISABLED)

    def set_slider(self, value: float):
        self._syncing = True
        self.scale.set(max(-1.5708, min(1.5708, value)))
        self._syncing = False
        target = self.scale.get()
        self.target_var.set(f"Target: {target:+.2f} rad ({math.degrees(target):+.0f}°)")

    def set_value(self, value: float, policy: float, manual=False, update_slider=True):
        self.value = value
        self.angle_var.set(f"{math.degrees(value):+.1f}°")
        self.rad_var.set(f"{value:+.3f} rad")
        self.pulse_var.set(f"{pulse_us(value, manual):.0f} µs  •  pulse estimate")
        self.policy_var.set(f"Policy: {policy:+.2f} rad ({math.degrees(policy):+.0f}°)")
        if update_slider:
            self.set_slider(value)
        self.redraw()

    def redraw(self):
        c = self.meter
        c.delete("all")
        w, h = max(c.winfo_width(), 44), max(c.winfo_height(), 142)
        x, top, bottom = w / 2, 20, h - 20
        mid = (top + bottom) / 2
        extent = (bottom - top) / 2 - 4
        shown = max(-1.57, min(1.57, self.value))
        y = mid - (shown / 1.57) * extent
        c.create_text(x, 10, text="+90°", fill="#9aabbe", font=("Segoe UI", 7))
        c.create_text(x, h - 9, text="−90°", fill="#9aabbe", font=("Segoe UI", 7))
        c.create_line(x, top + 8, x, bottom - 8, fill="#39495e", width=10, capstyle=tk.ROUND)
        c.create_line(x - 12, mid, x + 12, mid, fill="#aab9cc", width=2)
        c.create_text(x + 10, mid, text="0", anchor="w", fill="#d7e1ef", font=("Segoe UI", 7))
        c.create_line(x, mid, x, y, fill=self.accent, width=9, capstyle=tk.ROUND)
        c.create_oval(x - 9, y - 9, x + 9, y + 9, fill=self.accent, outline="#f1f6fc", width=2)


class Orientation3D(tk.Canvas):
    """3D gravity/up-vector view with body plane and orbitable axes."""

    def __init__(self, parent, height=300):
        super().__init__(parent, height=height, bg="#101722", highlightthickness=0)
        self.up = (0.0, 0.0, 1.0)
        self.azimuth = -0.72
        self.elevation = 0.48
        self.drag = None
        self.bind("<Configure>", lambda _event: self.redraw())
        self.bind("<ButtonPress-1>", self._start_drag)
        self.bind("<B1-Motion>", self._move_camera)
        self.bind("<ButtonRelease-1>", lambda _event: setattr(self, "drag", None))

    def set_up(self, x, y, z):
        self.up = (x, y, z)
        self.redraw()

    def _start_drag(self, event):
        self.drag = (event.x, event.y, self.azimuth, self.elevation)

    def _move_camera(self, event):
        if self.drag:
            x, y, az, el = self.drag
            self.azimuth = az + (event.x - x) * 0.012
            self.elevation = max(-1.25, min(1.25, el + (event.y - y) * 0.01))
            self.redraw()

    def _project(self, p, scale, cx, cy):
        ca, sa = math.cos(self.azimuth), math.sin(self.azimuth)
        ce, se = math.cos(self.elevation), math.sin(self.elevation)
        sx = p[0] * ca - p[1] * sa
        sy = (p[0] * sa + p[1] * ca) * se - p[2] * ce
        return cx + sx * scale, cy + sy * scale

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 100 or h < 120:
            return
        cx, cy = w / 2, h * 0.58
        scale = min(w * 0.35, h * 0.30)
        self.create_text(12, 10, anchor="nw", text="3D TILT / GRAVITY VECTOR",
                         fill="#dce8f7", font=("Segoe UI", 9, "bold"))
        # Floor grid in world XY plane.
        for k in range(-2, 3):
            q = k * 0.5
            for a, b in (((-1.0, q, 0), (1.0, q, 0)), ((q, -1.0, 0), (q, 1.0, 0))):
                p1, p2 = self._project(a, scale, cx, cy), self._project(b, scale, cx, cy)
                self.create_line(*p1, *p2, fill="#26364b", width=1)
        origin = self._project((0, 0, 0), scale, cx, cy)
        axes = (("X", (1.15, 0, 0), "#ff6f7d"),
                ("Y", (0, 1.15, 0), "#53df9b"),
                ("Z", (0, 0, 1.15), "#62aaff"))
        for label, end, color in axes:
            xy = self._project(end, scale, cx, cy)
            self.create_line(*origin, *xy, fill=color, width=2, arrow=tk.LAST)
            self.create_text(xy[0] + 7, xy[1], text=label, fill=color,
                             font=("Segoe UI", 9, "bold"))

        up = self.up
        length = math.sqrt(sum(v * v for v in up)) or 1.0
        u = tuple(v / length for v in up)
        ref = (0.0, 0.0, 1.0) if abs(u[2]) < 0.92 else (1.0, 0.0, 0.0)
        side = (ref[1] * u[2] - ref[2] * u[1],
                ref[2] * u[0] - ref[0] * u[2],
                ref[0] * u[1] - ref[1] * u[0])
        side_len = math.sqrt(sum(v * v for v in side)) or 1.0
        side = tuple(v / side_len for v in side)
        other = (u[1] * side[2] - u[2] * side[1],
                 u[2] * side[0] - u[0] * side[2],
                 u[0] * side[1] - u[1] * side[0])
        corners = []
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            corners.append(tuple(0.34 * (a * side[i] + b * other[i]) for i in range(3)))
        screen = [self._project(p, scale, cx, cy) for p in corners]
        self.create_polygon(*[v for p in screen for v in p], fill="#1b3443",
                            outline="#53dfc2", width=2)
        tip = self._project(tuple(0.96 * v for v in u), scale, cx, cy)
        self.create_line(*origin, *tip, fill="#ffd166", width=4, arrow=tk.LAST)
        self.create_text(12, h - 12, anchor="sw",
                         text=f"up  X {up[0]:+.2f}   Y {up[1]:+.2f}   Z {up[2]:+.2f}   •   drag to orbit",
                         fill="#c4d2e4", font=("Segoe UI", 8))


class OrientationGraph(tk.Canvas):
    """Scrolling roll/pitch history with an adjustable time window."""

    def __init__(self, parent, height=178):
        super().__init__(parent, height=height, bg="#101b2d", highlightthickness=0)
        self.samples = deque()
        self.window_seconds = 30
        self.bind("<Configure>", lambda _event: self.redraw())
        self.bind("<MouseWheel>", self._change_window)

    def add_sample(self, when, roll, pitch):
        self.samples.append((when, roll, pitch))
        cutoff = when - 120
        while self.samples and self.samples[0][0] < cutoff:
            self.samples.popleft()
        self.redraw()

    def _change_window(self, event):
        self.window_seconds = max(10, min(120, self.window_seconds + (-10 if event.delta > 0 else 10)))
        self.redraw()

    def redraw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 120 or height < 90:
            return
        left, right, top, bottom = 42, width - 14, 30, height - 24
        now = time.monotonic()
        start = now - self.window_seconds
        visible = [sample for sample in self.samples if sample[0] >= start]
        limit = max(10, min(180, math.ceil(max(
            [abs(v) for _, r, p in visible for v in (r, p)] or [10]
        ) / 10) * 10))

        self.create_text(12, 9, anchor="nw", text="ORIENTATION HISTORY",
                         fill="#dce8f7", font=("Segoe UI", 9, "bold"))
        self.create_text(width - 12, 9, anchor="ne", text=f"last {self.window_seconds}s • wheel to adjust",
                         fill="#8ea3bc", font=("Segoe UI", 8))
        for index in range(5):
            frac = index / 4
            y = top + frac * (bottom - top)
            val = limit - frac * 2 * limit
            self.create_line(left, y, right, y, fill="#26364b")
            self.create_text(left - 6, y, text=f"{val:+.0f}°", anchor="e",
                             fill="#91a5bc", font=("Segoe UI", 8))
        for sec in range(0, self.window_seconds + 1, max(5, self.window_seconds // 6)):
            x = right - (sec / self.window_seconds) * (right - left)
            self.create_line(x, top, x, bottom, fill="#1c2a3d")
            self.create_text(x, bottom + 12, text=f"-{sec}s" if sec else "now",
                             fill="#91a5bc", font=("Segoe UI", 8))

        def draw_trace(slot, color):
            points = []
            for stamp, roll, pitch in visible:
                value = roll if slot == 1 else pitch
                x = right - ((now - stamp) / self.window_seconds) * (right - left)
                y = bottom - ((value + limit) / (2 * limit)) * (bottom - top)
                points.extend((x, y))
            if len(points) >= 4:
                self.create_line(*points, fill=color, width=2, smooth=True, splinesteps=8)

        draw_trace(1, "#43dfc0")
        draw_trace(2, "#ffad66")
        self.create_line(width - 205, 14, width - 186, 14, fill="#43dfc0", width=3)
        self.create_text(width - 181, 14, text="roll", anchor="w", fill="#dce8f7",
                         font=("Segoe UI", 8))
        self.create_line(width - 132, 14, width - 113, 14, fill="#ffad66", width=3)
        self.create_text(width - 108, 14, text="pitch", anchor="w", fill="#dce8f7",
                         font=("Segoe UI", 8))


class AccelerationGraph(tk.Canvas):
    """Live foot-frame accelerometer in g, including gravity."""

    def __init__(self, parent, height=178):
        super().__init__(parent, height=height, bg="#101b2d", highlightthickness=0)
        self.samples = deque()
        self.window_seconds = 30
        self.bind("<Configure>", lambda _event: self.redraw())
        self.bind("<MouseWheel>", self._change_window)

    def add_sample(self, when, ax, ay, az):
        self.samples.append((when, ax, ay, az))
        while self.samples and self.samples[0][0] < when - 120:
            self.samples.popleft()
        self.redraw()

    def _change_window(self, event):
        self.window_seconds = max(10, min(120, self.window_seconds + (-10 if event.delta > 0 else 10)))
        self.redraw()

    def redraw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 120 or height < 90:
            return
        left, right, top, bottom = 42, width - 14, 30, height - 24
        now = time.monotonic()
        start = now - self.window_seconds
        visible = [s for s in self.samples if s[0] >= start]
        max_seen = max([abs(v) for s in visible for v in s[1:]] or [1.0])
        limit = min(2.0, max(1.0, math.ceil((max_seen + 0.1) * 4) / 4))
        self.create_text(12, 9, anchor="nw", text="RAW ACCELERATION  •  g",
                         fill="#dce8f7", font=("Segoe UI", 9, "bold"))
        self.create_text(width - 12, 9, anchor="ne", text=f"last {self.window_seconds}s • wheel to adjust",
                         fill="#8ea3bc", font=("Segoe UI", 8))
        for index in range(5):
            frac = index / 4
            y = top + frac * (bottom - top)
            value = limit - frac * 2 * limit
            self.create_line(left, y, right, y, fill="#26364b")
            self.create_text(left - 6, y, text=f"{value:+.1f}", anchor="e",
                             fill="#91a5bc", font=("Segoe UI", 8))
        for sec in range(0, self.window_seconds + 1, max(5, self.window_seconds // 6)):
            x = right - (sec / self.window_seconds) * (right - left)
            self.create_line(x, top, x, bottom, fill="#1c2a3d")
            self.create_text(x, bottom + 12, text=f"-{sec}s" if sec else "now",
                             fill="#91a5bc", font=("Segoe UI", 8))
        for axis, color in ((1, "#ff6f7d"), (2, "#53df9b"), (3, "#62aaff")):
            coords = []
            for sample in visible:
                x = right - ((now - sample[0]) / self.window_seconds) * (right - left)
                y = bottom - ((sample[axis] + limit) / (2 * limit)) * (bottom - top)
                coords.extend((x, y))
            if len(coords) >= 4:
                self.create_line(*coords, fill=color, width=2, smooth=True, splinesteps=8)
        for xpos, color, label in ((width - 200, "#ff6f7d", "X"),
                                   (width - 145, "#53df9b", "Y"),
                                   (width - 90, "#62aaff", "Z")):
            self.create_line(xpos, 14, xpos + 14, 14, fill=color, width=3)
            self.create_text(xpos + 19, 14, text=label, anchor="w", fill="#dce8f7",
                             font=("Segoe UI", 8))


class Dashboard:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Daruma Bot | Live Monitor")
        self.root.geometry("1480x1000")
        self.root.minsize(1180, 820)
        self.root.configure(bg="#0b111a")

        self.events: queue.Queue = queue.Queue()
        self.reader_thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.serial_handle = None
        self.log_handle = None
        self.log_writer = None
        self.connected = False
        self.manual_supported = False
        self.outgoing_commands: queue.Queue[str] = queue.Queue()
        self.manual_active = False
        self.manual_values = [0.0, 0.0]
        self.current_act = [0.0, 0.0]
        self.both_syncing = False

        self.port_var = tk.StringVar(value="COM3")
        self.status_var = tk.StringVar(value="Disconnected")
        self.link_var = tk.StringVar(value="Manual servo output is locked until you enable it.")
        self.manual_status_var = tk.StringVar(value="Connect and support the robot before enabling manual control.")
        self.both_angle_var = tk.StringVar(value="+0°")
        self.up_var = tk.StringVar(value="—")
        self.acc_var = tk.StringVar(value="Accelerometer (g): X —   Y —   Z —")
        self.roll_var = tk.StringVar(value="—")
        self.pitch_var = tk.StringVar(value="—")
        self.gyro_var = tk.StringVar(value="—")
        self.state_var = tk.StringVar(value="—")
        self.fails_var = tk.StringVar(value="—")
        self.timing_var = tk.StringVar(value="—")
        self.policy_var = tk.StringVar(value="—")
        self.raw_var = tk.StringVar(value="Waiting for telemetry…")
        self.lower_text = tk.StringVar(value="0.00 rad  |  0.0°  |  1500 µs")
        self.upper_text = tk.StringVar(value="0.00 rad  |  0.0°  |  1500 µs")
        self.graph_note = tk.StringVar(value="ACC includes gravity; near level, one axis should read about 1 g.")

        self._build_ui()
        self.root.after(100, self._drain_events)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    @staticmethod
    def _limit_manual(value: float) -> float:
        return max(-1.5708, min(1.5708, value))

    def toggle_manual(self):
        if self.manual_active:
            self._leave_manual(send_auto=True)
            return
        if not self.connected or self.serial_handle is None:
            self.manual_status_var.set("Connect to the ESP32 before enabling manual mode.")
            return
        if not self.manual_supported:
            self.manual_status_var.set("Manual firmware not detected. Upload the updated wifiduino32c3 firmware first.")
            return

        self.manual_active = True
        self.manual_values = [self._limit_manual(v) for v in self.current_act]
        self.lower_gauge.set_slider(self.manual_values[0])
        self.upper_gauge.set_slider(self.manual_values[1])
        self.lower_gauge.set_enabled(True)
        self.upper_gauge.set_enabled(True)
        self.both_syncing = True
        self.both_slider.configure(state=tk.NORMAL)
        self.both_slider.set((self.manual_values[0] + self.manual_values[1]) / 2)
        self.both_angle_var.set(f"{math.degrees(self.both_slider.get()):+.0f}°")
        self.both_syncing = False
        self.manual_button.configure(text="Return to AUTO")
        self.center_button.configure(state=tk.NORMAL)
        self.manual_status_var.set("MANUAL ACTIVE  •  each slider moves one joint")
        self.link_var.set("Manual servo control active. The firmware returns to AUTO/HOLD if updates stop.")
        self._queue_manual_command()
        self._manual_heartbeat()

    def _leave_manual(self, send_auto: bool):
        if send_auto:
            while True:
                try:
                    self.outgoing_commands.get_nowait()
                except queue.Empty:
                    break
            try:
                if self.serial_handle:
                    self.serial_handle.write(b"AUTO\n")
            except Exception:
                pass
        self.manual_active = False
        self.lower_gauge.set_enabled(False)
        self.upper_gauge.set_enabled(False)
        self.both_slider.configure(state=tk.DISABLED)
        self.manual_button.configure(text="Enable manual control")
        self.center_button.configure(state=tk.DISABLED)
        self.manual_status_var.set("Automatic policy/HOLD control selected.")
        self.link_var.set("Manual control is off; firmware has been asked to return to AUTO/HOLD.")

    def _manual_servo_changed(self, index: int, value: float):
        if not self.manual_active:
            return
        self.manual_values[index] = self._limit_manual(value)
        self._queue_manual_command()

    def _both_changed(self, value):
        if not self.manual_active or self.both_syncing:
            return
        target = self._limit_manual(float(value))
        self.manual_values = [target, target]
        self.both_angle_var.set(f"{math.degrees(target):+.0f}°")
        self.lower_gauge.set_slider(target)
        self.upper_gauge.set_slider(target)
        self._queue_manual_command()

    def center_manual(self):
        if not self.manual_active:
            return
        self.manual_values = [0.0, 0.0]
        self.lower_gauge.set_slider(0.0)
        self.upper_gauge.set_slider(0.0)
        self.both_syncing = True
        self.both_slider.set(0.0)
        self.both_angle_var.set("+0°")
        self.both_syncing = False
        self._queue_manual_command()

    def _queue_manual_command(self):
        if self.manual_active:
            lo, hi = self.manual_values
            self.outgoing_commands.put(f"M,{lo:.3f},{hi:.3f}\n")

    def _manual_heartbeat(self):
        if self.manual_active:
            self._queue_manual_command()
            self.root.after(300, self._manual_heartbeat)

    def _build_ui(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#0b111a")
        style.configure("Card.TFrame", background="#151f2e")
        style.configure("TLabel", background="#0b111a", foreground="#c7d3e2",
                         font=("Segoe UI", 10))
        style.configure("Card.TLabel", background="#151f2e", foreground="#d7e1ef",
                         font=("Segoe UI", 10))
        style.configure("Title.TLabel", background="#0b111a", foreground="#53dfc2",
                         font=("Segoe UI", 22, "bold"))
        style.configure("Big.TLabel", background="#151f2e", foreground="#f0f5fb",
                         font=("Segoe UI", 15, "bold"))
        style.configure("State.TLabel", background="#151f2e", foreground="#53dfc2",
                         font=("Segoe UI", 16, "bold"))
        style.configure("Muted.Card.TLabel", background="#151f2e", foreground="#91a5bc",
                         font=("Segoe UI", 9))
        style.configure("ServoValue.TLabel", background="#151f2e", foreground="#53dfc2",
                         font=("Segoe UI", 25, "bold"))
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=7,
                         background="#26364b", foreground="#e5eef8", bordercolor="#3a526d")
        style.map("TButton", background=[("active", "#354b65"), ("pressed", "#1b293b")])
        style.configure("TEntry", fieldbackground="#0f1825", foreground="#e5eef8",
                         insertcolor="#e5eef8", bordercolor="#3a526d")
        style.configure("TSeparator", background="#33445a")
        style.configure("Dark.TNotebook", background="#151f2e", borderwidth=0)
        style.configure("Dark.TNotebook.Tab", background="#202d40", foreground="#aebed1",
                         padding=(12, 6), font=("Segoe UI", 9, "bold"))
        style.map("Dark.TNotebook.Tab", background=[("selected", "#087f8c")],
                  foreground=[("selected", "#ffffff")])

        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 12))
        ttk.Label(header, text="Daruma Bot", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="LIVE ROBOT  /  ORIENTATION  /  JOINTS").pack(
            side="left", padx=(12, 0), pady=(8, 0)
        )

        connect = ttk.Frame(outer, style="Card.TFrame", padding=10)
        connect.pack(fill="x", pady=(0, 12))
        ttk.Label(connect, text="Serial port", style="Card.TLabel").pack(side="left")
        ttk.Entry(connect, textvariable=self.port_var, width=12).pack(side="left", padx=8)
        self.connect_button = ttk.Button(connect, text="Connect", command=self.connect)
        self.connect_button.pack(side="left")
        ttk.Label(connect, textvariable=self.status_var, style="Card.TLabel").pack(
            side="left", padx=12
        )
        self.log_button = ttk.Button(connect, text="Start CSV log", command=self.toggle_log)
        self.log_button.pack(side="right")
        ttk.Label(outer, textvariable=self.link_var).pack(fill="x", pady=(0, 10))

        row = ttk.Frame(outer)
        row.pack(fill="both", expand=True)

        left = ttk.Frame(row, style="Card.TFrame", padding=12)
        right = ttk.Frame(row, style="Card.TFrame", padding=12)
        row.grid_columnconfigure(0, weight=1)
        row.grid_columnconfigure(1, weight=1, minsize=760)
        row.grid_rowconfigure(0, weight=1)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        ttk.Label(left, text="DARUMA  •  LIVE 3D ORIENTATION", style="Big.TLabel").pack(anchor="w")
        visual_row = ttk.Frame(left, style="Card.TFrame")
        visual_row.pack(fill="both", expand=True, pady=(6, 10))
        self.twin = MeshTwin(visual_row, ASSET_DIR, height=300)
        self.twin.pack(side="left", fill="both", expand=True, padx=(0, 8))
        orient_panel = ttk.Frame(visual_row, style="Card.TFrame", width=220)
        orient_panel.pack(side="right", fill="y")
        orient_panel.pack_propagate(False)
        self.orient3d = Orientation3D(orient_panel, height=300)
        self.orient3d.pack(fill="both", expand=True)
        ttk.Label(left, text="SENSOR HISTORY", style="Card.TLabel",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        graph_tabs = ttk.Notebook(left, style="Dark.TNotebook", height=190)
        graph_tabs.pack(fill="x", pady=(0, 8))
        orientation_tab = ttk.Frame(graph_tabs, style="Card.TFrame")
        accel_tab = ttk.Frame(graph_tabs, style="Card.TFrame")
        graph_tabs.add(orientation_tab, text="Tilt: roll / pitch")
        graph_tabs.add(accel_tab, text="Accelerometer: X / Y / Z")
        self.graph = OrientationGraph(orientation_tab, height=178)
        self.graph.pack(fill="both", expand=True)
        self.accel_graph = AccelerationGraph(accel_tab, height=178)
        self.accel_graph.pack(fill="both", expand=True)
        ttk.Label(left, textvariable=self.up_var, style="Card.TLabel").pack(anchor="w", pady=1)
        ttk.Label(left, textvariable=self.acc_var, style="Card.TLabel").pack(anchor="w", pady=1)
        ttk.Label(left, textvariable=self.roll_var, style="Card.TLabel").pack(anchor="w", pady=1)
        ttk.Label(left, textvariable=self.pitch_var, style="Card.TLabel").pack(anchor="w", pady=1)
        ttk.Label(left, textvariable=self.gyro_var, style="Card.TLabel").pack(anchor="w", pady=1)
        ttk.Label(left, textvariable=self.graph_note, style="Card.TLabel",
                  font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 0))

        ttk.Label(right, text="Controller", style="Big.TLabel").pack(anchor="w")
        ttk.Label(right, textvariable=self.state_var, style="State.TLabel").pack(
            anchor="w", pady=(8, 14)
        )
        ttk.Label(right, text="SERVO COMMANDS", style="Card.TLabel",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(right, text="Manual mode spans −90° to +90°. Calibrate endpoints with linkage clear.",
                  style="Muted.Card.TLabel").pack(anchor="w", pady=(2, 6))
        manual_bar = ttk.Frame(right, style="Card.TFrame")
        manual_bar.pack(fill="x", pady=(0, 3))
        self.manual_button = ttk.Button(manual_bar, text="Enable manual control",
                                        command=self.toggle_manual, state=tk.DISABLED)
        self.manual_button.pack(side="left")
        self.center_button = ttk.Button(manual_bar, text="Center both",
                                        command=self.center_manual, state=tk.DISABLED)
        self.center_button.pack(side="left", padx=(8, 0))
        ttk.Label(right, textvariable=self.manual_status_var,
                  style="Muted.Card.TLabel").pack(anchor="w", pady=(0, 5))
        servo_cards = ttk.Frame(right, style="Card.TFrame")
        servo_cards.pack(fill="x", pady=(0, 8))
        servo_cards.grid_columnconfigure(0, weight=1, uniform="servo")
        servo_cards.grid_columnconfigure(1, weight=1, uniform="servo")
        self.lower_gauge = ServoControl(servo_cards, "LOWER SERVO", 4, "#35dfbd",
                                        ASSET_DIR / "servo1.stl",
                                        lambda value: self._manual_servo_changed(0, value))
        self.lower_gauge.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.upper_gauge = ServoControl(servo_cards, "UPPER SERVO", 3, "#ffad66",
                                        ASSET_DIR / "servo2.stl",
                                        lambda value: self._manual_servo_changed(1, value))
        self.upper_gauge.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        both_header = ttk.Frame(right, style="Card.TFrame")
        both_header.pack(fill="x")
        ttk.Label(both_header, text="BOTH SERVOS TOGETHER  •  same target",
                  style="Card.TLabel", font=("Segoe UI", 9, "bold")).pack(side="left")
        ttk.Label(both_header, textvariable=self.both_angle_var,
                  style="ServoValue.TLabel", font=("Segoe UI", 12, "bold")).pack(side="right")
        self.both_slider = tk.Scale(right, from_=-1.57, to=1.57, resolution=0.02,
                                    orient=tk.HORIZONTAL, showvalue=False, length=330,
                                    command=self._both_changed, bg="#151f2e", fg="#d7e1ef",
                                    troughcolor="#39495e", activebackground="#bb83ff",
                                    highlightthickness=0, bd=0, state=tk.DISABLED)
        self.both_slider.pack(anchor="w", fill="x", pady=(0, 6))
        ttk.Separator(right).pack(fill="x", pady=8)
        ttk.Label(right, text="Diagnostics", style="Card.TLabel",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(right, textvariable=self.policy_var, style="Card.TLabel").pack(anchor="w", pady=3)
        ttk.Label(right, textvariable=self.timing_var, style="Card.TLabel").pack(anchor="w", pady=3)
        ttk.Label(right, textvariable=self.fails_var, style="Card.TLabel").pack(anchor="w", pady=3)

        raw_frame = ttk.Frame(outer, style="Card.TFrame", padding=10)
        raw_frame.pack(fill="x", pady=(12, 0))
        ttk.Label(raw_frame, text="Latest serial line", style="Card.TLabel",
                  font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Label(raw_frame, textvariable=self.raw_var, style="Card.TLabel",
                  wraplength=980, justify="left").pack(fill="x", anchor="w", pady=(4, 0))

        self.twin.set_pose(0.0, 0.0, 1.0, 0.0, 0.0)
        self.orient3d.set_up(0.0, 0.0, 1.0)

    def connect(self):
        if self.reader_thread and self.reader_thread.is_alive():
            self.disconnect()
            return
        port = self.port_var.get().strip()
        if not port:
            messagebox.showerror("Port required", "Enter the ESP32 serial port, for example COM3.")
            return
        self.stop_event.clear()
        self.connected = False
        self.manual_supported = False
        self.manual_button.configure(state=tk.DISABLED)
        self.status_var.set(f"Connecting to {port}…")
        self.connect_button.configure(text="Disconnect")
        self.reader_thread = threading.Thread(target=self._serial_reader, args=(port,), daemon=True)
        self.reader_thread.start()

    def disconnect(self):
        if self.manual_active:
            self._leave_manual(send_auto=True)
        self.stop_event.set()
        try:
            if self.serial_handle:
                self.serial_handle.close()
        except Exception:
            pass
        self.serial_handle = None
        self.connected = False
        self.manual_supported = False
        self.manual_button.configure(state=tk.DISABLED)
        self.status_var.set("Disconnected")
        self.connect_button.configure(text="Connect")

    def _serial_reader(self, port: str):
        try:
            with serial.Serial(port, BAUD_RATE, timeout=0.05) as ser:
                self.serial_handle = ser
                try:
                    ser.dtr = False
                    ser.rts = False
                except Exception:
                    pass
                self.events.put(("status", f"Connected: {port} at {BAUD_RATE} baud"))
                ser.write(b"HELLO\n")
                while not self.stop_event.is_set():
                    command = None
                    while True:
                        try:
                            command = self.outgoing_commands.get_nowait()
                        except queue.Empty:
                            break
                    if command:
                        ser.write(command.encode("ascii", errors="ignore"))
                    data = ser.readline()
                    if not data:
                        continue
                    line = data.decode("utf-8", errors="replace").strip()
                    if line:
                        self.events.put(("line", line, parse_telemetry(line)))
        except Exception as exc:
            self.events.put(("error", f"{type(exc).__name__}: {exc}"))
        finally:
            self.serial_handle = None
            self.events.put(("disconnected", None))

    def _drain_events(self):
        try:
            while True:
                item = self.events.get_nowait()
                kind = item[0]
                if kind == "status":
                    self.status_var.set(item[1])
                    self.connected = True
                    self.manual_status_var.set("Connected; checking for manual-control firmware…")
                elif kind == "error":
                    self.status_var.set("Connection error")
                    self.connected = False
                    self.manual_supported = False
                    if self.manual_active:
                        self._leave_manual(send_auto=False)
                    self.manual_button.configure(state=tk.DISABLED)
                    self.link_var.set(item[1] + " — close Arduino/PlatformIO Serial Monitor if it is using the port.")
                    self.connect_button.configure(text="Connect")
                elif kind == "disconnected":
                    self.connected = False
                    self.manual_supported = False
                    if self.manual_active:
                        self._leave_manual(send_auto=False)
                    self.manual_button.configure(state=tk.DISABLED)
                    if self.stop_event.is_set():
                        self.status_var.set("Disconnected")
                        self.connect_button.configure(text="Connect")
                elif kind == "line":
                    if item[1] == "DARUMA_MANUAL_V2":
                        self.manual_supported = True
                        self.manual_button.configure(state=tk.NORMAL)
                        self.manual_status_var.set("Manual firmware ready. Support the robot before enabling.")
                    elif item[1] == "DARUMA_MANUAL_V2 DRY_RUN":
                        self.manual_supported = False
                        self.manual_button.configure(state=tk.DISABLED)
                        self.manual_status_var.set("Firmware is DRY_RUN; it cannot move the servos.")
                    self._show_line(item[1], item[2])
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)

    def _show_line(self, line: str, d: dict | None):
        self.raw_var.set(line)
        if d is None:
            return
        now = datetime.now().isoformat(timespec="milliseconds")
        upx, upy, upz = d["up_x"], d["up_y"], d["up_z"]
        roll = math.degrees(math.atan2(upy, upz))
        pitch = math.degrees(math.atan2(-upx, math.sqrt(upy * upy + upz * upz)))
        self.up_var.set(f"Up vector:  X {upx:+.2f}   Y {upy:+.2f}   Z {upz:+.2f}")
        self.acc_var.set(
            f"Accelerometer (g):  X {d['acc_x']:+.2f}   Y {d['acc_y']:+.2f}   Z {d['acc_z']:+.2f}"
        )
        self.roll_var.set(f"Tilt estimate around X: {roll:+.1f}°")
        self.pitch_var.set(f"Tilt estimate around Y: {pitch:+.1f}°")
        self.gyro_var.set(
            f"Gyro (rad/s):  X {d['gyro_x']:+.2f}   Y {d['gyro_y']:+.2f}   Z {d['gyro_z']:+.2f}"
        )
        self.twin.set_pose(upx, upy, upz, d["act_lower"], d["act_upper"])
        self.orient3d.set_up(upx, upy, upz)
        self.graph.add_sample(time.monotonic(), roll, pitch)
        self.accel_graph.add_sample(time.monotonic(), d["acc_x"], d["acc_y"], d["acc_z"])

        self.state_var.set(d["state"])
        if self.manual_active:
            if d["state"] == "MANUAL":
                self.manual_status_var.set("MANUAL confirmed by ESP32. Move one or both target sliders.")
            else:
                self.manual_status_var.set("Waiting for MANUAL state from firmware; keep the robot supported.")
        state_colors = {"HOLD": "#43df9b", "RIGHTING": "#ffad66",
                        "STRAIGHTEN": "#62aaff", "MANUAL": "#bb83ff"}
        self.state_var_label_color(state_colors.get(d["state"], "#075a9c"))

        self.current_act = [d["act_lower"], d["act_upper"]]
        manual_pulse_map = d["state"] == "MANUAL"
        self.lower_gauge.set_value(d["act_lower"], d["pol_lower"],
                                   manual=manual_pulse_map,
                                   update_slider=not self.manual_active)
        self.upper_gauge.set_value(d["act_upper"], d["pol_upper"],
                                   manual=manual_pulse_map,
                                   update_slider=not self.manual_active)
        lower_deg = math.degrees(d["act_lower"])
        upper_deg = math.degrees(d["act_upper"])
        self.lower_text.set(
            f"{d['act_lower']:+.2f} rad  |  {lower_deg:+.1f}°  |  {pulse_us(d['act_lower'], manual_pulse_map):.0f} µs"
        )
        self.upper_text.set(
            f"{d['act_upper']:+.2f} rad  |  {upper_deg:+.1f}°  |  {pulse_us(d['act_upper'], manual_pulse_map):.0f} µs"
        )
        self.policy_var.set(
            f"Policy suggestions (not necessarily applied): lower {d['pol_lower']:+.2f} rad, "
            f"upper {d['pol_upper']:+.2f} rad"
        )
        self.timing_var.set(
            f"Compute time: policy {d['policy_us']} µs | IMU read {d['imu_us']} µs"
        )
        self.fails_var.set(f"IMU read failures: {d['fails']}")
        self.fails_label_color(d["fails"] > 0)

        if self.log_writer:
            row = [now] + [d[key] for key in (
                "up_x", "up_y", "up_z", "acc_x", "acc_y", "acc_z",
                "gyro_x", "gyro_y", "gyro_z",
                "act_lower", "act_upper", "pol_lower", "pol_upper", "state",
                "bias_x", "bias_y", "bias_z", "policy_us", "imu_us", "fails",
            )]
            self.log_writer.writerow(row)
            self.log_handle.flush()

    def state_var_label_color(self, color: str):
        # The state label is the only ttk label using State.TLabel.
        for child in self.root.winfo_children():
            self._set_state_label_color_recursive(child, color)

    def _set_state_label_color_recursive(self, widget, color: str):
        if isinstance(widget, ttk.Label) and str(widget.cget("textvariable")) == str(self.state_var):
            widget.configure(foreground=color)
        for child in widget.winfo_children():
            self._set_state_label_color_recursive(child, color)

    def fails_label_color(self, bad: bool):
        color = "#b42318" if bad else "#26734d"
        for child in self.root.winfo_children():
            self._set_fails_label_recursive(child, color)

    def _set_fails_label_recursive(self, widget, color: str):
        if isinstance(widget, ttk.Label) and str(widget.cget("textvariable")) == str(self.fails_var):
            widget.configure(foreground=color)
        for child in widget.winfo_children():
            self._set_fails_label_recursive(child, color)

    def toggle_log(self):
        if self.log_writer:
            try:
                self.log_handle.close()
            except Exception:
                pass
            self.log_handle = self.log_writer = None
            self.log_button.configure(text="Start CSV log")
            self.link_var.set("CSV log closed.")
            return
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            path = LOG_DIR / f"daruma_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            self.log_handle = path.open("w", newline="", encoding="utf-8")
            self.log_writer = csv.writer(self.log_handle)
            self.log_writer.writerow([
                "timestamp", "up_x", "up_y", "up_z", "acc_x_g", "acc_y_g", "acc_z_g",
                "gyro_x", "gyro_y", "gyro_z",
                "act_lower_rad", "act_upper_rad", "pol_lower_rad", "pol_upper_rad",
                "state", "bias_x", "bias_y", "bias_z", "policy_us", "imu_us", "fails",
            ])
            self.log_button.configure(text="Stop CSV log")
            self.link_var.set(f"Logging telemetry to {path}")
        except Exception as exc:
            messagebox.showerror("Could not start log", str(exc))

    def _close(self):
        self.disconnect()
        if self.log_handle:
            try:
                self.log_handle.close()
            except Exception:
                pass
        self.root.destroy()


def main():
    root = tk.Tk()
    Dashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()


