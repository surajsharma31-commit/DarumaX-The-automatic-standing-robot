# Daruma Bot Dashboard and Manual Servo Test

This package contains the Windows dashboard, matching ESP32-C3 firmware, and the robot's STL assets. The dashboard displays the live robot twin, a separate 3D XYZ orientation view, both tilt and raw accelerometer graphs, and 3D servo previews beside the manual controls. It can also log telemetry to CSV.

The robot view eases between sensor packets. Drag the robot view to orbit its camera, use its mouse wheel to zoom, drag the 3D orientation plot to orbit its axes, and use the graph wheel to choose a 10–120 second history window.

## 1. Upload the matching firmware

The manual sliders require the firmware included in `SelfRisingRobot`. From Anaconda Prompt, in the extracted package folder, run:

```bat
conda activate standup
python -m platformio run -d SelfRisingRobot -e wifiduino32c3 --target upload --upload-port COM3
```

If PlatformIO is missing from this Conda environment, install it with `python -m pip install platformio==6.1.19`. The `wifiduino32c3` environment drives the servos; the `dry_run` environment does not. The dashboard checks for the matching firmware before enabling manual controls.

## 2. Start the dashboard

Close Arduino IDE Serial Monitor or PlatformIO monitor so the dashboard can use COM3. Then run:

```bat
python -m pip install -r requirements.txt
python daruma_dashboard.py
```

Click **Connect** and wait for the firmware check to complete. The six STL files are already in `assets`. In **Sensor History**, choose **Tilt: roll / pitch** or **Accelerometer: X / Y / Z**. The accelerometer values are in g and include gravity, so one axis should be near 1 g when the robot is level.

## 3. Manually move the servos

Support or lift the robot so it cannot fall while testing. Click **Enable manual control**. The lower vertical slider moves the lower servo on GPIO 4; the upper slider moves the upper servo on GPIO 3. The **Both servos together** slider sends the same target angle to both joints. **Center both** requests zero angle, and **Return to AUTO** hands control back to the automatic policy/HOLD logic.

Manual mode spans ±1.57 rad (±90°) and maps those endpoints to the configured 500–2500 µs pulse limits. It keeps the existing slew limit. The learned automatic policy retains its original 750 µs/rad mapping. Before trying the ends of the manual range, remove the servo horn or disconnect the linkage and move one servo at a time; the robot's linkage may hit its own stops before the servo does. The dashboard sends a keepalive; if updates stop for about 1.2 seconds, firmware leaves manual mode, ramps toward center, and returns to HOLD/AUTO. The screen shows applied angle, manual target, and policy suggestion separately. Pulse width is estimated from the command, not measured at the servo shaft.

This 3D display is a kinematic visualization, not a physics simulation. Roll and pitch are estimated from gravity, and the MPU6050 does not provide absolute yaw. Manual sliders send actuator commands. Keep the robot supported and clear of obstructions during testing.
