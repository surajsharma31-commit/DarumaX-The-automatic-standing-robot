# Physical validation guide

Use this guide to measure how reliably the assembled robot recovers. Keep simulation and physical measurements separate.

## Before a trial

1. Confirm the IMU frame and servo centers using the [deployment guide](../SelfRisingRobot/DEPLOY.md).
2. Verify the servo supply and common ground. Check that the links can move without hitting mechanical stops.
3. Confirm the intended firmware and policy are loaded. Record the firmware version and policy run.
4. Use a clear, stable surface with room for the robot to move. Keep a way to cut servo power within reach.

## Trial procedure

1. Choose a starting orientation and record the surface and power source.
2. Place the robot in the starting pose and release it without adding a push.
3. Record whether it reached the defined upright pose, whether it remained upright for the chosen observation period, and the time to recover.
4. Repeat the same start several times, then repeat for other orientations.
5. Record failures, including slips, stalls, sensor read errors, and power resets.

Define the upright tolerance and observation period before collecting results. Use the same definitions across runs.

## Record template

| Trial | Start pose | Surface | Reached upright | Stayed upright | Recovery time | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

Report the number of successful trials and the total for each starting pose. Include the controller version, power setup, and any changes made during testing.

## Compare with MuJoCo

Use the [experiment guide](experiments.md) to interpret `got_up` and `stayed`. Match the initial poses and standing criteria as closely as possible. Record differences in friction, servo travel, timing, and mass distribution that could explain a gap.

