"""
Unified Scoring Engine 3.1 + Timing, Volume x Price Tandem, VWAP, AVWAP, and Effort-vs-Result evaluators,
plus Near-Miss (FN-A) gate diagnostic inspection.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from core.candles.shm_layout import NUM_BARS
from strategies.momentum.scoring_engine import SymbolMetadata
from scripts.research_scoring_greeks.config import ScoringVariantSpec


@dataclass
class EnrichedSignal:
    """Signal emitted by a scoring stream along with causal signal-time features."""
    exp_id: str
    scoring_mode: str
    symbol: str
    sym_idx: int
    bar_idx: int
    timestamp: float
    direction: str
    archetype: str
    trigger_price: float
    rvol: float
    clv: float
    atr: float
    atr_pct: float
    flag_high: float
    flag_low: float
    pole_high: float
    pole_low: float
    features: Dict[str, float] = field(default_factory=dict)


def build_shared_bar_context(
    candles: np.ndarray,
    bar_pv: np.ndarray,
    bar_vol: np.ndarray,
    bar_buy_vol: np.ndarray,
    bar_sell_vol: np.ndarray,
    idx: int,
    bar_idx: int,
) -> Dict[str, Any]:
    """Compute closed-history Flag candidates, Pure 3-bar baseline, and Pole-AVWAP sums once per (sym, bar)."""
    if bar_idx < 3:
        return {"recent_pole": False, "flag_cands": (), "pure": None}

    # 1. Recent pole in last 5 closed bars (for PURE exclusion parity)
    start_p = max(0, bar_idx - 5)
    raw_b = candles[idx, start_p:bar_idx]
    recent_bars = [b for b in raw_b if b["open"] > 0]
    n_rec = len(recent_bars)
    recent_pole = False
    if n_rec >= 1:
        for length in (3, 2, 1):
            for i in range(n_rec - length + 1):
                sl = recent_bars[i : i + length]
                all_g = all(float(b["close"]) >= float(b["open"]) for b in sl)
                all_r = all(float(b["close"]) <= float(b["open"]) for b in sl)
                if not (all_g or all_r):
                    continue
                low = float(min(b["low"] for b in sl))
                high = float(max(b["high"] for b in sl))
                if low > 0.0 and (high - low) > 0.01 and ((high - low) / low) >= 0.005:
                    if any(float(b["rvol"]) >= 2.0 for b in sl):
                        recent_pole = True
                        break
            if recent_pole:
                break

    # 2. Flag candidates across last 7 closed bars
    lookback = min(7, bar_idx)
    s_idx = bar_idx - lookback
    raw_h = candles[idx, s_idx:bar_idx]
    hist_tuples = [(s_idx + off, b) for off, b in enumerate(raw_h) if b["open"] > 0]
    n_h = len(hist_tuples)
    flag_cands: List[Dict[str, Any]] = []

    if n_h >= 3:
        hist_c = [t[1] for t in hist_tuples]
        hist_b = [t[0] for t in hist_tuples]
        evaluated = set()

        for p_start in range(n_h - 3, -1, -1):
            for pole_len in (3, 2, 1):
                p_end = p_start + pole_len
                if p_end > n_h - 2:
                    continue
                init_p = hist_c[p_start:p_end]
                is_bull = all(float(b["close"]) >= float(b["open"]) for b in init_p)
                is_bear = all(float(b["close"]) <= float(b["open"]) for b in init_p)
                if not (is_bull or is_bear):
                    continue
                i_low = float(min(b["low"] for b in init_p))
                i_high = float(max(b["high"] for b in init_p))
                if i_low <= 0.0 or (i_high - i_low) <= 0.01 or ((i_high - i_low) / i_low) < 0.005:
                    continue

                cur_dir = "BULL" if is_bull else "BEAR"
                cs, ce = p_start, p_end

                while (ce - cs) < 3 and cs > 0:
                    pb = hist_c[cs - 1]
                    if cur_dir == "BULL" and float(pb["close"]) < float(pb["open"]):
                        break
                    if cur_dir == "BEAR" and float(pb["close"]) > float(pb["open"]):
                        break
                    cp = hist_c[cs:ce]
                    c_h = float(max(b["high"] for b in cp)) - float(min(b["low"] for b in cp))
                    c_av = float(np.mean([float(b["volume"]) for b in cp]))
                    tp = hist_c[cs - 1 : ce]
                    t_h = float(max(b["high"] for b in tp)) - float(min(b["low"] for b in tp))
                    t_av = float(np.mean([float(b["volume"]) for b in tp]))
                    if (t_h - c_h) / max(0.01, c_h) < 0.33 or t_av < 0.90 * c_av:
                        break
                    cs -= 1

                while (ce - cs) > 1:
                    cp = hist_c[cs:ce]
                    c_av = float(np.mean([float(b["volume"]) for b in cp]))
                    tp = hist_c[cs : ce - 1]
                    tl = float(min(b["low"] for b in tp))
                    th = float(max(b["high"] for b in tp))
                    if tl <= 0.0 or (th - tl) <= 0.01 or ((th - tl) / tl) < 0.005:
                        break
                    if float(np.mean([float(b["volume"]) for b in tp])) > c_av:
                        ce -= 1
                    else:
                        break

                if (cs, ce) in evaluated:
                    continue
                evaluated.add((cs, ce))

                pole = hist_c[cs:ce]
                contr = hist_c[ce:]
                if len(contr) < 2 or len(contr) > 5:
                    continue
                pole_vol = float(np.mean([float(b["volume"]) for b in pole]))
                contr_vol = float(np.mean([float(b["volume"]) for b in contr]))
                if pole_vol < 2.0 * contr_vol:
                    continue

                pole_start_bar = hist_b[cs]
                pole_end_bar = hist_b[ce - 1]
                pole_low = float(min(b["low"] for b in pole))
                pole_high = float(max(b["high"] for b in pole))
                pole_height = pole_high - pole_low
                if pole_height <= 0.01 or pole_low <= 0.0:
                    continue

                xs = np.arange(len(contr), dtype=np.float64)
                avg_contr_rov = float(np.mean([float(b["volume"]) / 300.0 for b in contr]))
                contr_range = float(max(b["high"] for b in contr)) - float(min(b["low"] for b in contr))
                pole_vol_mult = pole_vol / max(1.0, contr_vol)

                # Closed pole+contraction PV sums for Pole-Anchored AVWAP
                anc_pv = float(np.sum(bar_pv[idx, pole_start_bar:bar_idx]))
                anc_v = float(np.sum(bar_vol[idx, pole_start_bar:bar_idx]))

                if cur_dir == "BULL":
                    c_low = float(min(b["low"] for b in contr))
                    retrace = (pole_high - c_low) / pole_height
                    retrace_ok = retrace <= 0.50 and c_low >= pole_low
                    ys = np.array([float(b["high"]) for b in contr], dtype=np.float64)
                    m, c_val = np.polyfit(xs, ys, 1)
                    proj = float(m * len(contr) + c_val)
                    f_high, f_low = pole_high, c_low
                else:
                    c_high = float(max(b["high"] for b in contr))
                    retrace = (c_high - pole_low) / pole_height
                    retrace_ok = retrace <= 0.50 and c_high <= pole_high
                    ys = np.array([float(b["low"]) for b in contr], dtype=np.float64)
                    m, c_val = np.polyfit(xs, ys, 1)
                    proj = float(m * len(contr) + c_val)
                    f_high, f_low = c_high, pole_low

                flag_cands.append({
                    "dir": cur_dir,
                    "pole_start_bar": pole_start_bar,
                    "pole_end_bar": pole_end_bar,
                    "pole_bars": ce - cs,
                    "contr_bars": len(contr),
                    "pole_high": pole_high,
                    "pole_low": pole_low,
                    "pole_height": pole_height,
                    "pole_height_pct": pole_height / pole_low,
                    "pole_vol_mult": pole_vol_mult,
                    "retrace": retrace,
                    "retrace_ok": retrace_ok,
                    "contr_range": contr_range,
                    "f_high": f_high,
                    "f_low": f_low,
                    "avg_contr_rov": avg_contr_rov,
                    "proj_ols": proj,
                    "anc_pv": anc_pv,
                    "anc_v": anc_v,
                })

    # 3. Pure 3-bar closed history summary
    prev = candles[idx, (bar_idx - 3) : bar_idx]
    pure_ctx = None
    if len(prev) == 3 and not any(b["open"] <= 0 for b in prev):
        c_high = float(max(b["high"] for b in prev))
        c_low = float(min(b["low"] for b in prev))
        avg_thrust = float(sum(abs(float(b["close"]) - float(b["open"])) for b in prev)) / 3.0
        avg_rov = float(sum(b["volume"] / 300.0 for b in prev)) / 3.0
        pure_anc_pv = float(np.sum(bar_pv[idx, (bar_idx - 3) : bar_idx]))
        pure_anc_v = float(np.sum(bar_vol[idx, (bar_idx - 3) : bar_idx]))
        pure_ctx = {
            "c_high": c_high,
            "c_low": c_low,
            "avg_thrust": avg_thrust,
            "avg_rov": avg_rov,
            "anc_pv": pure_anc_pv,
            "anc_v": pure_anc_v,
        }

    return {"recent_pole": recent_pole, "flag_cands": tuple(flag_cands), "pure": pure_ctx}


class StreamEvaluator:
    """Evaluates a single unique ScoringVariantSpec stream with shared per-bar structural context."""

    def __init__(
        self,
        spec: ScoringVariantSpec,
        candles: np.ndarray,
        bar_pv: np.ndarray,
        bar_vol: np.ndarray,
        bar_buy_vol: np.ndarray,
        bar_sell_vol: np.ndarray,
        index_to_symbol: List[str],
        bar_ctx_cache: Dict[Tuple[int, int], Dict[str, Any]],
    ):
        self.spec = spec
        self.candles = candles
        self.bar_pv = bar_pv
        self.bar_vol = bar_vol
        self.bar_buy_vol = bar_buy_vol
        self.bar_sell_vol = bar_sell_vol
        self.index_to_symbol = index_to_symbol
        self.bar_ctx_cache = bar_ctx_cache
        self.quarantine_cooldown_sec = 5.0
        self.meta: Dict[str, SymbolMetadata] = {s: SymbolMetadata() for s in index_to_symbol}
        self.last_alert_ts_by_sym: Dict[str, float] = {}
        self.sym_day_counts: Dict[str, int] = {}
        self.sym_prev_dir: Dict[str, str] = {}

    def _get_bar_ctx(self, idx: int, bar_idx: int) -> Dict[str, Any]:
        key = (idx, bar_idx)
        ctx = self.bar_ctx_cache.get(key)
        if ctx is None:
            ctx = build_shared_bar_context(
                self.candles, self.bar_pv, self.bar_vol, self.bar_buy_vol, self.bar_sell_vol, idx, bar_idx
            )
            self.bar_ctx_cache[key] = ctx
        return ctx

    def evaluate_symbol(
        self,
        idx: int,
        symbol: str,
        bar_idx: int,
        candle: np.void,
        now_ts: float,
        vwap_now: float,
        vwap_slope_pct: float,
        day_high: float,
        day_low: float,
    ) -> Optional[EnrichedSignal]:
        if bar_idx < 3:
            return None
        m = self.meta[symbol]
        c_ts = float(candle["timestamp"])
        if c_ts == 0.0 or c_ts == m.last_evaluated_ts:
            return None
        if m.status is not None and m.status_bar_idx == bar_idx:
            return None

        elapsed_bar = max(0.0, now_ts - c_ts)
        if self.spec.elapsed_min_sec > 0.0 and elapsed_bar < self.spec.elapsed_min_sec:
            return None

        mode = self.spec.scoring_mode
        rvol = float(candle["rvol"])
        if rvol < self.spec.min_rvol:
            return None

        open_p = float(candle["open"])
        close_p = float(candle["close"])
        high_p = float(candle["high"])
        low_p = float(candle["low"])
        if open_p <= 0.0 or close_p <= 0.0:
            return None

        raw_atr = float(candle["atr"])
        atr = raw_atr if raw_atr > 0.0 else max(1.0, high_p - low_p)
        atr_pct = atr / close_p
        rng = max(0.01, high_p - low_p)
        curr_vol = float(candle["volume"])
        curr_rov = curr_vol / max(1.0, elapsed_bar)
        clv_bull = (close_p - low_p) / rng
        clv_bear = (high_p - close_p) / rng

        bctx = self._get_bar_ctx(idx, bar_idx)
        buy_v = float(self.bar_buy_vol[idx, bar_idx])
        sell_v = float(self.bar_sell_vol[idx, bar_idx])
        tot_flow_v = max(1.0, buy_v + sell_v)
        buy_share = buy_v / tot_flow_v
        sell_share = sell_v / tot_flow_v
        cur_bar_pv = float(self.bar_pv[idx, bar_idx])
        cur_bar_v = float(self.bar_vol[idx, bar_idx])

        vwap_dist_atr = ((close_p - vwap_now) / atr) if (vwap_now > 0.0 and atr > 0.0) else 0.0
        day_rng = max(0.01, day_high - day_low)
        day_pos = (close_p - day_low) / day_rng

        sec_d = (int(now_ts) + 19800) % 86400
        mins_from_open = max(0.0, (sec_d - 33300) / 60.0)

        # ---- 1. Flag Checks ----
        flag_sig: Optional[EnrichedSignal] = None
        for fc in bctx["flag_cands"]:
            m.record_pole(fc["pole_end_bar"])
            if not fc["retrace_ok"]:
                continue

            cur_dir = fc["dir"]
            rov_ratio = curr_rov / max(1e-6, fc["avg_contr_rov"])
            pole_h = fc["pole_high"]
            pole_l = fc["pole_low"]
            pole_ht = fc["pole_height"]
            proj = fc["proj_ols"]

            if cur_dir == "BULL":
                clv_dir = clv_bull
                if self.spec.flag_buf_pct > 0.0:
                    req_trig = max(proj, pole_h - self.spec.flag_buf_pct * pole_ht)
                else:
                    req_trig = proj
                if mode == "avwap_flag":
                    avwap = (fc["anc_pv"] + cur_bar_pv) / max(1.0, fc["anc_v"] + cur_bar_v)
                    req_trig = max(avwap, pole_h - self.spec.flag_buf_pct * pole_ht)
                price_ok = close_p >= req_trig
            else:
                clv_dir = clv_bear
                if self.spec.flag_buf_pct > 0.0:
                    req_trig = min(proj, pole_l + self.spec.flag_buf_pct * pole_ht)
                else:
                    req_trig = proj
                if mode == "avwap_flag":
                    avwap = (fc["anc_pv"] + cur_bar_pv) / max(1.0, fc["anc_v"] + cur_bar_v)
                    req_trig = min(avwap, pole_l + self.spec.flag_buf_pct * pole_ht)
                price_ok = close_p <= req_trig

            if not price_ok:
                continue

            passed = False
            tandem_score = min(5.0, max(0.0, rvol)) * min(5.0, max(0.0, rov_ratio))
            body_atr = abs(close_p - open_p) / max(0.01, atr)
            eff_score = 0.0

            if mode in ("e10", "h0", "flag_early", "data_tuned", "avwap_flag"):
                passed = (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv)
            elif mode == "tandem_prod":
                # Joint Volume x Price Impulse Score: allows strong volume burst to compensate moderate CLV/thrust
                s_imp = float(np.sqrt(min(6.0, rvol) * min(6.0, rov_ratio))) * max(0.20, body_atr) * (0.5 + clv_dir)
                eff_score = s_imp
                passed = (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv) and (s_imp >= 2.20)
            elif mode == "vwap_align":
                # Directional VWAP alignment + mild non-exhaustion band [0.15, 3.5] ATR + VWAP slope parity
                vwap_ok = (
                    (0.15 <= vwap_dist_atr <= 3.50 and vwap_slope_pct >= -0.0002)
                    if cur_dir == "BULL"
                    else (-3.50 <= vwap_dist_atr <= -0.15 and vwap_slope_pct <= 0.0002)
                )
                passed = vwap_ok and (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv)
            elif mode == "effort_res":
                flow_share = buy_share if cur_dir == "BULL" else sell_share
                eff_res = flow_share * rvol * max(0.15, body_atr)
                eff_score = eff_res
                passed = (flow_share >= 0.58) and (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv) and (eff_res >= 1.10)

            if not passed:
                continue

            arch = "FLAG_BULL_BREAKOUT" if cur_dir == "BULL" else "FLAG_BEAR_BREAKDOWN"
            seq = self.sym_day_counts.get(symbol, 0) + 1
            prev_d = self.sym_prev_dir.get(symbol)
            is_flip = 1.0 if (prev_d is not None and prev_d != cur_dir) else 0.0
            avwap_val = (fc["anc_pv"] + cur_bar_pv) / max(1.0, fc["anc_v"] + cur_bar_v)
            flag_sig = EnrichedSignal(
                exp_id=self.spec.exp_id,
                scoring_mode=mode,
                symbol=symbol,
                sym_idx=idx,
                bar_idx=bar_idx,
                timestamp=now_ts,
                direction=cur_dir,
                archetype=arch,
                trigger_price=close_p,
                rvol=rvol,
                clv=clv_dir,
                atr=atr,
                atr_pct=atr_pct,
                flag_high=fc["f_high"],
                flag_low=fc["f_low"],
                pole_high=pole_h,
                pole_low=pole_l,
                features={
                    "is_flag": 1.0,
                    "spot_price": close_p,
                    "mins_from_open": mins_from_open,
                    "atr_pct": atr_pct,
                    "rvol": rvol,
                    "rov_ratio": rov_ratio,
                    "clv": clv_dir,
                    "bar_open": open_p,
                    "bar_body_pct": abs(close_p - open_p) / open_p,
                    "open_to_trigger_pct": ((close_p - open_p) / open_p) if cur_dir == "BULL" else ((open_p - close_p) / open_p),
                    "vwap": vwap_now,
                    "vwap_dist_atr": vwap_dist_atr if cur_dir == "BULL" else -vwap_dist_atr,
                    "vwap_slope_dir": vwap_slope_pct if cur_dir == "BULL" else -vwap_slope_pct,
                    "avwap_dist_atr": ((close_p - avwap_val) / atr) if cur_dir == "BULL" else ((avwap_val - close_p) / atr),
                    "day_pos": day_pos if cur_dir == "BULL" else (1.0 - day_pos),
                    "seq": float(seq),
                    "is_flip": is_flip,
                    "elapsed_sec": elapsed_bar,
                    "pole_height_pct": fc["pole_height_pct"],
                    "pole_bars": float(fc["pole_bars"]),
                    "pole_vol_mult": fc["pole_vol_mult"],
                    "contr_bars": float(fc["contr_bars"]),
                    "contr_retrace_pct": fc["retrace"],
                    "contr_range_atr": fc["contr_range"] / atr,
                    "flow_share": buy_share if cur_dir == "BULL" else sell_share,
                    "effort_score": eff_score if eff_score > 0.0 else tandem_score,
                },
            )
            break

        if flag_sig is not None:
            m.status = flag_sig.archetype
            m.status_bar_idx = bar_idx
            m.last_evaluated_ts = c_ts
            m.record_breakout(bar_idx)
            last_t = self.last_alert_ts_by_sym.get(symbol, 0.0)
            if (now_ts - last_t) >= self.quarantine_cooldown_sec:
                self.last_alert_ts_by_sym[symbol] = now_ts
                self.sym_day_counts[symbol] = self.sym_day_counts.get(symbol, 0) + 1
                self.sym_prev_dir[symbol] = flag_sig.direction
                return flag_sig
            return None

        # ---- 2. Recent-pole / breakout suppression before PURE check ----
        if m.has_breakout_in_last_n_bars(3, bar_idx) or m.has_pole_in_last_n_bars(5, bar_idx) or bctx["recent_pole"]:
            m.last_evaluated_ts = c_ts
            return None

        # For flag_early mode, PURE stays aligned with E10 thresholds (15s, clv>=0.75, rvol>=2.0, rov>=2.0)
        if mode == "flag_early":
            if elapsed_bar < 15.0 or rvol < 2.0:
                return None

        pure_ctx = bctx["pure"]
        if pure_ctx is None:
            return None

        c_high = pure_ctx["c_high"]
        c_low = pure_ctx["c_low"]
        avg_thrust = pure_ctx["avg_thrust"]
        avg_rov = pure_ctx["avg_rov"]
        rov_ratio = curr_rov / max(1e-6, avg_rov)
        baseline_thrust = max(avg_thrust, 0.35 * atr)
        exp_thresh = self.spec.pure_3bar_exp

        # Determine directional candidate
        bull_cand = close_p > c_high
        bear_cand = close_p < c_low
        if not (bull_cand or bear_cand):
            return None
        cur_dir = "BULL" if bull_cand else "BEAR"
        clv_dir = clv_bull if cur_dir == "BULL" else clv_bear
        thrust_val = (close_p - open_p) if cur_dir == "BULL" else (open_p - close_p)
        exp_pct = ((close_p - c_low) / c_low) if (cur_dir == "BULL" and c_low > 0) else (((c_high - close_p) / c_high) if (c_high > 0) else 0.0)
        if exp_thresh > 0.0 and exp_pct < exp_thresh:
            return None

        pure_passed = False
        eff_score = 0.0
        body_atr = max(0.0, thrust_val) / max(0.01, atr)
        thrust_mult = thrust_val / max(0.01, baseline_thrust)

        if mode in ("e10", "h0", "data_tuned"):
            pure_passed = (thrust_mult >= 2.0) and (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv)
        elif mode == "flag_early":
            pure_passed = (thrust_mult >= 2.0) and (rov_ratio >= 2.0) and (clv_dir >= 0.75)
        elif mode == "tandem_prod":
            s_imp = float(np.sqrt(min(6.0, rvol) * min(6.0, rov_ratio))) * max(0.0, body_atr) * (0.5 + clv_dir)
            eff_score = s_imp
            pure_passed = (thrust_val > 0.0) and (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv) and (s_imp >= 2.60)
        elif mode == "vwap_align":
            vwap_ok = (
                (0.15 <= vwap_dist_atr <= 3.50 and vwap_slope_pct >= -0.0002)
                if cur_dir == "BULL"
                else (-3.50 <= vwap_dist_atr <= -0.15 and vwap_slope_pct <= 0.0002)
            )
            pure_passed = vwap_ok and (thrust_mult >= 1.65) and (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv)
        elif mode == "avwap_flag":
            avwap3 = (pure_ctx["anc_pv"] + cur_bar_pv) / max(1.0, pure_ctx["anc_v"] + cur_bar_v)
            avwap_sep = ((close_p - avwap3) / atr) if cur_dir == "BULL" else ((avwap3 - close_p) / atr)
            pure_passed = (avwap_sep >= 0.45) and (thrust_mult >= 1.60) and (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv)
        elif mode == "effort_res":
            flow_share = buy_share if cur_dir == "BULL" else sell_share
            eff_res = flow_share * rvol * max(0.0, body_atr)
            eff_score = eff_res
            pure_passed = (flow_share >= 0.60) and (thrust_mult >= 1.50) and (rov_ratio >= self.spec.min_rov_mult) and (clv_dir >= self.spec.min_clv) and (eff_res >= 1.25)

        if not pure_passed:
            return None

        arch = "PURE_BULL_BREAKOUT" if cur_dir == "BULL" else "PURE_BEAR_BREAKDOWN"
        seq = self.sym_day_counts.get(symbol, 0) + 1
        prev_d = self.sym_prev_dir.get(symbol)
        is_flip = 1.0 if (prev_d is not None and prev_d != cur_dir) else 0.0
        avwap3_val = (pure_ctx["anc_pv"] + cur_bar_pv) / max(1.0, pure_ctx["anc_v"] + cur_bar_v)

        m.status = arch
        m.status_bar_idx = bar_idx
        m.last_evaluated_ts = c_ts
        m.record_breakout(bar_idx)
        last_t = self.last_alert_ts_by_sym.get(symbol, 0.0)
        if (now_ts - last_t) >= self.quarantine_cooldown_sec:
            self.last_alert_ts_by_sym[symbol] = now_ts
            self.sym_day_counts[symbol] = seq
            self.sym_prev_dir[symbol] = cur_dir
            return EnrichedSignal(
                exp_id=self.spec.exp_id,
                scoring_mode=mode,
                symbol=symbol,
                sym_idx=idx,
                bar_idx=bar_idx,
                timestamp=now_ts,
                direction=cur_dir,
                archetype=arch,
                trigger_price=close_p,
                rvol=rvol,
                clv=clv_dir,
                atr=atr,
                atr_pct=atr_pct,
                flag_high=c_high,
                flag_low=c_low,
                pole_high=c_high,
                pole_low=c_low,
                features={
                    "is_flag": 0.0,
                    "spot_price": close_p,
                    "mins_from_open": mins_from_open,
                    "atr_pct": atr_pct,
                    "rvol": rvol,
                    "rov_ratio": rov_ratio,
                    "clv": clv_dir,
                    "bar_open": open_p,
                    "bar_body_pct": abs(close_p - open_p) / open_p,
                    "open_to_trigger_pct": ((close_p - open_p) / open_p) if cur_dir == "BULL" else ((open_p - close_p) / open_p),
                    "vwap": vwap_now,
                    "vwap_dist_atr": vwap_dist_atr if cur_dir == "BULL" else -vwap_dist_atr,
                    "vwap_slope_dir": vwap_slope_pct if cur_dir == "BULL" else -vwap_slope_pct,
                    "avwap_dist_atr": ((close_p - avwap3_val) / atr) if cur_dir == "BULL" else ((avwap3_val - close_p) / atr),
                    "day_pos": day_pos if cur_dir == "BULL" else (1.0 - day_pos),
                    "seq": float(seq),
                    "is_flip": is_flip,
                    "elapsed_sec": elapsed_bar,
                    "pole_height_pct": exp_pct,
                    "pole_bars": 0.0,
                    "pole_vol_mult": thrust_mult,
                    "contr_bars": 0.0,
                    "contr_retrace_pct": 0.0,
                    "contr_range_atr": 0.0,
                    "flow_share": buy_share if cur_dir == "BULL" else sell_share,
                    "effort_score": eff_score if eff_score > 0.0 else thrust_mult,
                },
            )
        return None
