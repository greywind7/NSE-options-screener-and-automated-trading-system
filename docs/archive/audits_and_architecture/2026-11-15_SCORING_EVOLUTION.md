# Scoring Evolution: From Static Thresholds to Quantitative Momentum 3.1

> **Document Type**: Quantitative Alpha & Signal Evolution Record  
> **Status**: Active Living History Document  
> **Current Active Spec**: [`SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_3_1.md)  
> **Superseded 3.0 Spec**: [`2026-11-26_SCORING_ENGINE_3_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-26_SCORING_ENGINE_3_0.md)  
> **High-Level Design**: [`HIGH_LEVEL_DESIGN_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/HIGH_LEVEL_DESIGN_2_0.md)  
> **Low-Level Design**: [`LOW_LEVEL_DESIGN_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/LOW_LEVEL_DESIGN_2_0.md)  
> **Archived Specs**: [`docs/archive/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive)  

---

## 1. Executive Summary & Philosophy

The methodology for detecting explosive institutional breakouts has evolved through four distinct stages:

```mermaid
flowchart LR
    A["Version Alpha\n(Static rVOL Threshold)"] -->|"Morning Skew & False Positives"| B["Scoring 1.0 & 2.0\n(100-Point Linear Score & Regime Bonus)"]
    B -->|"Dud Inflation & Winner Clamping"| C["Scoring Engine 3.0\n(Zero Continuous Score & Physical Invariants)"]
    C -->|"Empirical 45/51-Exp Calibration\n(15s Dwell, Top-25% Zone, 0.45% Exp, Cap 3)"| D["Scoring Engine 3.1\n(E10_W3_CAP3 & Tick Parity)"]
```

| Dimension | Version Alpha | Scoring 1.0 & 2.0 | Scoring Engine 3.0 (Baseline) | Scoring Engine 3.1 (Current) |
| :--- | :--- | :--- | :--- | :--- |
| **Philosophy** | Single indicator threshold | Continuous arithmetic sum ($0–100$) | Strict physical price action invariants | Calibrated physical invariants (`E10_W3_CAP3`) + RMS liquidity governance |
| **Market Regime** | Ignored | Nifty 50 modifier ($+10$ / $-25$) | Decoupled (Intrinsic stock volume & alpha) | Decoupled (`midday_freeze=false`; ATR/spread liquidity guard in RMS) |
| **Scoring Formula** | $\text{Vol} > \text{Threshold}$ | $\sum w_i f_i + \text{Regime}$ | Binary Invariant Validation ($\text{True} / \text{False}$) | Binary Invariants + `min_pole_pct >= 0.5%`, `15s` dwell, `0.45%` 3-bar expansion |
| **rVOL Metric** | Day cumulative ratio | Rolling 60-minute window | Strict current 5m candle with 1m linear extrapolation | Strict current 5m SHM candle (`rvol >= 2.0`) + RoV vs contraction/3-bar baseline |
| **Pattern Models** | None | Ad-hoc threshold flags | Flag Contraction + Pure 3-Candle Impulse | Dynamic backward-extended/trimmed Flag (Top-25% OLS floor) + Pure Impulse |
| **Reversal Guard** | None | None | 50% Pole Retracement Guard (Evaluated First) | 50% Pole Retracement + 5-bar recent-pole / 3-bar breakout cooldowns |
| **Wick Guard** | None | None | Close Location Value ($\text{CLV} \ge 0.75$) | $\text{CLV} \ge 0.75$ + `15s` intrabar maturity (`min_candle_elapsed_sec`) |
| **Range / Liquidity** | None | None | Directional Thrust $\ge 2.0\times \max(\overline{\text{Thrust}}_3, 0.35\text{ATR})$ | Thrust + `pure_3bar_expansion >= 0.45%` + downstream ATR/Spread & `3/sym/day` cap |
| **Evaluation Time**| 50–200 ms | 15–40 ms (Pandas loops) | $< 2\ \mu\text{s}$ per stock (NumPy SHM spin) | $< 2\ \mu\text{s}$ per stock (`symbol_indices` per-tick + 200 Hz SHM + signal detach/reattach) |

---

## 2. Version Alpha: The Static rVOL Threshold

### 2.1 The Concept
Alpha relied on an elementary volume filter:
$$\text{rVOL} = \frac{\text{Current Cumulative Volume}}{\text{Average Daily Volume}} > 2.0$$

### 2.2 Why Alpha Failed:
1. **The Morning Outlier Skew**: Between 09:15 and 09:30 AM, opening market crosses and overnight order matching naturally produce high volume. Nearly every stock triggered $\text{rVOL} > 2.0$, generating an avalanche of false alerts.
2. **Midday Stagnation**: By 12:30 PM, the denominator (full-day volume) diluted intraday volume spikes, causing the system to miss afternoon breakouts.
3. **Zero Price Action Confirmation**: The scanner triggered on high-volume dojis, flat consolidation days, and large institutional block trades executing inside narrow bid-ask ranges.

---

## 3. Scoring 1.0 & 2.0: The 100-Point Linear Combination Trap

### 3.1 The 100-Point Pillar Architecture
To address Alpha's shortcomings, Scoring 1.0 and 2.0 constructed a multi-factor quantitative model aggregating four orthogonal pillars into a normalized 0–100 score:

```mermaid
xychart-beta
    title "100-Point Scoring Matrix (Legacy 1.0 / 2.0)"
    x-axis ["Volume & Variance", "Pos & Freshness", "Dir. Momentum", "Micro-Tick Vel."]
    y-axis "Max Points" 0 --> 35
    bar [25, 20, 30, 25]
```

- **Pillar 1 (Volume & Variance - 25 pts)**: Historical 5m rVOL (15 pts), cadenced variance surge $Z_{\text{vol}}$ (10 pts), inactivity decay (-15 pts).
- **Pillar 2 (Position & Freshness - 20 pts)**: Proximity to HOD/LOD (10 pts), extreme printed within $\le 15\text{ mins}$ (10 pts).
- **Pillar 3 (Directional Momentum - 30 pts)**: Daily % change (10 pts), 5m impulse $\Delta P_{5m}$ (20 pts), counter-trend penalty (-10 pts).
- **Pillar 4 (Micro-Tick Velocity - 25 pts)**: 5-tick thrust (10 pts), candle color (5 pts), 3-tick book sweep (10 pts).
- **Macro Nifty 50 Regime Modifier**:
  $$\text{Final Score} = \text{Score}_{\text{Pillars}} + \text{Regime\_Bonus} \quad (+10\text{ on trend, } -25\text{ on counter-trend})$$

### 3.2 Why the 100-Point System Fell Apart (The Fatal Flaws):

1. **The Optimization Trap**:
   - A threshold of 70 triggered 20 trades on a choppy Tuesday (mostly losers); 80 sat completely idle on a rotational Thursday, missing huge winners. The system was caught in endless curve-fitting cycles.
2. **Artificial Dud Inflation**:
   - A sluggish stock drifting with no institutional interest accumulated 65 points from small tick wiggles and proximity to HOD. Because Nifty was up $+0.8\%$, it received a $+10$ point regime bonus, crossing the 75-point entry gate and executing a dud trade.
3. **Counter-Trend Winner Clamping**:
   - An explosive, independent stock with massive volume ($\text{rVOL} = 5.2\times$) breaking out on company-specific news achieved 90 points. But because Nifty was down $-0.5\%$, the system slapped it with a $-25$ point penalty, clamping it to 65 points and completely missing the biggest runner of the day.
4. **The Aspect Ratio Degree Slope Trap**:
   - Scoring 2.0 evaluated flag breakouts by measuring the regression line angle in degrees ($\theta \le 45^\circ$).
   - Because rupee prices vary wildly across Indian stocks, angle in degrees is distorted: a ₹49,000 stock (MRF/BOSCHLTD) moving ₹50 produced an $89^\circ$ slope, while a ₹150 stock (Tata Motors) moving ₹0.50 produced a $5^\circ$ slope.
5. **Dead-Lull Micro-Range Traps**:
   - Breakout logic triggered when current price broke the 3-candle high with volume. During sleepy midday lulls where candles were only 10 paise wide, a tiny 15-paise tick with minor volume triggered a "breakout" alert.
6. **Wick Rejection Blindness (Shooting Stars)**:
   - Stocks that surged past resistance intra-bar but were immediately slammed back down by aggressive sellers left long upper wicks (shooting stars). The linear score awarded full points for the intra-bar high, buying directly into tops.

---

## 4. Scoring Engine 3.0: Zero Continuous Score & Pure Invariants

Scoring Engine 3.0 completely discards linear scores and market regime filters in favor of **strict physical price action and volume invariants**.

```mermaid
flowchart TD
    SpinStart["POSIX Shared Memory Spin-Loop (< 2 us)"] --> Iterate["Iterate 221 F&O Stocks"]
    
    subgraph SubEarlyGates ["O(1) Micro-Gates (< 50ns)"]
        Iterate --> G1{"Candle ts == Cached ts?"}
        G1 -->|"Yes"| Skip["Skip to Next Symbol"]
        G1 -->|"No"| G2{"Status active on current ts?"}
        G2 -->|"Yes"| Skip
        G2 -->|"No"| G3{"Strict 5m rVOL >= 2.0x?"}
        G3 -->|"No: Low institutional activity"| Skip
        G3 -->|"Yes"| G4{"Wall-clock elapsed >= 45s?"}
        G4 -->|"No: Jitter guard"| Skip
    end

    subgraph SubArchetypes ["Deterministic Archetype Evaluation"]
        G4 -->|"Yes"| EvalFlag["Archetype 1: Bull / Bear Flag Breakout"]
        EvalFlag -->|"Passed: 50% Retracement + Reg Line + RoV + CLV"| AddAction["Add to Loop-Local Actionable List"]
        
        EvalFlag -->|"No Flag"| EvalPure["Archetype 2: Pure 3-Candle Impulse Breakout"]
        EvalPure -->|"Passed: Thrust >= 2x + RoV + CLV"| AddAction
        EvalPure -->|"No Setup"| Skip
    end

    AddAction --> Next["Next Symbol"]
    Skip --> Next
    Next --> CheckEnd{"Universe finished?"}
    CheckEnd -->|"Yes"| Dispatch["Sort by rVOL Descending -> Push to alerts_breakout.ipc"]
```

### 4.1 Key Mathematical Invariants in 3.0:

1. **Abolition of the Continuous Score**:
   - A trade either meets the strict physical definition of an institutional impulse or flag breakout, or it does not. Zero subjective weights.
2. **Decoupling from Broad Market Regime**:
   - High relative volume ($\text{rVOL} \ge 2.0\times$) proves that institutional capital is active in that specific stock. The stock has uncoupled from Nifty, and trades are evaluated strictly on stock-intrinsic momentum.
3. **Strict Current Candle rVOL with Minute-Boundary Linear Extrapolation**:
   - Pre-indexed 1-minute historical median baseline ($221 \times 375$).
   - Exact minute edges ($60\text{s}, 120\text{s}, 180\text{s}, 240\text{s}, 300\text{s}$) evaluate accumulated bar volume directly.
   - Intra-minute ticks linearly extrapolate current minute volume to the upcoming minute edge ($\Delta v \times \frac{60}{\tau}$). Zero rolling lag.
4. **50% Retracement Invariant (Evaluated First)**:
   - For Archetype 1 (Flag Breakout), price must hold the upper half of the pole:
     $$\text{Retracement Depth} = \frac{\text{Pole High} - \text{Contraction Low}}{\text{Pole High} - \text{Pole Low}} \le \mathbf{0.50}$$
   - If price pulls back deeper than $50\%$, it is rejected immediately as a structural reversal before fitting regression lines.
5. **Directional Thrust with Dead-Lull Floor**:
   - For Archetype 2 (Pure Impulse), directional expansion from open is enforced:
     $$\text{Thrust} = \text{High} - \text{Open} \ge \mathbf{2.0 \times \max\left(\overline{\text{Thrust}}_3, \; 0.35\times\text{ATR}\right)}$$
   - Eliminates false breakouts on micro-range 10-paise candles.
6. **Close Location Value (CLV - Anti-Wick Guard)**:
   $$\text{CLV} = \frac{\text{Current Price} - \text{Current Low}}{\text{Current High} - \text{Current Low}} \ge \mathbf{0.75}$$
   - Guarantees that buyers are in complete control and price is trading in the top 25% of the bar, eliminating shooting stars.
7. **Loop-Local rVOL Priority Dispatching**:
   - Candidates triggering on the same bar are sorted by **`rvol` descending**. The stock experiencing the largest institutional volume surge is allocated margin first.

---

## 5. Scoring Engine 3.1: Empirical Calibration & Parity Architecture (`Nov 26 – Dec 02`)

Systematic `45`- and `51`-hypothesis experimentation (`Nov 16 – Dec 01, 2026` across Pre-Expiry and Post-Expiry sessions; see [`EXPERIMENT_45_51_LEGACY_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_45_51_LEGACY_SUMMARY.md)) exposed four structural weaknesses in uncalibrated **3.0 (`H0_BASELINE`)**—intrabar wick spikes in the first seconds of a 5m bar, shallow OLS trendline triggers deep inside flags, tight 3-bar range pokes, and uncapped post-expiry churning under statutory charges (`-₹1,408,889` Paper / `-₹1,773,974` Delayed across `Nov 25 – Dec 01`).

### Key Upgrades in 3.1 (`E10_W3_CAP3` Calibration)
1. **`15s` Candle Dwell Guard (`min_candle_elapsed_sec = 15.0`)**: Eliminates unstable first-15-second tick noise while preserving breakout earliness (`30s` dwell degraded net profitability and delayed entry fills).
2. **Top-25% Pole Zone Buffer (`flag_pole_buffer_pct = 0.25`)**: Enforces `req_trig = max(proj_trigger, pole_high - 0.25 * pole_height)` (mirrored for bears) so flat or downward-sloping OLS trendlines cannot trigger mid-flag entries.
3. **Pure Impulse 3-Bar Expansion (`pure_3bar_expansion_pct = 0.0045`)**: Requires at least `0.45%` expansion from the 3-bar opposite extreme before firing `PURE_BULL_BREAKOUT` / `PURE_BEAR_BREAKDOWN`, filtering choppy range breaks.
4. **Pole Amplitude & Consolidation Bounds**: Enforces `min_pole_pct = 0.005` (`0.50%`), `max_consolidation_candles = 5`, backward/forward pole refinement, and `quarantine_cooldown_sec = 5.0`.
5. **Tick-Level Selective SHM Parity (`symbol_indices`) & Signal Resilience**: Supports targeted symbol-level evaluation on every equity tick in simulation and signal-driven `SIGUSR1`/`SIGUSR2` SHM detach/reattach in live operation.
6. **Downstream RMS Governance (`max_alerts_per_symbol_per_day = 3` + ATR/Spread Gate)**: Works in tandem with [`RMSService`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py) (`passes_spread_gate <= 3%` and `passes_atr_spread_gate >= 2.0x`), cutting baseline churn and turning Post-Expiry net Paper P&L from `-₹1,408,889` (`H0_BASELINE`) to `+₹765,482` (`E10_W3_CAP3`).

---

## 6. Scoring Version Registry & Triggers

| Scoring Version | Release Date | Architecture | Outcome |
| :--- | :--- | :--- | :--- |
| **Alpha** | Oct 2026 | Static volume threshold | Flooded with morning outliers and false chop |
| **1.0 & 2.0** | Nov 2026 | 100-Point 4-pillar sum + Nifty regime | Curve-fitting trap, dud inflation, counter-trend clamping |
| **3.0** | Nov 2026 | Zero continuous score, physical invariants, 50% retracement | Foundation invariant engine (`H0_BASELINE`); over-traded post-expiry |
| **3.1** | Dec 2026 | `E10_W3_CAP3` calibration (`15s`, `Flag 0.25`, `3Bar 0.45%`, `Cap 3`, ATR/Spread, SHM signals) | **Current Active Production Spec** |

### What Would Trigger a Next-Generation Scoring Engine (`3.2` / `4.0`)?
Following retirement of the `45/51`-track intraday momentum tuning series (`2026-12-02`), a radically different strategy generation would be justified along these empirical findings:
- **Post-Expiry Transaction Tax Drag & Body Expansion (`E15` Insight)**: With statutory charges consuming the majority of gross post-expiry gains, pure-candle body expansion (`Body >= 0.35%`, tested in `E15`) emerged as a strong chop filter (`₹52,979` Post-Expiry DD vs `₹192,955` in `E10`).
- **Option Greeks & Term-Structure Filtering**: Now that Upstox v3 Option Greeks (`delta`, `gamma`, `theta`, `vega`, `iv`, `oi`) are recorded live into `option_depth.parquet` (`2026-12-01`), next-generation entries can price IV skew, theta decay, and post-expiry delta efficiency directly rather than relying purely on underlying spot breakouts.
- **Order Flow Imbalance & Multi-Day Structural Anchoring**: Incorporating Level-2 / Level-3 depth imbalance (C++ / cumulative delta) alongside Volume Profile Value Area (`VAH` / `VAL`) and anchored VWAP structural levels.


