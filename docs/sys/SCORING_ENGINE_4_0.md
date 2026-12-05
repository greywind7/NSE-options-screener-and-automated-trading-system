# Alpha Scoring Engine 4.0: Institutional Money-Flow & Dynamic Greeks `ATR_min` Architecture

> **Document Type**: Quantitative Strategy, Plain-English Walkthrough & System Specification  
> **Version**: 4.0 (`ER_RV25 + DYN_ATR_TIGHT + G0_LINEAR` Option Scaling, Zero-ML Core)  
> **Supersedes**: [`2026-12-02_SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-12-02_SCORING_ENGINE_3_1.md) *(Preserved as `"3.1"` / `E10_W3_CAP3` baseline mode for A–Z comparative tests)*  
> **Evolution History**: [`2026-11-15_SCORING_EVOLUTION.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-15_SCORING_EVOLUTION.md)  
> **Empirical Validation**: [`part1_precision_and_timing_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part1_precision_and_timing_audit.md) | [`part4_blind_stress_dec03_dec04.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part4_blind_stress_dec03_dec04.md) | [`part5_manifest2_dyn_atr_and_sl_only.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part5_manifest2_dyn_atr_and_sl_only.md)  
> **Implementation Spec**: [`IMPLEMENTATION_MANIFEST_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPLEMENTATION_MANIFEST_4_0.md)  
> **Last Updated**: 2026-12-05 | **Status**: Active Target Specification (Zero-ML Production Core)

---

## 1. Plain-English Introduction (Zero Math Background Needed)

Think of buying an NSE stock option breakout as trying to sprint through two checkpoints cleanly:

1. **Checkpoint 1 — Does the *Stock* Have Real Institutional Buyers/Sellers Pushing One Way? (`ScoringEngine4`)**
   - Old **3.1 (`E10_W3_CAP3`)** checked total trading volume (`rVOL >= 2.0x`) and whether the candle closed near its extreme (`CLV >= 0.75`). **Its blind spot**: a choppy tug-of-war where buyers and sellers fight back and forth *also* creates big volume, and demanding a tiny wick (`CLV >= 0.75`) filtered out strong trend breakouts that simply pulled back slightly inside the 5m bar.
   - **Scoring Engine 4.0** checks **directional money-flow** (`Effort-vs-Result` / `ER`): it counts how much of the current candle's volume actually came on **upticks** (buyers hitting offers) versus **downticks** (sellers hitting bids), pairs that with a tighter **relative volume floor (`rVOL >= 2.5x`)** and how big the candle body is relative to normal stock volatility (`ATR`), while relaxing the harsh wick requirement (`CLV >= 0.55`).
   - Crucially, **Scoring Engine 4.0 does NOT filter by stock `ATR%` itself — instead, it still computes `ATR14`, uses `ATR` internally (for `body_atr` and `0.35 * ATR` baseline thrust), and attaches `atr` + `trigger_price` cleanly onto every `SetupAlert` packet.** Why? Because whether a `0.18%` ATR stock is tradable depends completely on the *option's* price, spread, and Delta — and only RMS sees option quotes & Greeks!

2. **Checkpoint 2 — Can This Specific *Option Contract* Clear Brokerage + Spread? (`RMSService` Deferred Gate)**
   - Once Scoring Engine 4.0 finds a clean stock breakout (`SetupAlert`), [`RMSService`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py) fetches the real option chain quotes **plus live Option Greeks** from [`QuotesBroker`](file:///Users/yorha/Documents/Trading%20Stuff/core/quotes/quotes_broker.py).
   - For *each individual strike* (`ITM2`, `ITM1`, `ATM`, `OTM1`, `OTM2`), RMS calculates the **minimum stock volatility (`ATR_min`)** that this option needs to move enough to cover spread + NSE charges + safety buffer, and promotes qualifying contracts into an `ActionableOpportunity` (consumed by execution tracks **and** the Web UI Alerts screen!).

---

## 2. Why Scoring Engine 3.1 Was Retired (And Why 4.0 Works Better)

### 2.1 Four Concrete Reasons `3.1` (`E10_W3_CAP3`) Failed Our `14`-Day Audit
1. **Noisy Volume Without Directional Flow (`rVOL >= 2.0x` Too Loose, Zero Tick Sign)**: On choppy balance days like Blind **`Dec 03`**, two-sided churn cleared `2.0x` volume cleanly while price whipped back and forth, costing **`3.1`** **`-₹167,966`** Delayed (`24,676+` over-traded chop entries across 11–14 days).
2. **Rigid Wick & Volume Velocity Walls (`CLV >= 0.75`, `RoV >= 2.0x`)**: Demanding top/bottom-25% closes and `2.0x` instant speed rejected genuine institutional pushes that briefly paused before expanding, leaving `Dec 04` mega-trends **+₹219k behind** `4.0` (`+₹699k` vs `+₹919k`).
3. **Static Equity `ATR / Spread` Shortcut Assumed Every Option Has `Delta = 0.50`**: Old `passes_atr_spread_gate()` assumed `dP ≈ 0.50 * ATR`, ignoring whether a cheap `3-DTE` option moves `3–4%` easily on a tiny `0.14%` stock move OR an expensive `28-DTE` option stagnates.
4. **No Dynamic Adaptation Between Weekly/Expiry Leverage vs Far-Month Premium**: Static filters either starved near-expiry setups or got bled by fees far from expiry.

### 2.2 Head-to-Head Proof (`14` Days, `Nov 16 – Dec 04`, `@ ₹250k`/Track, Real-World `Delayed` Net)

| Configuration (`Option Scaling G0_LINEAR` ON, Zero ML) | Pre-Expiry (`6d`) | Post-Expiry (`6d`) | `5` Live Greeks (`Nov 30–Dec 04`) | `Dec 03` Chop | `Dec 04` Trend | **`14`-Day Delayed (`Green`, `DD%`)** | `Core-8` 14d |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Retired `3.1` Baseline (`E10_W3_CAP3`)** | `+₹1,775,966` | `+₹177,017` | `+₹564k` | **`-₹167,966`** | `+₹699,356` | `+₹2,484,373` (`10/14`, `5.0%`) | `+₹959,431` |
| `ER_RV25` (`Money-Flow` without Dyn ATR) | **`+₹1,871,706`** | `+₹683,233` | `+₹1,575,549` (`4/5`) | `+₹247,989` | `+₹835,479` | `+₹3,638,408` (`12/14`, `2.4%`) | `+₹1,286,009` |
| **Engine `4.0` (`Money-Flow` + Dynamic ATR)** | `+₹1,858,470` | **`+₹915,179`** | **`+₹1,830,063` (`5/5`!)** | **`+₹268,693`** | **`+₹918,749`** | **`+₹3,961,091` (`14/14`, `0.0%`!)** | **`+₹1,378,508`** |

- **All `23/23` execution tracks finished net positive across 14 days**, with **`81.4%`** Paper-to-Delayed fill retention (`88.5%` on `Core-8`) and **`14/14` green days (`0.0%` portfolio DD)**.
- **Solo-Track Viability (`1`-Track Live Deployment)**: `fast_momentum_ATM` delivered **`14/14` green Delayed days (`0.0%` DD, `+₹224,806`, worst day `+₹1,254`, `90%` retention)**; `volatility_expansion_ratchet_ATM` delivered **`+₹276,365`** (`1.3%` DD, lowest `45%` fee drag); `adaptive_regime_ATM` led `AccuScore` (`617`, `40.1%` win rate, `13/14` green).

> **Baseline Preservation Mandate**: `3.1` (`E10_W3_CAP3`) remains intact behind config mode `"scoring_mode": "e10"` / `"scoring_version": "3.1"` so the upcoming `Dec 16` Stage A & B A–Z verification tests `3.1`, `4.0`, `B1 Pole-Unlock`, and ML exits fairly side-by-side.

---

## 3. Complete Architecture Pipeline (Where Every Computation Lives)

```mermaid
flowchart LR
    FH["FeedHandler\nTICK.EQ & TICK.OPT\n(incl. Greeks + recv_ts)"] --> CM["CandleManager\n5m OHLCV + ATR14 + rVOL\n+ Lee-Ready Buy/Sell Vol"]
    FH -->|"TICK.OPT"| QB["QuotesBroker (LVC)\nStores Quote + Greeks"]
    CM -->|"48B CANDLE_DTYPE SHM"| SE["ScoringEngine4\nMoney-Flow ER (NO ATR gate)\nrVOL >= 2.5x, CLV >= 0.55"]
    SE -->|"SetupAlert\n(Stock Spot Candidate)"| RMS["RMSService (Gatekeeper)\n1. Daily Cap (3/sym)\n2. Quotes + Greeks Snapshot\n3. Spread <= 3%, Dyn ATR_min"]
    QB <-->|"ROUTER Snapshot\n(Quotes + Greeks)"| RMS
    QB -->|"XPUB Quotes ONLY\n(No Greeks bloat)"| EXEC["Execution Superstructures\n(G0_LINEAR OptScale Tracks)"]
    RMS -->|"ActionableOpportunity\n(Qualifying Individual Options)"| EXEC
    RMS -->|"ActionableOpportunity\n+ Option Contracts List"| UI["Web UI Alerts Tab\n(RMS-Qualified Alerts)"]
```

**Why deferring `ATR_min` from Scoring to RMS is cleaner architecture:**
- `ScoringEngine4` only sees **equity candles** in `shm_ohlc_221` — it has zero knowledge of option premiums, spreads, or Greeks.
- `RMSService` sits right next to `QuotesBroker` and already resolves each strike (`ITM2..OTM2`). Moving `ATR_min` to RMS lets **different strikes on the same stock** be judged independently by their own live premium, Delta, Gamma, and spread!
- Sending `AlertsTab` data directly from RMS guarantees the operator UI never cries wolf on signals whose options are illiquid or below dynamic break-even `ATR_min`.

---

## 4. Every Mathematical Equation Explained in Plain English

### 4.1 Signed Money-Flow (`CandleManager` $\to$ `ScoringEngine4`)

**What we are trying to measure**: *"Of all the shares traded inside this 5-minute bar, did aggressive buyers push price UP, or did sellers slam price DOWN?"*

1. **Per-Tick Lee-Ready Flow Classification** (updated inside [`CandleManager`](file:///Users/yorha/Documents/Trading%20Stuff/core/candles/candle_manager.py) on every `TICK.EQ` with volume increment $\Delta V_k = \max(0, V_k - V_{k-1})$):
   $$\text{tick\_sign}_k = \begin{cases} +1 & \text{if } \text{LTP}_k > \text{LTP}_{k-1} \\ -1 & \text{if } \text{LTP}_k < \text{LTP}_{k-1} \\ \text{tick\_sign}_{k-1} & \text{if } \text{LTP}_k = \text{LTP}_{k-1} \text{ (carries previous sign)} \end{cases}$$
   $$V_{\text{buy}} = \sum_{k:\,\text{tick\_sign}_k = +1} \Delta V_k, \qquad V_{\text{sell}} = \sum_{k:\,\text{tick\_sign}_k = -1} \Delta V_k$$
   - *Plain English*: If a trade pushes the stock price up even a tick, its shares go into the **buyer bucket** ($V_{\text{buy}}$); if it pushes price down, they go into the **seller bucket** ($V_{\text{sell}}$). Zero-change ticks continue whichever side was pushing last.

2. **Directional Flow Share (`flow_share`)**:
   $$\text{buy\_share} = \frac{V_{\text{buy}}}{\max(1.0,\; V_{\text{buy}} + V_{\text{sell}})}, \qquad \text{sell\_share} = \frac{V_{\text{sell}}}{\max(1.0,\; V_{\text{buy}} + V_{\text{sell}})}$$
   $$\text{flow\_share} = \begin{cases} \text{buy\_share} & \text{for Bullish setup} \\ \text{sell\_share} & \text{for Bearish setup} \end{cases}$$
   - *Rationale*: A `0.50` flow share means buyers and sellers are fighting evenly (chop). Requiring $\ge 0.58$ (Flag) or $\ge 0.60$ (Pure) proves genuine one-sided order aggression.

3. **Close Location Value (`CLV` — Wick Rejection Guard)**:
   $$\text{CLV}_{\text{bull}} = \frac{C - L}{\max(0.01,\; H - L)}, \qquad \text{CLV}_{\text{bear}} = \frac{H - C}{\max(0.01,\; H - L)}$$
   - *Why lowered from `0.75` (`3.1`) to `0.55` (`4.0`)*: Once tick flow already proves `>= 58–60%` one-sided buying, the price doesn't need to sit in the literal top 25% of the bar — closing in the upper 45% (`>= 0.55`) confirms no ugly shooting-star rejection without throwing away normal mid-bar momentum pulls.

4. **Body-Normalized Effort-vs-Result (`effort_res`)**:
   $$\text{body\_atr} = \frac{|C - O|}{\max(0.01,\; \text{ATR}_{14})}$$
   $$\text{effort\_res}_{\text{flag}} = \text{flow\_share} \times \text{rVOL} \times \max(0.15,\; \text{body\_atr})$$
   $$\text{effort\_res}_{\text{pure}} = \text{flow\_share} \times \text{rVOL} \times \max(0.0,\; \text{body\_atr})$$
   - *Plain English*: Think of **Volume × Flow = Effort**, and **Candle Body ÷ Normal ATR = Result**. Big effort (`2.5x+` volume with `60%` buyers) that only produces a tiny doji candle means hidden resistance absorbed the buying ("churn"). Big effort *multiplied by* real price displacement passes cleanly!

---

### 4.2 Exact Entry Gates in Scoring Engine 4.0

#### Early Per-Symbol Gates (Microsecond SHM Scan)
1. Same-bar duplicate guard (`status_bar_idx == bar_idx`) & unchanged timestamp guard (`ts == last_evaluated_ts`).
2. Active candle dwell guard: $(t_{\text{now}} - t_{\text{bar\_open}}) \ge \mathbf{15.0\text{ s}}$.
3. Raised Institutional Volume floor: $\text{rVOL} \ge \mathbf{2.5\times}$ *(up from `2.0x` in `3.1` — removes weak morning drifts)*.
4. Rate of Volume vs recent baseline: $\text{RoV}_{\text{ratio}} = \frac{V_{\text{bar}} / \max(1.0,\; \Delta t_{\text{bar}})}{\overline{\text{RoV}}_{\text{baseline}}} \ge \mathbf{1.5\times}$ *(relaxed from `2.0x` because flow share + `rVOL >= 2.5x` already guard quality)*.
5. *(No `ATR%` cutoff here! `ATR` is attached to `SetupAlert` and gated dynamically in RMS per option contract.)*

#### Archetype 1: Money-Flow Flag Breakout (`FLAG_BULL_BREAKOUT` / `FLAG_BEAR_BREAKDOWN`)
- Same structural pole (1–3 uniform candles, `min_pole_pct >= 0.50%`, backward/trim refinement) + 2–5 contraction bars + `volume_dry_up >= 2.0x` + **50% retracement invariant checked first**.
- OLS trendline + Top/Bottom-25% pole zone floor (`flag_pole_buffer_pct = 0.25`):
  $$\text{Bull req\_trig} = \max(\hat{y}_{\text{OLS}},\; H_{\text{pole}} - 0.25 \cdot \Delta_{\text{pole}}), \qquad \text{Bear req\_trig} = \min(\hat{y}_{\text{OLS}},\; L_{\text{pole}} + 0.25 \cdot \Delta_{\text{pole}})$$
- Confirmation thresholds:
  $$\text{flow\_share} \ge \mathbf{0.58}, \quad \text{RoV}_{\text{ratio}} \ge \mathbf{1.5}, \quad \text{CLV} \ge \mathbf{0.55}, \quad \text{effort\_res}_{\text{flag}} \ge \mathbf{1.10}$$

#### Archetype 2: Pure 3-Candle Money-Flow Impulse (`PURE_BULL_BREAKOUT` / `PURE_BEAR_BREAKDOWN`)
- Guarded by recent-breakout (`< 3` bars) and recent-pole (`< 5` bars) anti-chop locks *(preserves `14/14` green smoothness vs optional `B1` bypass saved for R&D)*.
- Price breaks 3-bar extreme with **3-bar expansion $\ge \mathbf{0.40\%}$** (`pure_3bar_expansion_pct = 0.0040`, slightly looser than `3.1`'s `0.45%`) and directional thrust:
  $$\text{thrust\_mult} = \frac{|C - O|}{\max(\overline{\text{Thrust}}_3,\; 0.35 \cdot \text{ATR}_{14})} \ge \mathbf{1.50}$$
- Confirmation thresholds:
  $$\text{flow\_share} \ge \mathbf{0.60}, \quad \text{RoV}_{\text{ratio}} \ge \mathbf{1.5}, \quad \text{CLV} \ge \mathbf{0.55}, \quad \text{effort\_res}_{\text{pure}} \ge \mathbf{1.25}$$

---

### 4.3 Dynamic Option-Derived `ATR_min` in `RMSService` (`solve_dynamic_atr_min`)

**Plain-English Question Being Solved**: *"For this exact option right now (costing `Ask` ₹, with spread `Spread%`, `Delta`, `Gamma`, and `Theta`), how volatile (`ATR_min`) does the underlying stock need to be so a normal breakout comfortably pays off trading costs and leaves net profit?"*

#### Step 1: Total Profit Hurdle Needed on the Option ($H_{\text{eff}}$)
Every option entry immediately starts slightly behind because of three real costs:
$$H_{\text{eff}} = \max\Big(0.015,\;\; \underbrace{\text{Spread\%}}_{\frac{\text{Ask} - \text{Bid}}{\text{Ask}}} + \underbrace{0.0024}_{\text{NSE STT + GST wall}} + \underbrace{h_{\text{margin}}}_{0.012\;(1.2\%\text{ edge})} + \underbrace{\frac{|\min(0,\theta_{\text{daily}})| \cdot (\tau_{\text{hold}} / 22500)}{P_{\text{ask}}}}_{\text{Theta decay over }600\text{s hold}}\Big)$$
- *In plain English*: You immediately lose the bid-ask spread when buying at Ask and selling at Bid, plus `~0.24%` in NSE/brokerage sell taxes (roughly `₹47 + 0.23% * sell * 1.18`), plus `1.2%` minimum real edge (`DYN_ATR_TIGHT`), plus whatever option value melts from time decay ($\theta$) during an average `10`-minute (`600s` out of a `22,500s` 6.25h NSE day) trade. Floor = `1.5%`.

#### Step 2: How Much Does This Option Move When the Stock Moves? (Leverage $\Omega$ & Convexity $\Lambda_\Gamma$)
Let stock price be $S$ (`spot`), option Ask price be $P_{\text{ask}}$, option $\Delta \ge 0$, $\Gamma \ge 0$, and suppose a real breakout carries the stock by $dS = S \cdot (m \cdot \text{ATR\%})$ where $m = 1.25$ (`DYN_ATR_TIGHT`: breakouts extend `~1.25×` 5m ATR):
$$\Omega = \frac{S \cdot |\Delta|}{P_{\text{ask}}} \quad \text{(Option Leverage Factor: if }\Omega = 15,\text{ a }+1\%\text{ stock move lifts the option }+15\%\text{)}$$
$$\Lambda_\Gamma = \frac{S^2 \cdot \Gamma}{P_{\text{ask}}} \quad \text{(Gamma Boost: extra acceleration as Delta grows mid-move)}$$
By second-order Taylor expansion of option return $\frac{dP}{P_{\text{ask}}}$:
$$\frac{dP}{P_{\text{ask}}} = \Omega \cdot x + \frac{1}{2} \Lambda_\Gamma \cdot x^2 = H_{\text{eff}}, \qquad \text{where } x = m \cdot \text{ATR}_{\min}$$

#### Step 3: Exact Closed-Form Solution (With Pre-Greeks Fallback Safeguard)
- **Live Greeks Path ($\Gamma > 10^{-7}$, normal live & post-`Nov 30` data)**: Solve the quadratic cleanly:
  $$x = \frac{-\Omega + \sqrt{\Omega^2 + 2\,\Lambda_\Gamma\, H_{\text{eff}}}}{\Lambda_\Gamma}, \qquad \text{ATR}_{\min} = \text{clip}\!\left(\frac{x}{m},\;\; 0.0010,\;\; 0.0045\right)$$
- **Pre-Greeks / Linear Leverage Path ($\Gamma \le 10^{-7}$, used ONLY on pre-`Nov 30` sim dates via `compute_assumed_delta`!)**: Notice as $\Gamma \to 0$, $\frac{1}{2}\Lambda_\Gamma x^2$ vanishes cleanly:
  $$\Omega \cdot (m \cdot \text{ATR}_{\min}) = H_{\text{eff}} \quad \Longrightarrow \quad \text{ATR}_{\min} = \text{clip}\!\left(\frac{H_{\text{eff}}}{m \cdot \Omega},\;\; 0.0010,\;\; 0.0045\right)$$
  *(If quote lacks valid spot/ask or $|\Delta| \le 0.05$, fails safe to static `0.0025`.)*

#### Step 4: Plain-English Worked Example (Why One Number Fits All Expiries!)
- **Cheap `3-DTE` Option**: Stock $S = ₹1000$, Option $P_{\text{ask}} = ₹14$, $|\Delta| = 0.50$, $\text{Spread\%} = 1.4\%$, $\text{Total hurdle } H_{\text{eff}} \approx 3.0\%$.
  - Option leverage $\Omega = (1000 \times 0.50) / 14 = \mathbf{35.7}$.
  - Required stock $\text{ATR}_{\min} \approx 0.030 / (1.25 \times 35.7) = \mathbf{0.067\%} \to \text{clamped to } \mathbf{0.10\%}$.
  - *Meaning*: Cheap near-expiry options multiply small stock moves fast, so `0.15%–0.20%` ATR stocks pass easily!
- **Expensive `28-DTE` Option**: Stock $S = ₹1000$, Option $P_{\text{ask}} = ₹45$, $|\Delta| = 0.50$, $\text{Spread\%} = 1.4\%$, $\text{Total hurdle } H_{\text{eff}} \approx 3.0\%$.
  - Option leverage $\Omega = (1000 \times 0.50) / 45 = \mathbf{11.1}$.
  - Required stock $\text{ATR}_{\min} \approx 0.030 / (1.25 \times 11.1) = \mathbf{0.216\%}$ *(and if wide spread `2.2%`, $\text{ATR}_{\min} \approx \mathbf{0.27\%}$)*.
  - *Meaning*: Expensive far-expiry options move sluggishly, so weak `0.16%` ATR stocks get automatically blocked!

---

### 4.4 RMS Pre-Greeks Assumption & Guardrails (`compute_assumed_delta`)
1. **Live Production**: Upstox `TICK.OPT` feeds real-time `delta`, `gamma`, `theta`, `vega`, `iv`. **Live mode NEVER silently invents assumed Greeks when real Greeks are expected** — it uses recorded feed Greeks (falling back cleanly to linear `ATR_min` / `0.0025` only with explicit counter/flag telemetry if an isolated strike arrives before its first Greeks packet).
2. **Simulation (`ColumnarSimEngine`) Strictly Scoped by Date**:
   - **Pre-Greeks dates (`session_date < "2026-11-30"`)**: Recorded `option_depth.parquet` lacks `delta`/`gamma` columns or contains all `0.0`. Simulation computes causal Black-Scholes-style inverse-moneyness assumed delta `compute_assumed_delta(spot, strike, opt_type, dte_days, mid)` with `gamma = 0.0`.
   - **Greeks-Available dates (`session_date >= "2026-11-30"`)**: Strictly requires real `delta` / `gamma` from Parquet/QuotesBroker; if missing/zero, logs explicit diagnostic warning rather than masking missing feed Greeks behind fake `Pre-Greeks` formulas!

---

## 5. Production Configuration Target (`config/strategies.json`)

```json
"scoring_engine_4_0": {
  "scoring_version": "4.0",
  "scoring_mode": "effort_res",
  "min_volume_thrust_mult": 2.5,
  "min_clv": 0.55,
  "min_rov_mult": 1.5,
  "pure_3bar_expansion_pct": 0.0040,
  "min_pole_pct": 0.005,
  "max_consolidation_candles": 5,
  "flag_pole_buffer_pct": 0.25,
  "min_candle_elapsed_sec": 15.0,
  "flag_min_flow_share": 0.58,
  "flag_min_effort_res": 1.10,
  "pure_min_flow_share": 0.60,
  "pure_min_thrust_mult": 1.50,
  "pure_min_effort_res": 1.25,
  "pole_unlock_enabled": false,
  "max_alerts_per_symbol_per_day": 3
},
"risk": {
  "max_spread_pct": 0.03,
  "atr_spread_gate_enabled": true,
  "atr_spread_gate_mult": 2.0,
  "dynamic_atr_gate": {
    "enabled": true,
    "mode": "DYN_ATR_TIGHT",
    "h_margin": 0.012,
    "m_mult": 1.25,
    "hold_sec": 600.0,
    "atr_min_floor": 0.0010,
    "atr_min_cap": 0.0045
  }
}
```
*(Exit behavior stays **Zero-ML `option_convexity_scaling` (`G0_LINEAR`)** across all tracks; experimental toggles `scoring_mode = "e10"` [`3.1` baseline] and `pole_unlock_enabled = true` [`B1`] remain switchable for `Dec 16` A–Z comparison.)*
