# Fault Simulation Specification (`backend/app/domain/faults.py`)

All faults are simulated software modifiers parameterized by severity $s \in [0.0, 1.0]$.
Every fault can be activated via `POST /api/faults/activate`, cleared via `POST /api/faults/clear`, or cleared via `POST /api/motor/reset`.

## Summary of Fault Modes

| Fault Type | Severity Range | Physical Interpretation | Primary Telemetry Effects | Alarm / Trip Behavior | Recovery |
|---|---|---|---|---|---|
| `normal` | `0.0` | Nominal healthy operation | No modifiers; nominal baseline | None (unless setpoint/temp alarmed) | Default state |
| `overload` | `(0, 1]` | Excessive driven shaft load | Effective load forced up to `105 + 35·s` % (up to 140%); current $\uparrow$, slip $\uparrow$, speed $\downarrow$, winding heat $\uparrow$, efficiency $\downarrow$ | `OVERLOAD_CURRENT` warning when $I_L > 1.25 I_{\text{rated}}$; `OVERLOAD_TRIP` critical trip + coast-down stop if sustained $> 10\text{ s}$ | Clear fault (if not tripped) or `POST /api/motor/reset` after trip |
| `bearing_degradation` | `(0, 1]` | Rolling-element wear / dry lubrication | Extra bearing friction heat (`+145·s` W), high-frequency vibration boost (`+4.5·s` mm/s), slight efficiency loss | `BEARING_TEMP_HIGH` ($\ge 90^\circ\text{C}$), `VIBRATION_HIGH` ($\ge 4.5\text{ mm/s}$) | `POST /api/faults/clear` or `reset`; bearing cools via thermal time constant |
| `rotor_imbalance` | `(0, 1]` | Eccentric rotor mass distribution | Strong $1\times$ rotational vibration boost (`+4.2·s` mm/s), periodic speed ripple (`±4.0·s` rpm) | `VIBRATION_HIGH` at high severity | Immediate vibration drop on `clear` |
| `phase_imbalance` | `(0, 1]` | Asymmetric 3-phase supply / high-resistance contact | Phase multipliers `(1+0.20s, 1-0.05s, 1-0.15s)` up to ~20% unbalance; extra negative-sequence winding heat (`+160·s` W), torque ripple, torque-ripple vibration (`+2.4·s` mm/s) | `PHASE_UNBALANCE_HIGH` ($\ge 5\%$) | Immediate balance restoration on `clear` |
| `overheating` | `(0, 1]` | Blocked cooling fan / clogged fins | Winding thermal resistance multiplied by `1 + 2.2·s` (up to `3.2×`), driving winding temperature up past alarm even at normal load | `WINDING_TEMP_HIGH` ($\ge 120^\circ\text{C}$) | `clear` restores normal $R_{\text{th}}$ and cools back toward nominal steady state |
| `abnormal_vibration` | `(0, 1]` | Structural looseness / external excitation | Broadband vibration boost (`+4.8·s` mm/s) independent of shaft load | `VIBRATION_HIGH` ($\ge 4.5\text{ mm/s}$) | Immediate recovery on `clear` |

## Statistical Distinguishability

`backend/tests/test_faults.py` verifies with a 50-sample steady-state window per mode (`test_each_fault_statistically_distinguishable_from_normal`) that all 6 fault modes produce $> 5\sigma$ separation ($z > 5.0$) relative to healthy `normal` operation on their signature telemetry channels.
