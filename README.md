# DarumaX — The Automatic Standing Robot

**A two-servo self-righting robot, from MuJoCo training to ESP32-C3 control.**

<p align="center">
  <img src="docs/images/two-link-parameters.jpg" width="340" alt="Annotated DarumaX two-link prototype and physical parameters">
</p>

DarumaX explores how a robot can sense a fall, choose servo targets, and use ground contact to recover an upright posture. The repository brings together the physics model, PPO training workflow, embedded controller, and live desktop dashboard.

[Quick start](docs/setup.md) · [Architecture](docs/architecture.md) · [Dashboard](docs/dashboard.md) · [Experiments](docs/experiments.md) · [Hardware](SelfRisingRobot/DEPLOY.md)

## See the project

| Concept | Live dashboard |
| --- | --- |
| <img src="docs/images/concept-sketch.png" width="300" alt="Robot links and proposed recovery sequence"> | <img src="docs/images/dashboard.png" width="440" alt="Live orientation, servo controls and sensor history"> |
| The sketch illustrates the intended recovery motion. | The earlier dashboard view shows the mesh twin, orientation and controls. |

<details>
<summary>More visual context</summary>

### Two-link parameters

![Annotated physical prototype with joint and link parameters](docs/images/two-link-parameters.jpg)

The illustration uses its own joint-axis labels. In the firmware's foot frame, the lower hinge is X and the upper hinge is Y. See the [deployment guide](SelfRisingRobot/DEPLOY.md).

### Circuit simulation

![BenchTwin workspace showing simulated ESP32-C3, IMU and two servos](docs/images/circuit-simulation.png)

This workspace illustrates a simulated circuit. Use the [deployment guide](SelfRisingRobot/DEPLOY.md) and the component ratings for physical wiring.

</details>

## Run it

From the repository root in your Python environment, launch the dashboard.

```bat
python -m pip install -r daruma_dashboard/requirements.txt
python daruma_dashboard/daruma_dashboard.py
```

To evaluate and watch the released policy in MuJoCo, install the simulation dependencies and run

```bat
python -m pip install -r RL/requirements.txt
python RL/eval.py RL/pretrained --seed 0
python RL/watch.py RL/pretrained/ppo_mujoco_env.zip
```

The dashboard's manual controls need its matching firmware. The [setup guide](docs/setup.md) covers Windows, PlatformIO, and serial ports.

## How it works

```mermaid
flowchart LR
    IMU["MPU6050"] --> MCU["ESP32-C3"]
    MCU --> C["Recovery controller"]
    C --> S["Two servos"]
    S --> R["Robot posture"]
    R --> IMU
    MCU --> D["Live dashboard"]
    M["MuJoCo"] --> P["PPO training"]
    P --> E["Policy export"]
    E --> C
```

The IMU provides motion measurements. The controller selects two servo targets. Link contact with the floor can rotate the body toward upright. The [architecture guide](docs/architecture.md) explains the feedback loop and simulation workflow.

## Recorded simulation results

The development run `2026-12-11_13-23-42_576019` was evaluated with seed 0 over 100 episodes per start type.

| Metric | Easy | Hard |
| --- | ---: | ---: |
| Reached standing at least once | 100% | 99% |
| Standing at the end | 88% | 88% |
| Fraction of time standing | 87.5% | 83.2% |

These values describe the simulated run. Physical recovery needs its own repeated measurements. See the [experiment guide](docs/experiments.md) and [hardware validation guide](docs/validation.md).

## Explore the files

| Location | Contents |
| --- | --- |
| [RL/](RL/) | MuJoCo XML and meshes, training, evaluation, saved policies, and export tools |
| [SelfRisingRobot/](SelfRisingRobot/) | ESP32-C3 firmware, policy code, and deployment instructions |
| [daruma_dashboard/](daruma_dashboard/) | Desktop dashboard, mesh rendering, assets, and matching firmware |
| [docs/](docs/) | Setup, architecture, experiments, validation, and roadmap |

## Next milestones

- Measure repeatable recovery on the physical robot across several starting orientations.
- Refine the simulation using measured servo motion and contact behavior.
- Compare policies using the same seeds and evaluation conditions.

See the [project roadmap](docs/roadmap.md) for suggested milestones.

## Acknowledgements

DarumaX builds on [pathofseb/standup](https://github.com/pathofseb/standup). The [original project reference](PROJECT_REFERENCE.md) and [historical experiments](RL/experiments.md) retain the upstream documentation and results.

