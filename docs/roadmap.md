# Project roadmap

These are proposed milestones for the next development cycle.

## 1. Measure the physical prototype

Record repeatable trials from several fallen poses using the [validation guide](validation.md). Report recovery and final standing separately.

## 2. Improve the simulation match

Compare measured servo travel and speed, link mass, contact behavior, and IMU mounting with the MuJoCo model. Update the model when measurements support a change.

## 3. Compare policies

Evaluate saved policies with matching normalization files, seeds, and episode counts. Compare easy and hard starts using the [experiment guide](experiments.md).

## 4. Improve the dashboard

Use recorded telemetry to make it easier to identify recovery attempts and compare commanded angles with sensor motion. The present mesh twin displays estimated orientation and commanded positions.

## Longer-term applications

Recovery control may be useful in field, inspection, exploration, and rescue robots. Each application would require a mechanism and validation process suited to its operating environment.

