# Motor Mathematical Model

> **Model Scope Limitation:** This digital twin implements a **simplified steady-state / quasi-dynamic** 3-phase induction motor model. It is **not** a full electromagnetic ($dq$-axis) transient model and does not capture sub-cycle stator flux dynamics, magnetic saturation curves, or PWM inverter harmonics.

## Illustrative Default Configuration (`backend/app/config.py`)

All values below are **illustrative defaults for simulation only**, not a real motor nameplate or hardware calibration sheet:

| Parameter | Illustrative Value | Unit | Notes |
|---|---:|---|---|
| Rated mechanical output power | `4000.0` | W (4.0 kW) | Illustrative nameplate rating |
| Rated line-to-line voltage ($V_L$) | `400.0` | V (RMS) | Illustrative 3-phase supply |
| Supply frequency ($f$) | `50.0` | Hz | Illustrative grid frequency |
| Magnetic poles ($P$) | `4` | — | Even integer $\ge 2$ |
| Rated rotor speed ($N_r$) | `1440.0` | rpm | Rated slip $= 0.04$ |
| Rated line current ($I_L$) | `8.5` | A (RMS) | Illustrative full-load current |
| No-load magnetizing current ($I_0$) | `3.1` | A (RMS) | Illustrative quadrature excitation |
| Rated power factor ($\text{PF}$) | `0.82` | — | Bounded in $[0, 1]$ |
| Rated efficiency ($\eta$) | `0.83` | — | Bounded in $[0, 1]$ |
| Ambient temperature ($T_{\text{amb}}$) | `30.0` | °C | Illustrative room baseline |
| Winding temperature alarm | `120.0` | °C | Illustrative Class B/F limit |
| Bearing temperature alarm | `90.0` | °C | Illustrative bearing limit |
| Overload trip threshold | `1.25 × I_rated` (`10.625`) | A | Trips after $> 10.0$ s continuous |

## Implemented Pure Equations (`backend/app/domain/motor_model.py`)

1. **Synchronous Speed:**
   $$N_s = \frac{120 \cdot f}{P} \quad [\text{rpm}]$$
   Requires $f > 0$ and even integer $P \ge 2$.

2. **Per-Unit Slip:**
   $$\text{slip} = \frac{N_s - N_r}{N_s} \quad [\text{dimensionless}, \in [0, 1]]$$
   Requires $N_s > 0$ and $0 \le N_r \le N_s$.

3. **3-Phase Apparent, Active, and Reactive Power:**
   $$S = \sqrt{3} \cdot V_L \cdot I_L \quad [\text{VA}]$$
   $$P_{\text{in}} = \sqrt{3} \cdot V_L \cdot I_L \cdot \text{PF} \quad [\text{W}]$$
   $$Q = \sqrt{S^2 - P_{\text{in}}^2} \quad [\text{var}]$$
   Requires $V_L \ge 0$, $I_L \ge 0$, $\text{PF} \in [0, 1]$, and $P_{\text{in}} \le S$.

4. **Angular Velocity, Mechanical Power, and Shaft Torque:**
   $$\omega = \frac{2\pi \cdot N_r}{60} \quad [\text{rad/s}]$$
   $$P_{\text{mech}} = P_{\text{in}} \cdot \eta \quad [\text{W}]$$
   $$T = \frac{P_{\text{mech}}}{\omega} \quad [\text{N}\cdot\text{m}]$$
   Returns $T = 0.0\text{ N}\cdot\text{m}$ when $\omega = 0$ and $P_{\text{mech}} = 0$; rejects $\omega = 0$ with $P_{\text{mech}} > 0$.

5. **Phase Current Unbalance (NEMA/IEC Definition):**
   $$\text{Unbalance \%} = \frac{\max_i |I_i - I_{\text{avg}}|}{I_{\text{avg}}} \times 100 \quad [\%]$$

## First-Order Lumped Thermal Model (`backend/app/domain/thermal.py`)

Both stator winding and bearing temperatures follow the first-order ODE:

$$\frac{dT}{dt} = \frac{\text{heat\_in} - (T - T_{\text{amb}}) / R_{\text{th}}}{C_{\text{th}}}$$

- Winding `heat_in` combines stator copper loss $\left(\frac{I_a^2 + I_b^2 + I_c^2}{3}\right) R_{\text{eq}}$, core loss when energized, and fault heating.
- Bearing `heat_in` scales with normalized speed, load, and bearing-degradation friction heat.
- Note: Thermal capacitances ($C_{\text{th,w}} = 130\text{ J/}^\circ\text{C}$, $C_{\text{th,b}} = 80\text{ J/}^\circ\text{C}$) are illustrative and scaled so thermal rises are observable within seconds/minutes in the live digital twin.

## Vibration Model (`backend/app/domain/vibration.py`)

Simulated RMS vibration combines speed/load-dependent baseline vibration with fault-band contributions in quadrature:

$$v_{\text{RMS}} = \sqrt{v_{\text{base}}^2 + v_{1\times}^2 + v_{\text{HF,bearing}}^2 + v_{\text{torque\_ripple}}^2 + v_{\text{broadband}}^2} \quad [\text{mm/s}]$$

## Input Validation

All pure functions validate finiteness (`math.isfinite`) and physical bounds, raising `ValueError` for negative frequency, odd/non-positive poles, PF or efficiency outside $[0, 1]$, slip outside $[0, 1]$, negative voltage/current/speed, or $P_{\text{in}} > S$.
