# Architecture and physics

## Components

| Component | Role |
| --- | --- |
| MPU6050 | Measures acceleration and angular velocity |
| ESP32-C3 | Reads the IMU and sends servo commands |
| Lower and upper servos | Rotate the two links |
| MuJoCo | Calculates simulated motion, joint forces, and contact |
| PPO | Learns a policy from observations, actions, and rewards |
| Dashboard | Displays telemetry, visualizes the mesh twin, and sends manual targets |

## Feedback loop

```mermaid
flowchart TD
    A["Read IMU"] --> B["Estimate orientation and angular rate"]
    B --> C["Choose servo targets"]
    C --> D["Move links"]
    D --> E["Ground contact changes posture"]
    E --> A
```

Gravity acts on the robot's center of mass. The servo joints apply torque to the links. When a link presses against the floor, the ground reaction force can rotate the body. Friction, link geometry, inertia, and servo limits affect the recovery.

## Simulation and deployment

```mermaid
flowchart LR
    A["Robot XML and STL meshes"] --> B["MuJoCo environment"]
    B --> C["PPO training"]
    C --> D["Saved policy and normalization"]
    D --> E["Policy export"]
    E --> F["Embedded controller"]
```

The policy receives eight values in the simulation environment. They describe the up direction, angular velocity, and previous two servo commands. It outputs two joint targets. The reward favors standing and holding an upright posture.

The physical controller must match the observation frame, normalization, command scaling, and timing used in training. The IMU cannot measure absolute yaw from gravity alone.

## Key files

| File | Responsibility |
| --- | --- |
| `RL/robo1.xml` | Robot geometry, joints, actuators, and physics settings |
| `RL/simulation.py` | Environment, observations, actions, rewards, and training |
| `RL/eval.py` | Seeded evaluation of saved policies |
| `RL/export_policy.py` | Export a trained actor for firmware |
| `SelfRisingRobot/src/main.cpp` | Embedded controller and servo interface |
| `daruma_dashboard/mesh_twin.py` | Render the robot mesh and axis guide |
| `daruma_dashboard/daruma_dashboard.py` | Dashboard interface and serial communication |

