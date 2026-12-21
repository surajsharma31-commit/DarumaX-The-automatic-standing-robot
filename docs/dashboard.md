# Dashboard guide

Start the dashboard from the repository root.

```bat
python -m pip install -r daruma_dashboard/requirements.txt
python daruma_dashboard/daruma_dashboard.py
```

The dashboard displays live orientation, sensor history, servo targets, and a 3D mesh twin. Drag the twin to orbit it and use the mouse wheel to zoom. The orientation view uses red for X, green for Y, and blue for Z. The robot base and box are black, with red lower and green upper links.

## Connect

1. Upload the matching firmware under `daruma_dashboard/SelfRisingRobot`.
2. Close other serial monitors using the same COM port.
3. Select the port and click **Connect**.
4. Wait for the firmware check and observe the sensor readings.

## Manual controls

Support the robot and keep its links clear of obstructions. Enable manual control, then adjust the lower, upper, or both servo sliders. **Center both** requests zero targets. **Return to AUTO** returns control to the firmware.

The displayed pulse width is estimated from the command. It is not a measurement of the servo shaft. The mesh twin shows commanded joint positions and estimated orientation, so real backlash and contact forces can differ.

See the [dashboard README](../daruma_dashboard/README.md) for the full control and keepalive behavior.

