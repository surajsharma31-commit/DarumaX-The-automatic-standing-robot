# Setup and commands

## Python environment

On Windows, open Anaconda Prompt and activate the project environment if it already exists.

```bat
conda activate standup
cd /d C:\Users\omen\standup
python -m pip install -r RL/requirements.txt
python -m pip install -r daruma_dashboard/requirements.txt
```

On another computer, use the path where you extracted or cloned this repository. The [original reference](../PROJECT_REFERENCE.md) describes the upstream Python and Linux setup.

## Evaluate and watch

From the repository root, run the released policy.

```bat
python RL/eval.py RL/pretrained --seed 0 --episodes 25
python RL/watch.py RL/pretrained/ppo_mujoco_env.zip
```

To use the included development run, substitute its folder.

```bat
python RL/eval.py RL/runs/2026-12-11_13-23-42_576019 --seed 0 --episodes 100
python RL/watch.py RL/runs/2026-12-11_13-23-42_576019/ppo_mujoco_env.zip
```

The viewer needs a desktop display with OpenGL support. Close the viewer to stop it.

## Train

The training entry point creates a new run under `RL/runs/`.

```bat
python RL/simulation.py 3000000 --seed 0 --no-video
```

Training can take a long time. See `python RL/continue_train.py --help` for resuming a saved run.

## Firmware and dashboard

Install PlatformIO in the active environment and build the dry run first.

```bat
python -m pip install platformio==6.1.19
python -m platformio run -d SelfRisingRobot -e dry_run
```

For the dashboard's matching firmware, build from its own folder. Replace COM3 with the port shown on your computer.

```bat
python -m platformio run -d daruma_dashboard/SelfRisingRobot -e wifiduino32c3 --target upload --upload-port COM3
python daruma_dashboard/daruma_dashboard.py
```

Close any serial monitor using the port before connecting the dashboard. Follow the [deployment guide](../SelfRisingRobot/DEPLOY.md) for calibration and power wiring.

## Common errors

| Message | Check |
| --- | --- |
| No module named serial | Activate the intended environment and install `daruma_dashboard/requirements.txt` |
| No module named platformio | Install PlatformIO in the active environment |
| Access is denied on COM3 | Close other serial monitors and confirm the port |
| Missing normalization statistics | Keep the policy ZIP and matching `vec_normalize.pkl` together |

