# Simulation experiments

## Reading the metrics

| Metric | Meaning |
| --- | --- |
| `stand` | Fraction of episode steps satisfying the standing condition |
| `flat` | Fraction satisfying the flat-base condition |
| `got_up` | Fraction of episodes reaching standing at least once |
| `stayed` | Fraction standing on the final step |
| `final_up` | Mean final upright orientation score |

A high `got_up` and lower `stayed` mean some episodes reached standing and later left that condition.

## Reproduce the development evaluation

The recorded development run is `2026-12-11_13-23-42_576019`. The user-reported evaluation used seed 0 and 100 episodes per start type.

```bat
python RL/eval.py RL/runs/2026-12-11_13-23-42_576019 --seed 0 --episodes 100
```

| Metric | Easy | Hard |
| --- | ---: | ---: |
| Stand | 87.5% | 83.2% |
| Flat | 92.3% | 89.6% |
| Final up | +0.999 | +0.999 |
| Got up | 100% | 99% |
| Stayed | 88% | 88% |

These are simulation measurements from the reported run. Physical results require separate trials. Different seeds, checkpoints, and model changes can alter the results.

## Compare runs fairly

1. Record the policy path and its matching normalization file.
2. Use the same seed and episode count for each policy.
3. Compare easy and hard starts separately.
4. Record both recovery and final standing metrics.
5. Inspect a rollout with `RL/watch.py` to understand failures.

See [historical experiment notes](../RL/experiments.md) for earlier training changes and [the original reference](../PROJECT_REFERENCE.md) for released checkpoint results.

