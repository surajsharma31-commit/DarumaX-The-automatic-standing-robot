# DarumaX — The Automatic Standing Robot

DarumaX explores how a two-servo robot can recover from a tilted position. The project combines MuJoCo physics, a PPO reinforcement learning policy, ESP32-C3 firmware, and a desktop dashboard for observing and testing the physical prototype.

## Project at a glance

| Component | Purpose |
| --- | --- |
| [MuJoCo and RL](RL/) | Train, evaluate, and watch the simulated robot |
| [ESP32 firmware](SelfRisingRobot/) | Read the IMU and command the servos |
| [Live dashboard](daruma_dashboard/) | View orientation, inspect the 3D twin, and test servo targets |
| [Architecture](docs/architecture.md) | Follow the sensor, policy, and actuator data flow |
| [Experiment guide](docs/experiments.md) | Interpret evaluation metrics and reproduce results |

## Quick start

Run these commands from the repository root in your Python environment.

```bat
python -m pip install -r daruma_dashboard/requirements.txt
python daruma_dashboard/daruma_dashboard.py
```

For simulation, install the dependencies and use the released policy.

```bat
python -m pip install -r RL/requirements.txt
python RL/eval.py RL/pretrained --seed 0
python RL/watch.py RL/pretrained/ppo_mujoco_env.zip
```

See the [Windows setup guide](docs/setup.md) for Conda, firmware upload, serial ports, and a trained run. The dashboard's manual controls require matching firmware.

## Project gallery

### Robot concept

![Daruma Bot concept sketch showing the base, links, joints, and recovery idea](docs/images/concept-sketch.png)

The sketch illustrates the proposed recovery motion. Evaluate actual behavior using the simulation and hardware trials described in the experiment guide.

### Two-link model and parameters

![Annotated DarumaX prototype showing link lengths, centers of mass, joint angles and gravity](docs/images/two-link-parameters.jpg)

The annotation illustrates link lengths, masses, centers of mass, joint angles, and gravity. Its joint-axis labels follow the figure's convention. For the firmware's foot coordinate frame, the lower hinge is X and the upper hinge is Y, as described in the [deployment guide](SelfRisingRobot/DEPLOY.md).
### Live dashboard

![Daruma Bot live dashboard with orientation, servo controls, and sensor history](docs/images/dashboard.png)

This earlier dashboard view shows the live 3D twin, orientation vector, manual servo controls, and sensor history. The current twin also includes the updated part colors.

### Circuit simulation view

![Circuit simulation workspace with ESP32-C3, IMU, and two servos](docs/images/circuit-simulation.png)

This BenchTwin workspace illustrates the components and simulated signals. Use the [deployment guide](SelfRisingRobot/DEPLOY.md) and the actual component ratings for physical wiring.
## System overview

```mermaid
flowchart LR
    IMU["MPU6050"] --> MCU["ESP32-C3"]
    MCU --> Policy["Recovery controller"]
    Policy --> Servos["Two servos"]
    Servos --> Robot["Robot posture"]
    Robot --> IMU
    MCU --> Dashboard["Desktop dashboard"]
    Sim["MuJoCo environment"] --> PPO["PPO training"]
    PPO --> Export["Policy export"]
    Export --> Policy
```

## Results and limitations

The [experiment guide](docs/experiments.md) explains the recorded simulation results and their evaluation conditions. Hardware performance depends on calibration, power, friction, and actuator limits. The dashboard's mesh twin visualizes telemetry and commands; it does not solve the robot's contact physics.

## Guides

- [Setup and commands](docs/setup.md)
- [Architecture and physics](docs/architecture.md)
- [Dashboard controls](docs/dashboard.md)
- [Hardware deployment](SelfRisingRobot/DEPLOY.md)
- [Original project reference](PROJECT_REFERENCE.md)
- [Historical training notes](RL/experiments.md)

## Project origin

This project builds on [pathofseb/standup](https://github.com/pathofseb/standup). The original project reference and its recorded experiments are retained alongside the DarumaX dashboard and project files.



