"""
New Signal Evaluators for Track B (Pole-Unlock, Hybrid Tandem+Flow, 2-Bar Sub-Ignition)
and Track C (ORB Coil, Midday VWAP Exhaustion Fade), plus Cycle-1 Baseline evaluators
reused on blind Dec 03-04 replay.
"""
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from core.candles.shm_layout import NUM_BARS
from strategies.momentum.scoring_engine import SymbolMetadata
from scripts.research_scoring_greeks.scoring_streams import (
    EnrichedSignal,
    StreamEvaluator,
    build_shared_bar_context,
)
from scripts.research_scoring_greeks.config import ScoringVariantSpec


class PrecisionStreamEvaluator:
    """Evaluates Track B & Track C signal modes sharing the same causal SHM/VWAP/flow arrays."""

    def __init__(
        self,
        stream_key: str,
        candles: np.ndarray,
        bar_pv: np.ndarray,
        bar_vol: np.ndarray,
        bar_buy_vol: np.ndarray,
        bar_sell_vol: np.ndarray,
        index_to_symbol: List[str],
        bar_ctx_cache: Dict[Tuple[int, int], Dict[str, Any]],
    ):
        self.stream_key = stream_key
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
        self.or_cache: Dict[int, Tuple[float, float]] = {}  # sym_idx -> (or_high, or_low)
        self.orb_fired_dir: Dict[Tuple[str, str], bool] = {}

    def _get_bar_ctx(self, idx: int, bar_idx: int) -> Dict[str, Any]:
        key = (idx, bar_idx)
        ctx = self.bar_ctx_cache.get(key)
        if ctx is None:
            ctx = build_shared_bar_context(
                self.candles, self.bar_pv, self.bar_vol, self.bar_buy_vol, self.bar_sell_vol, idx, bar_idx
            )
            self.bar_ctx_cache[key] = ctx
        return ctx

    def _emit(
        self,
        idx: int,
        symbol: str,
        bar_idx: int,
        now_ts: float,
        direction: str,
        archetype: str,
        close_p: float,
        rvol: float,
        clv_dir: float,
        atr: float,
        atr_pct: float,
        f_high: float,
        f_low: float,
        pole_h: float,
        pole_l: float,
        feats: Dict[str, float],
    ) -> Optional[EnrichedSignal]:
        m = self.meta[symbol]
        m.status = archetype
        m.status_bar_idx = bar_idx
        m.record_breakout(bar_idx)
        last_t = self.last_alert_ts_by_sym.get(symbol, 0.0)
        cooldown = 900.0 if self.stream_key == "midday_vwap_fade" else self.quarantine_cooldown_sec
        if (now_ts - last_t) < cooldown:
            return None
        self.last_alert_ts_by_sym[symbol] = now_ts
        self.sym_day_counts[symbol] = self.sym_day_counts.get(symbol, 0) + 1
        self.sym_prev_dir[symbol] = direction
        return EnrichedSignal(
            exp_id=self.stream_key,
            scoring_mode=self.stream_key,
            symbol=symbol,
            sym_idx=idx,
            bar_idx=bar_idx,
            timestamp=now_ts,
            direction=direction,
            archetype=archetype,
            trigger_price=close_p,
            rvol=rvol,
            clv=clv_dir,
            atr=atr,
            atr_pct=atr_pct,
            flag_high=f_high,
            flag_low=f_low,
            pole_high=pole_h,
            pole_low=pole_l,
            features=feats,
        )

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
        sk = self.stream_key
        if sk == "orb_coil_open" and (bar_idx < 4 or bar_idx >= 15):
            return None
        m = self.meta[symbol]
        c_ts = float(candle["timestamp"])
        if c_ts == 0.0 or c_ts == m.last_evaluated_ts:
            return None
        if m.status is not None and m.status_bar_idx == bar_idx:
            return None

        elapsed_bar = max(0.0, now_ts - c_ts)
        if elapsed_bar < 10.0:
            return None
        rvol = float(candle["rvol"])
        if rvol < 2.0:
            return None
        if sk == "midday_vwap_fade":
            sec_d_chk = (int(now_ts) + 19800) % 86400
            if sec_d_chk < 41400 or sec_d_chk > 48600 or rvol < 2.5 or elapsed_bar < 20.0:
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

        buy_v = float(self.bar_buy_vol[idx, bar_idx])
        sell_v = float(self.bar_sell_vol[idx, bar_idx])
        tot_flow_v = max(1.0, buy_v + sell_v)
        buy_share = buy_v / tot_flow_v
        sell_share = sell_v / tot_flow_v

        vwap_dist_atr = ((close_p - vwap_now) / atr) if (vwap_now > 0.0 and atr > 0.0) else 0.0
        day_rng = max(0.01, day_high - day_low)
        day_pos_bull = (close_p - day_low) / day_rng
        day_pos_bear = (day_high - close_p) / day_rng

        sec_d = (int(now_ts) + 19800) % 86400
        mins_from_open = max(0.0, (sec_d - 33300) / 60.0)
        seq = self.sym_day_counts.get(symbol, 0) + 1
        prev_d = self.sym_prev_dir.get(symbol)
        body_atr = abs(close_p - open_p) / max(0.01, atr)
        sk = self.stream_key

        def _base_feats(cur_dir: str, is_fl: float, rov_r: float, eff_s: float, p_h_pct: float = 0.0,
                        p_bars: float = 0.0, p_vm: float = 0.0, c_bars: float = 0.0, c_ret: float = 0.0,
                        c_rng_atr: float = 0.0, avwap_d: float = 0.0) -> Dict[str, float]:
            return {
                "is_flag": is_fl,
                "spot_price": close_p,
                "mins_from_open": mins_from_open,
                "atr_pct": atr_pct,
                "rvol": rvol,
                "rov_ratio": rov_r,
                "clv": clv_bull if cur_dir == "BULL" else clv_bear,
                "bar_open": open_p,
                "bar_body_pct": abs(close_p - open_p) / open_p,
                "open_to_trigger_pct": ((close_p - open_p) / open_p) if cur_dir == "BULL" else ((open_p - close_p) / open_p),
                "vwap": vwap_now,
                "vwap_dist_atr": vwap_dist_atr if cur_dir == "BULL" else -vwap_dist_atr,
                "vwap_slope_dir": vwap_slope_pct if cur_dir == "BULL" else -vwap_slope_pct,
                "avwap_dist_atr": avwap_d,
                "day_pos": day_pos_bull if cur_dir == "BULL" else day_pos_bear,
                "seq": float(seq),
                "is_flip": 1.0 if (prev_d is not None and prev_d != cur_dir) else 0.0,
                "elapsed_sec": elapsed_bar,
                "pole_height_pct": p_h_pct,
                "pole_bars": p_bars,
                "pole_vol_mult": p_vm,
                "contr_bars": c_bars,
                "contr_retrace_pct": c_ret,
                "contr_range_atr": c_rng_atr,
                "flow_share": buy_share if cur_dir == "BULL" else sell_share,
                "effort_score": eff_s,
            }

        # =====================================================================
        # TRACK C1: ORB COMPRESSION COIL (09:35-10:30 IST, bars 4..15)
        # =====================================================================
        if sk == "orb_coil_open":
            if bar_idx < 4 or bar_idx >= 15 or elapsed_bar < 10.0 or rvol < 2.0 or atr_pct < 0.0022:
                return None
            if idx not in self.or_cache:
                or_bars = self.candles[idx, 0:4]
                if any(b["open"] <= 0 for b in or_bars):
                    return None
                oh = float(max(b["high"] for b in or_bars))
                ol = float(min(b["low"] for b in or_bars))
                if (oh - ol) <= 0.01 or (oh - ol) > 3.0 * atr:
                    self.or_cache[idx] = (-1.0, -1.0)
                else:
                    self.or_cache[idx] = (oh, ol)
            oh, ol = self.or_cache[idx]
            if oh <= 0.0:
                return None
            if close_p > oh:
                cur_dir = "BULL"
                clv_dir = clv_bull
                fl_s = buy_share
            elif close_p < ol:
                cur_dir = "BEAR"
                clv_dir = clv_bear
                fl_s = sell_share
            else:
                return None
            if self.orb_fired_dir.get((symbol, cur_dir)) or fl_s < 0.60 or clv_dir < 0.60:
                return None
            self.orb_fired_dir[(symbol, cur_dir)] = True
            avg_rov = float(np.mean([float(b["volume"]) / 300.0 for b in self.candles[idx, 0:4]]))
            rov_r = curr_rov / max(1e-6, avg_rov)
            feats = _base_feats(cur_dir, 0.0, rov_r, fl_s * rvol * body_atr, p_h_pct=(oh - ol) / ol)
            arch = "ORB_COIL_BULL" if cur_dir == "BULL" else "ORB_COIL_BEAR"
            sig = self._emit(idx, symbol, bar_idx, now_ts, cur_dir, arch, close_p, rvol, clv_dir, atr, atr_pct, oh, ol, oh, ol, feats)
            if sig:
                m.last_evaluated_ts = c_ts
            return sig

        # =====================================================================
        # TRACK C2: MIDDAY VWAP EXHAUSTION FADE (11:30-13:30 IST, mins 135..255)
        # =====================================================================
        if sk == "midday_vwap_fade":
            if mins_from_open < 135.0 or mins_from_open > 255.0 or elapsed_bar < 20.0:
                return None
            if rvol < 2.5 or atr_pct < 0.0022 or vwap_now <= 0.0:
                return None
            # Climactic upward stretch closing near low (bearish exhaustion fade -> BEAR)
            if vwap_dist_atr >= 2.5 and clv_bull <= 0.35 and (high_p - close_p) >= 0.60 * rng:
                cur_dir = "BEAR"
                clv_dir = clv_bear
                fl_s = sell_share
            # Climactic downward stretch closing near high (bullish capitulation reclaim -> BULL)
            elif vwap_dist_atr <= -2.5 and clv_bear <= 0.35 and (close_p - low_p) >= 0.60 * rng:
                cur_dir = "BULL"
                clv_dir = clv_bull
                fl_s = buy_share
            else:
                return None
            feats = _base_feats(cur_dir, 0.0, rvol, abs(vwap_dist_atr) * rvol, p_h_pct=rng / close_p)
            arch = "MIDDAY_VWAP_FADE_BULL" if cur_dir == "BULL" else "MIDDAY_VWAP_FADE_BEAR"
            sig = self._emit(idx, symbol, bar_idx, now_ts, cur_dir, arch, close_p, rvol, clv_dir, atr, atr_pct, high_p, low_p, high_p, low_p, feats)
            if sig:
                m.last_evaluated_ts = c_ts
            return sig

        # =====================================================================
        # TRACK B STREAMS: pole_unlock / hybrid / subbar_ignition
        # =====================================================================
        bctx = self._get_bar_ctx(idx, bar_idx)
        cur_bar_pv = float(self.bar_pv[idx, bar_idx])
        cur_bar_v = float(self.bar_vol[idx, bar_idx])

        min_el = 10.0 if sk == "hybrid_tp_er_25_25" else 15.0
        if elapsed_bar < min_el or rvol < 2.5 or atr_pct < 0.0025:
            return None
        if sk == "subbar_ignition_dp88" and (rvol < 2.8 or atr_pct < 0.0028):
            return None

        # 1. Check Flag Candidates (shared high-precision gates)
        for fc in bctx["flag_cands"]:
            m.record_pole(fc["pole_end_bar"])
            if not fc["retrace_ok"]:
                continue
            cur_dir = fc["dir"]
            dp = day_pos_bull if cur_dir == "BULL" else day_pos_bear
            if sk == "pole_unlock_er_25_25_dp80" and dp < 0.80:
                continue
            if sk == "subbar_ignition_dp88" and dp < 0.88:
                continue
            rov_r = curr_rov / max(1e-6, fc["avg_contr_rov"])
            pole_h, pole_l, pole_ht, proj = fc["pole_high"], fc["pole_low"], fc["pole_height"], fc["proj_ols"]
            if cur_dir == "BULL":
                clv_dir = clv_bull
                price_ok = close_p >= max(proj, pole_h - 0.25 * pole_ht)
                fl_s = buy_share
            else:
                clv_dir = clv_bear
                price_ok = close_p <= min(proj, pole_l + 0.25 * pole_ht)
                fl_s = sell_share
            if not price_ok:
                continue

            eff_res = fl_s * rvol * max(0.15, body_atr)
            s_imp = float(np.sqrt(min(6.0, rvol) * min(6.0, rov_r))) * max(0.20, body_atr) * (0.5 + clv_dir)

            ok = False
            if sk in ("pole_unlock_er_25_25", "pole_unlock_er_25_25_dp80"):
                ok = (fl_s >= 0.58) and (rov_r >= 1.5) and (clv_dir >= 0.55) and (eff_res >= 1.10)
            elif sk == "hybrid_tp_er_25_25":
                ok = (fl_s >= 0.58) and (rov_r >= 1.2) and (clv_dir >= 0.52) and (s_imp >= 2.20)
            elif sk == "subbar_ignition_dp88":
                ok = (fl_s >= 0.62) and (rov_r >= 1.5) and (clv_dir >= 0.60) and (eff_res >= 1.35)

            if ok:
                avwap_v = (fc["anc_pv"] + cur_bar_pv) / max(1.0, fc["anc_v"] + cur_bar_v)
                avd = ((close_p - avwap_v) / atr) if cur_dir == "BULL" else ((avwap_v - close_p) / atr)
                feats = _base_feats(
                    cur_dir, 1.0, rov_r, s_imp if sk == "hybrid_tp_er_25_25" else eff_res,
                    p_h_pct=fc["pole_height_pct"], p_bars=float(fc["pole_bars"]),
                    p_vm=fc["pole_vol_mult"], c_bars=float(fc["contr_bars"]),
                    c_ret=fc["retrace"], c_rng_atr=fc["contr_range"] / atr, avwap_d=avd,
                )
                arch = "FLAG_BULL_BREAKOUT" if cur_dir == "BULL" else "FLAG_BEAR_BREAKDOWN"
                sig = self._emit(idx, symbol, bar_idx, now_ts, cur_dir, arch, close_p, rvol, clv_dir, atr, atr_pct, fc["f_high"], fc["f_low"], pole_h, pole_l, feats)
                if sig:
                    m.last_evaluated_ts = c_ts
                return sig

        # 2. Pure / Unlock Check
        recent_blocked = m.has_breakout_in_last_n_bars(3, bar_idx) or m.has_pole_in_last_n_bars(5, bar_idx) or bctx["recent_pole"]

        if sk == "subbar_ignition_dp88":
            # Fast 2-bar high/low breakout near extremes without waiting for 3-bar trailing expansion
            if m.has_breakout_in_last_n_bars(2, bar_idx):
                m.last_evaluated_ts = c_ts
                return None
            prev2 = self.candles[idx, max(0, bar_idx - 2) : bar_idx]
            if len(prev2) < 2 or any(b["open"] <= 0 for b in prev2):
                return None
            c_h = float(max(b["high"] for b in prev2))
            c_l = float(min(b["low"] for b in prev2))
            avg_th = float(sum(abs(float(b["close"]) - float(b["open"])) for b in prev2)) / 2.0
            avg_rov = float(sum(b["volume"] / 300.0 for b in prev2)) / 2.0
            avwap3_pv = float(np.sum(self.bar_pv[idx, max(0, bar_idx - 2) : bar_idx]))
            avwap3_v = float(np.sum(self.bar_vol[idx, max(0, bar_idx - 2) : bar_idx]))
            exp_req = 0.0035
        else:
            pure_ctx = bctx["pure"]
            if pure_ctx is None:
                return None
            c_h = pure_ctx["c_high"]
            c_l = pure_ctx["c_low"]
            avg_th = pure_ctx["avg_thrust"]
            avg_rov = pure_ctx["avg_rov"]
            avwap3_pv = pure_ctx["anc_pv"]
            avwap3_v = pure_ctx["anc_v"]
            exp_req = 0.0025 if sk == "hybrid_tp_er_25_25" else 0.0040

        if close_p > c_h:
            cur_dir = "BULL"
            clv_dir = clv_bull
            fl_s = buy_share
            dp = day_pos_bull
        elif close_p < c_l:
            cur_dir = "BEAR"
            clv_dir = clv_bear
            fl_s = sell_share
            dp = day_pos_bear
        else:
            return None

        # Recent-pole lock suppression: bypassed ONLY in EXP-B1 & EXP-B3 when high flow confirms!
        if recent_blocked:
            if sk in ("pole_unlock_er_25_25", "pole_unlock_er_25_25_dp80"):
                # Don't refire on same/immediate next bar
                if m.has_breakout_in_last_n_bars(1, bar_idx):
                    m.last_evaluated_ts = c_ts
                    return None
                # Unlock threshold
                eff_res = fl_s * rvol * max(0.0, body_atr)
                if not (fl_s >= 0.62 and clv_dir >= 0.60 and eff_res >= 1.50):
                    m.last_evaluated_ts = c_ts
                    return None
            elif sk == "subbar_ignition_dp88":
                pass  # checked breakout in 2 bars above
            else:
                m.last_evaluated_ts = c_ts
                return None

        if sk == "pole_unlock_er_25_25_dp80" and dp < 0.80:
            return None
        if sk == "subbar_ignition_dp88" and dp < 0.88:
            return None

        rov_r = curr_rov / max(1e-6, avg_rov)
        thrust_v = (close_p - open_p) if cur_dir == "BULL" else (open_p - close_p)
        exp_pct = ((close_p - c_l) / c_l) if (cur_dir == "BULL" and c_l > 0) else (((c_h - close_p) / c_h) if c_h > 0 else 0.0)
        if exp_pct < exp_req or thrust_v <= 0.0:
            return None

        baseline_th = max(avg_th, 0.35 * atr)
        th_mult = thrust_v / max(0.01, baseline_th)
        eff_res = fl_s * rvol * max(0.0, body_atr)
        s_imp = float(np.sqrt(min(6.0, rvol) * min(6.0, rov_r))) * max(0.0, body_atr) * (0.5 + clv_dir)

        pure_ok = False
        if sk in ("pole_unlock_er_25_25", "pole_unlock_er_25_25_dp80"):
            pure_ok = (fl_s >= 0.60) and (th_mult >= 1.50) and (rov_r >= 1.5) and (clv_dir >= 0.55) and (eff_res >= 1.25)
        elif sk == "hybrid_tp_er_25_25":
            pure_ok = (fl_s >= 0.58) and (rov_r >= 1.2) and (clv_dir >= 0.52) and (s_imp >= 2.50)
        elif sk == "subbar_ignition_dp88":
            pure_ok = (fl_s >= 0.63) and (th_mult >= 1.50) and (rov_r >= 1.5) and (clv_dir >= 0.60) and (eff_res >= 1.40)

        if not pure_ok:
            return None

        avwap_v = (avwap3_pv + cur_bar_pv) / max(1.0, avwap3_v + cur_bar_v)
        avd = ((close_p - avwap_v) / atr) if cur_dir == "BULL" else ((avwap_v - close_p) / atr)
        feats = _base_feats(
            cur_dir, 0.0, rov_r, s_imp if sk == "hybrid_tp_er_25_25" else eff_res,
            p_h_pct=exp_pct, p_vm=th_mult, avwap_d=avd,
        )
        arch = "PURE_BULL_BREAKOUT" if cur_dir == "BULL" else "PURE_BEAR_BREAKDOWN"
        sig = self._emit(idx, symbol, bar_idx, now_ts, cur_dir, arch, close_p, rvol, clv_dir, atr, atr_pct, c_h, c_l, c_h, c_l, feats)
        if sig:
            m.last_evaluated_ts = c_ts
        return sig


def get_blind_baseline_stream_specs() -> List[ScoringVariantSpec]:
    """Cycle 1 core specs needed to generate E10, Effort_Res, Tandem_Prod signals on Dec 03-04."""
    return [
        ScoringVariantSpec(
            exp_id="P1_BASE_E10", family="Control", scoring_mode="e10",
            elapsed_min_sec=15.0, flag_buf_pct=0.25, pure_3bar_exp=0.0045,
            min_clv=0.75, min_rvol=2.0, min_rov_mult=2.0,
            atr_spread_gate=True, max_per_symbol=3, opt_scale=True, description="E10 Control",
        ),
        ScoringVariantSpec(
            exp_id="P1_EFFORT_RES_GATED", family="Vol Flow", scoring_mode="effort_res",
            elapsed_min_sec=15.0, flag_buf_pct=0.25, pure_3bar_exp=0.0040,
            min_clv=0.55, min_rvol=1.5, min_rov_mult=1.5,
            atr_spread_gate=True, max_per_symbol=3, opt_scale=True, description="Effort_Res",
        ),
        ScoringVariantSpec(
            exp_id="P1_TANDEM_PROD_GATED", family="Vol x Price", scoring_mode="tandem_prod",
            elapsed_min_sec=10.0, flag_buf_pct=0.25, pure_3bar_exp=0.0025,
            min_clv=0.50, min_rvol=1.25, min_rov_mult=1.1,
            atr_spread_gate=True, max_per_symbol=3, opt_scale=True, description="Tandem_Prod",
        ),
    ]
