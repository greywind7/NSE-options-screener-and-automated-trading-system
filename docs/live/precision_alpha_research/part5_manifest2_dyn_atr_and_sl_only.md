# Part 5 (Manifest 2): Option-Derived `ATR_min`, Spread-Safe Ratchets & `SL_ONLY` Breakthrough (`Nov 16 – Dec 04`)

> **Plain-English Summary**: Instead of guessing `ATR >= 0.25%`, we let the option's actual price, Delta, and Live Gamma compute the exact stock volatility needed to clear fees (`DYN_ATR_TIGHT`), **and** we tested fixing our ratchet scaling bug cleanly (`SPREAD_SAFE_RATCHET` vs `RATCHET_TARGET_OPT` vs `SL_ONLY` vs true `G0_LINEAR`).
>
> **Critical Apples-to-Apples Audit (`task-6233`)**: Our first Manifest 2 run accidentally ran `M2_*__FIXED` with `opt_scale=False` (naked unscaled exits), whereas Cycle 2's `FIXED` baseline ran `G0_LINEAR` (`opt_scale=True`). Re-running everything with true **`G0_LINEAR` (`opt_scale=True`)** confirmed three crystal-clear truths:
> 1. **`DYN_ATR_TIGHT` beats fixed `0.25%` / unrestricted ATR across all 3 signal families under true `G0_LINEAR` on overall `14`-day AND `5` Live Greeks totals** (`ER +₹3.96M` `14/14` green, `0.0%` DD; `TP +₹3.42M`; `B1 +₹4.22M`, `0.3%` DD, `+₹942k` on `Dec 04`), **while winning `5/14` individual days** (its edge comes from shielding flat Post-Expiry chop and unlocking cheap trends, while `B1` `Dec 03` chop trailed fixed `0.25%`: `+₹26k` vs `+₹125k`).
> 2. **Splitting Fixed-Target (`9`) vs Ratchet/Runner (`14`) tracks**: Regression + Greeks **did** boost Fixed-Target chop days by `+42%–51%`; however, scaling Ratchet/Runner targets/steps dynamically (`SPREAD_SAFE_RATCHET`, `RATCHET_TARGET_OPT`) **failed badly** (`-₹105k to -₹218k`, halving `Dec 04` trends). Leaving native ratchet targets/steps intact (`REG_SELECTIVE`) kept Ratchet/Runner #1 (`+₹2,621,641` on `B1`).
> 3. **Simple `G0_LINEAR` + ML SL (`SL_ONLY_G0`) did NOT beat `FIXED_G0`** (`+₹4.17M` vs `+₹4.22M`). The record `+₹4,431,528` (`14/14` green) in `M2_B1_DYN_ATR_TIGHT__SL_ONLY` came from **Delta/Gamma MAE Stop-Loss + `[0.85, 1.40]` Delta-leverage ratchet scaling + native unscaled targets on ratchet tracks + `600s` Post stall** — and **because this was discovered post-hoc on `14` days, it must prove itself blindly on `Dec 05–19` before live promotion!**

---

## 1. Did Derived `ATR_min` Beat Fixed `0.25%` & Cycle 2 Baseline (True `G0_LINEAR` Apples-to-Apples)?

| Signal & Rule (`CAP250K`) | Pre-Expiry (`6d` D) | Post-Expiry (`6d` D) | `5` Live Greeks (`Nov 30–Dec 04` D) | `Dec 03` Chop (D) | `Dec 04` Trend (D) | **`14`d Paper** | **`14`d Delayed (`Grn`, `DD%`)** | `Core-8` 14d D |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **C2 Baseline `E10` (`FIXED G0_LINEAR`)** | `+₹1,775,966` | `+₹177,017` | `+₹564k` | `-₹167,966` | `+₹699,356` | `+₹3,602,884` | `+₹2,484,373` (`10/14`, `5.0%`) | `+₹959,431` |
| **C2 `ER_RV25` (`No ATR`, `G0_LINEAR`)** | **`+₹1,871,706`** | `+₹683,233` | `+₹1,575,549` | `+₹247,989` | `+₹835,479` | `+₹4,622,379` | `+₹3,638,408` (`12/14`, `2.4%`) | `+₹1,286,009` |
| `M2 ER_DYN_TIGHT FIXED` *(naked `opt=False`)* | `+₹1,774,328` | **`+₹1,060,485`** | `—` | **`+₹298,798`** | `+₹704,443` | `+₹4,607,817` | `+₹3,838,054` (`13/14`, `0.0%`) | `+₹1,137,598` |
| **`M2 ER_DYN_TIGHT FIXED_G0` (`opt=True`)** | `+₹1,858,470` | `+₹915,179` | **`+₹1,830,063`** | `+₹268,693` | **`+₹918,749`** | **`+₹4,868,730`** | **`+₹3,961,091` (`14/14`, `0.0%`!)** | **`+₹1,378,508`** |
| **C2 `TP_RV25 + 0.25%` (`FIXED G0_LINEAR`)** | `+₹1,174,792` | **`+₹1,508,516`** | `+₹1,671,557` | `+₹293,159` | `+₹353,408` | `+₹4,331,678` | `+₹3,329,876` (`12/14`, `2.8%`) | **`+₹1,351,775`** |
| `M2 TP_DYN_TIGHT FIXED` *(naked `opt=False`)* | `+₹1,297,007` | `+₹1,432,552` | `—` | `+₹270,005` | `+₹408,801` | `+₹4,266,080` | `+₹3,408,364` (`10/14`, `5.4%`) | `+₹1,283,193` |
| **`M2 TP_DYN_TIGHT FIXED_G0` (`opt=True`)** | **`+₹1,414,479`** | `+₹1,151,004` | **`+₹1,685,708`** | **`+₹401,055`** | **`+₹458,415`** | **`+₹4,577,210`** | **`+₹3,424,953`** (`11/14`, `4.3%`) | `+₹1,330,942` |
| **C2 `B1 PoleUnlock + 0.25%` (`G0_LINEAR`)** | **`+₹2,370,709`** | `+₹769,489` | `+₹1,577,011` | **`+₹124,973`** | `+₹828,000` | `+₹5,232,609` | `+₹4,093,171` (`11/14`, `1.8%`) | `+₹1,418,549` |
| **C2 `B1 + 0.25% REG_SELECTIVE` (`G1`)** | `+₹2,337,564` | `+₹938,712` | `—` | `+₹123,510` | `+₹865,604` | `+₹5,348,309` | `+₹4,265,389` (`12/14`, `1.0%`) | `+₹1,470,340` |
| `M2 B1_DYN_TIGHT FIXED` *(naked `opt=False`)* | `+₹2,299,795` | `+₹1,226,467` | `—` | `-₹48,982` | `+₹669,760` | `+₹5,037,788` | `+₹4,147,041` (`12/14`, `2.2%`) | `+₹1,376,117` |
| **`M2 B1_DYN_TIGHT FIXED_G0` (`opt=True`)** | `+₹2,351,107` | `+₹903,507` | **`+₹1,645,815`** | `+₹25,983` | **`+₹941,654`** | `+₹5,309,719` | `+₹4,222,252` (`12/14`, `0.3%`) | `+₹1,454,951` |
| `M2 B1_DYN_TIGHT SL_ONLY_G0` (`True G0 + SL`) | `+₹2,285,236` | `+₹952,850` | `—` | `+₹7,562` | `+₹925,539` | `+₹5,206,957` | `+₹4,171,187` (`11/14`, `0.9%`) | `+₹1,366,983` |
| **`M2 B1_DYN_TIGHT SL_ONLY` (`Delta/Gamma SL`)** | `+₹2,252,929` | **`+₹1,371,180`** | `—` | `+₹6,519` | `+₹800,900` | **`+₹5,424,344`** | **`+₹4,431,528` (`14/14`, `0.0%`!)** | **`+₹1,540,065`** |

### Plain-English Verdict on Derived `ATR_min` (`5/14` Days vs Full Totals):
- **Overall Totals**: Under true `G0_LINEAR` (`opt_scale=True`), `DYN_ATR_TIGHT` improved all 3 families (`ER`: `+₹3.96M`, **`14/14` green, `0.0%` DD**; `TP`: `+₹3.42M`; `B1`: `+₹4.22M`, **`0.3%` DD**) and won the `5` Live Greeks days (`Nov 30–Dec 04`) across all 3 (`ER` `+₹1,830k` `5/5` grn vs `+₹1,576k`; `TP` `+₹1,686k` vs `+₹1,672k`; `B1` `+₹1,646k` vs `+₹1,577k`).
- **Day-by-Day Reality Check**: Across the `14` days individually, `DYN_ATR_TIGHT` beat Static on **`5/14` days** (`ER` and `B1`). Its edge is asymmetric: on `Nov 25` and `Dec 02` (flat/slow Post-Expiry days where expensive options couldn't clear fees), dynamic filtering avoided `-₹125k` to `-₹177k` bleed, and on `Dec 04` it captured `+₹83k–₹114k` extra trend upside; conversely, on `Dec 03` Chop (`B1`), looser sub-`0.25%` entries dropped `-₹99k` (`+₹26.0k` vs `+₹125.0k`). Live `<= 7 DTE` expiry-week Greeks still remain untested until `Dec 16`.

---

## 2. Ratchet Discovery: Fixed-Target (`9` Tracks) vs Ratchet/Runner (`14` Tracks) & `SL_ONLY` vs `SL_ONLY_G0`

| Stream & Policy (`CAP250K`) | Pre Delayed (`6d`) | Post Paper / Delayed (`6d`) | `Dec 03` D / `Dec 04` D | **`14`d Delayed (`Paper`)** | `Core-8` 14d D |
|---|---:|---:|---|---:|---:|
| **`B2` `FIXED` (`G0_LINEAR`)** | `+₹1,895k` | `+₹2,073k / +₹1,336k` | `+₹28k / +₹528k` | `+₹3,787,710` (`+₹5.01M`) | **`+₹1,481,973`** |
| `B2` Cycle 2 `REG_SELECTIVE` (`G1`) | `+₹1,883k` | `+₹2,086k / +₹1,277k` | `+₹26k / +₹525k` | `+₹3,710,687` (`+₹4.94M`) | `+₹1,372,476` |
| `B2` `M2 SL_ONLY_G0` (`G0 + ML SL`) | **`+₹1,924k`** | `+₹1,882k / +₹1,105k` | **`+₹42k / +₹560k`** | `+₹3,630,432` (`+₹4.98M`) | `+₹1,428,911` |
| **`B2` `M2 SL_ONLY` (`Delta/Gamma SL`)** | `+₹1,797k` | **`+₹2,282k / +₹1,574k`** | `-₹8k / +₹446k` | **`+₹3,809,671`** (`+₹4.97M`) | `+₹1,426,691` |
| `B2` `SPREAD_SAFE_RATCHET` | `+₹1,894k` | `+₹2,148k / +₹1,459k` | `-₹84k / +₹167k` *(hurt!)* | `+₹3,436,992` (`+₹4.51M`) | `+₹1,261,586` |
| **`B1` `FIXED` (`G0_LINEAR`)** | **`+₹2,371k`** | `+₹1,433k / +₹769k` | `+₹125k / +₹828k` | `+₹4,093,171` (`+₹5.23M`) | `+₹1,418,549` |
| `B1` Cycle 2 `REG_SELECTIVE` (`G1`) | `+₹2,338k` | `+₹1,522k / +₹939k` | `+₹124k / +₹866k` | `+₹4,265,389` (`+₹5.35M`) | `+₹1,470,340` |
| `B1` `M2 SL_ONLY_G0` (`G0 + ML SL`) | `+₹2,293k` | `+₹1,458k / +₹845k` | **`+₹152k / +₹843k`** | `+₹4,132,463` (`+₹5.18M`) | `+₹1,376,447` |
| **`B1` `M2 SL_ONLY` (`Delta/Gamma SL`)** | `+₹2,276k` | **`+₹1,705k / +₹1,160k`** | `+₹133k / +₹740k` | **`+₹4,309,544`** (`+₹5.34M`) | **`+₹1,536,773`** |
| `B1` `SPREAD_SAFE_RATCHET` | `+₹2,184k` | `+₹1,595k / +₹1,207k` | `+₹64k / +₹481k` *(hurt!)* | `+₹3,935,170` (`+₹4.79M`) | `+₹1,453,719` |
| **`A1` `FIXED` (`G0_LINEAR`)** | **`+₹1,872k`** | `+₹1,282k / +₹683k` | `+₹248k / +₹835k` | `+₹3,638,408` (`+₹4.62M`) | `+₹1,286,009` |
| `A1` `M2 SL_ONLY_G0` (`G0 + ML SL`) | `+₹1,814k` | `+₹1,397k / +₹655k` | `+₹267k / +₹808k` | `+₹3,544,095` (`+₹4.70M`) | `+₹1,179,873` |
| **`A1` `M2 SL_ONLY` (`Delta/Gamma SL`)** | `+₹1,814k` | **`+₹1,777k / +₹1,136k`** | **`+₹320k`** / `+₹707k` | **`+₹3,976,941` (`+₹4.98M`)** | **`+₹1,433,522`** |
| `A1` `SPREAD_SAFE_RATCHET` | `+₹1,763k` | `+₹1,725k / +₹1,210k` | `+₹295k / +₹618k` | `+₹3,885,639` (`+₹4.72M`) | `+₹1,379,435` |

### Explicit Track-Group Proof (`9` Fixed-Target vs `14` Ratchet/Runner on `EXP-B1` @ `0.25%` ATR):

| Policy on `B1` (`0.25%` ATR) | **`9` Fixed-Target Tracks** (`14`d / `Chop 5d` / `Trend 5d`) | **`14` Ratchet/Runner Tracks** (`14`d / `Chop 5d` / `Trend 5d` / `Dec 04`) |
|---|---|---|
| **`C2 FIXED` (`G0_LINEAR`)** | `+₹1,556,897` (`+₹231k` / `+₹865k`) | `+₹2,536,274` (`+₹443k` / `+₹1,420k` / `D04: +₹555k`) |
| **`C2 REG_HGBR` (ML everywhere)** | `+₹1,660,663` (**`+₹329k`** / `+₹870k`) | `+₹2,607,522` (`+₹540k` / `+₹1,423k` / `D04: +₹547k`) |
| **`C2 REG_SELECTIVE`** *(Native Ratchets!)* | `+₹1,643,749` (`+₹308k` / `+₹864k`) | **`+₹2,621,641`** (**`+₹516k` / `+₹1,448k`** / `D04: +₹541k`) |
| **`M2 SL_ONLY`** | **`+₹1,734,910`** (**`+₹349k` / `+₹903k`**) | `+₹2,574,634` (`+₹522k` / `+₹1,328k` / `D04: +₹399k` *(cut!)*) |
| **`M2 SPREAD_SAFE_RATCHET`** *(Scaled up)* | `+₹1,503,730` | `+₹2,431,440` (`D04: +₹310k` *(hurt!)*) |
| **`M2 RATCHET_TARGET_OPT`** *(ML ratchet scale)* | `+₹1,508,187` | `+₹2,318,500` (`D04: +₹267k` *(hurt!)*) |

**Exact takeaway**:
1. Regression + Greeks **did** boost Fixed-Target chop days `+42%–51%` (`+₹231k -> +₹329k–+₹349k`) without hurting Trend days.
2. Scaling Ratchet/Runner targets & trailing steps (`SPREAD_SAFE_RATCHET` & `RATCHET_TARGET_OPT`) **failed badly** (`-₹105k to -₹218k` on `B1`, `-₹168k to -₹200k` on `B2`, slashing `Dec 04` trends in half) because delaying breakeven locks (`+5% -> +8%`) and inflating targets (`+25% -> +40%`) turns winners into give-backs.
3. On Ratchet/Runner tracks specifically, leaving native targets/steps intact (**`REG_SELECTIVE`**) won **`+₹2,621,641`** (`B1`) and **`+₹2,394,926`** (`B2`), whereas `M2 SL_ONLY` gained its lead almost entirely on Fixed-Target tracks (`+₹178k`) while clipping `Dec 04` runners (`+₹555k -> +₹399k`).

---

## 3. `Dec 04` Daily Overnight Refit (`fit <= Dec 03` vs `fit <= Dec 02` Frozen)
Testing identical configs on `Dec 04` with `Dec 03` included in regression training vs. frozen `<= Dec 02`:
- **`B2` (`SPREAD_SAFE_RATCHET`)**: `+₹167,403` (`<= Dec 02`) $\to$ **`+₹199,302` (`<= Dec 03`: `+₹31,899` gain!)**
- **`B1` (`SPREAD_SAFE_RATCHET`)**: `+₹480,538` $\to$ `+₹455,057` (`-₹25,481`)
- **`A1` (`SPREAD_SAFE_RATCHET`)**: `+₹618,453` $\to$ `+₹617,184` (`-₹1,269`)
- **`ER_DYN_ATR_TIGHT + SL_ONLY` (`fit <= Dec 03`)**: **`+₹873,532 Paper / +₹808,324 Delayed`** (`Dec 04` alone!).
*(Conclusion: daily overnight refitting behaves smoothly without instability; keeping `fit < d` in `Dec 16` full-cycle tests accurately reflects live trading.)*

---

## 4. Complete `23`-Track `AccuScore` Matrix — `M2_B1_DYN_ATR_TIGHT__SL_ONLY` (`14` Days + `Dec 03–04` Control @ `₹250k`)

`★` denotes members of [`ACCUSCORE_CORE_8`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_precision_timing/config.py#L49-L58).

| Accu# | Raw# | Track | Paper (`14`d) | Delayed (`14`d) | WR% | Grn (`/14`) | Top1% | `Dec 03` D | `Dec 04` D | AccuScore |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `trend_pullback_ATM` | `+₹354,552` | **`+₹305,644`** | `32.9%` | **`14.0`** | `19%` | **`+₹31,233`** | **`+₹61,286`** | `+732.7` |
| 2 | 2 | `trend_pullback_runner_ATM` ★ | `+₹322,889` | `+₹264,446` | `31.3%` | `13.0` | `17%` | `+₹20,234` | `+₹48,158` | `+595.6` |
| 3 | 9 | `structural_convexity_ATM` ★ | `+₹250,418` | `+₹245,815` | **`41.6%`** | `13.0` | `22%` | `+₹9,433` | `+₹33,700` | `+582.3` |
| 4 | 3 | `fast_momentum_ATM` ★ | `+₹295,521` | `+₹227,017` | `30.0%` | `13.0` | `14%` | `+₹15,723` | `+₹30,785` | `+511.7` |
| 5 | 4 | `volatility_expansion_ATM` | `+₹285,649` | `+₹231,419` | `26.1%` | **`14.0`** | **`12%`** | `+₹17,378` | `+₹23,166` | `+504.0` |
| 6 | 8 | `adaptive_regime_ATM` | `+₹251,057` | `+₹211,517` | `33.8%` | `13.0` | `15%` | `-₹4,657` | `+₹29,911` | `+496.3` |
| 7 | 7 | `structural_convexity_runner_ATM` ★ | `+₹255,113` | `+₹224,146` | `30.3%` | `13.0` | `22%` | `+₹4,235` | `+₹12,846` | `+453.9` |
| 8 | 17 | `trend_pullback_OTM` | `+₹210,186` | `+₹178,731` | `32.6%` | `13.0` | `20%` | `+₹7,075` | `+₹40,080` | `+398.5` |
| 9 | 11 | `adaptive_regime_ratchet_runner_ATM` | `+₹247,153` | `+₹198,234` | `28.7%` | `12.0` | `18%` | `-₹13,303` | `+₹41,294` | `+381.1` |
| 10 | 19 | `fast_momentum_OTM` ★ | `+₹208,599` | `+₹175,818` | `29.2%` | `13.0` | `15%` | `+₹12,564` | `+₹28,539` | `+359.0` |
| 11 | 6 | `micro_chandelier_runner_ITM1` | `+₹261,843` | `+₹186,218` | `25.7%` | `12.0` | `22%` | `-₹2,152` | `+₹49,585` | `+357.7` |
| 12 | 5 | `micro_chandelier_ITM1` | `+₹267,767` | `+₹201,595` | `24.8%` | `12.0` | `22%` | `-₹4,803` | `+₹49,572` | `+354.2` |
| 13 | 20 | `trend_pullback_runner_OTM` | `+₹205,690` | `+₹160,258` | `31.6%` | `12.0` | `20%` | `+₹127` | `+₹36,067` | `+347.1` |
| 14 | 10 | `volatility_expansion_ratchet_runner_ATM` ★ | `+₹250,132` | `+₹193,973` | `22.9%` | `13.0` | `14%` | `+₹6,238` | `+₹27,404` | `+337.1` |
| 15 | 14 | `trend_pullback_runner_ITM` | `+₹232,828` | `+₹186,623` | `28.6%` | `12.0` | `25%` | `-₹16,641` | `+₹58,034` | `+331.0` |
| 16 | 12 | `fast_momentum_ITM` | `+₹240,835` | `+₹195,164` | `28.2%` | `12.0` | `17%` | `-₹22,319` | `+₹18,117` | `+325.6` |
| 17 | 16 | `trend_pullback_ITM` | `+₹210,336` | `+₹157,466` | `29.4%` | `13.0` | `25%` | `-₹21,904` | `+₹46,312` | `+322.6` |
| 18 | 15 | `adaptive_regime_ratchet_ATM` | `+₹215,828` | `+₹193,711` | `28.1%` | `12.0` | `17%` | `+₹5,152` | `+₹27,125` | `+321.0` |
| 19 | 13 | `volatility_expansion_ratchet_ATM` | `+₹237,501` | `+₹193,921` | `21.2%` | `13.0` | `15%` | `+₹7,586` | `+₹30,772` | `+285.7` |
| 20 | 21 | `trend_pullback_v2_runner_ITM1` | `+₹196,309` | `+₹124,237` | `28.7%` | `12.0` | `16%` | `-₹18,931` | `+₹20,993` | `+284.4` |
| 21 | 18 | `trend_pullback_v2_ITM1` | `+₹208,607` | `+₹166,725` | `30.8%` | `10.0` | `21%` | `-₹5,764` | `+₹46,410` | `+261.1` |
| 22 | 22 | `opening_thrust_convex_ATM` ★ | `+₹119,814` | `+₹117,445` | **`46.5%`** | `10.0` | `20%` | `-₹7,646` | `+₹27,529` | `+131.4` |
| 23 | 23 | `opening_thrust_convex_runner_ATM` ★ | `+₹95,718` | `+₹91,405` | `37.8%` | `8.0` | `21%` | `-₹12,339` | `+₹13,215` | `+62.1` |

*(Compare zero-ML `M2_B1_DYN_ATR_TIGHT__FIXED_G0`: top AccuScore tracks are `adaptive_regime_ATM` `+669.0`, `volatility_expansion_ratchet_runner_ATM` `+515.4`, `volatility_expansion_ratchet_ATM` `+500.5`, `trend_pullback_runner_ATM` `+496.7`, `trend_pullback_ATM` `+492.9`; `Core-8` Delayed = `+₹1,454,951` across 14d with `Dec 03: +₹20,408` and `Dec 04: +₹274,965`, while all `23/23` tracks stay positive across 14 days!)*

---

## 5. Engine 4.0 Live Spec Test ([`run_engine4_hybrid_check.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_atr_greeks/run_engine4_hybrid_check.py), `192.7s`)

Tested your exact proposed Engine 4.0 hybrid (`Fixed-Target = ML target+SL+timeout`; `Ratchet/Runner = ML SL+timeout + G0_LINEAR optscale ratchets`; `+ 600s Post Stall`) vs pure **Zero-ML** (`G0_LINEAR` ± `600s` Post Stall):

| Engine 4.0 Candidate (`+ DYN_ATR_TIGHT`, `CAP250K`) | `Pre 6d` D | `Post 6d` D | `Dec 03` Chop | `Dec 04` Trend | **`14`d Delayed (`Grn`, `DD%`)** | `Core-8` D |
|---|---:|---:|---:|---:|---:|---:|
| **`ER` \| Zero-ML `Option Scaling` (No Stall)** | **`+₹1,858,470`** | **`+₹915,179`** | **`+₹268,693`** | `+₹918,749` | **`+₹3,961,091` (`14/14`, `0.0%`!)** | **`+₹1,378,508`** |
| `ER` \| Zero-ML `Option Scaling` + `600s` Stall | `+₹1,854,778` | `+₹859,983` | `+₹237,383` | `+₹910,085` | `+₹3,862,230` (`14/14`, `0.0%`) | `+₹1,335,386` |
| `ER` \| Hybrid `G0` + `600s` Stall *(ML)* | `+₹1,786,058` | `+₹879,498` | `+₹206,153` | `+₹903,846` | `+₹3,775,556` (`13/14`, `0.3%`) | `+₹1,311,671` |
| `ER` \| Hybrid `Greeks dp/ask` + `600s` Stall *(ML)* | `+₹1,809,158` | `+₹868,378` | `+₹232,035` | **`+₹954,506`** | `+₹3,864,077` (`13/14`, `0.0%`) | `+₹1,356,243` |
| `B1` \| Zero-ML `Option Scaling` (No Stall) | `+₹2,351,107` | `+₹903,507` | **`+₹25,983`** | `+₹941,654` | `+₹4,222,252` (`12/14`, `0.3%`) | `+₹1,454,951` |
| **`B1` \| Zero-ML `Option Scaling` + `600s` Stall** | **`+₹2,361,519`** | `+₹965,689` | `+₹12,704` | `+₹934,023` | **`+₹4,273,935`** (`12/14`, `0.5%`) | `+₹1,452,309` |
| `B1` \| Hybrid `G0` + `600s` Stall *(ML)* | `+₹2,283,728` | `+₹943,725` | `+₹7,539` | `+₹937,178` | `+₹4,172,170` (`11/14`, `0.8%`) | `+₹1,415,789` |
| **`B1` \| Hybrid `Greeks dp/ask` + `600s` Stall** *(ML)* | `+₹2,343,748` | **`+₹990,915`** | `-₹13,578` | **`+₹1,008,393`** | **`+₹4,329,478`** (`11/14`, `1.3%`) | **`+₹1,471,439`** |

**Plain-English Takeaway**:
- On **`Money-Flow` (`ER`)**, **Zero-ML (`Option Scaling`, no stall)** beat BOTH `600s` Stall AND both ML hybrids (`+₹3,961,091`, `14/14` green, `0.0%` DD!).
- On **`Unlocked Flow` (`B1`)**, translating equity ML predictions through **`Greeks dp/ask`** (`Hybrid Greeks`: `+₹4,329,478`, `Dec 04` > `+₹1M`, `Core-8` `+₹1.47M`) beat `Hybrid G0` (`+₹4.17M`), **yet Zero-ML + `600s` Stall (`+₹4,273,935`, `12/14` grn, `0.5%` DD, `Dec 03` green!) captures `98.7%` of `Hybrid Greeks` with ZERO ML complexity!**
