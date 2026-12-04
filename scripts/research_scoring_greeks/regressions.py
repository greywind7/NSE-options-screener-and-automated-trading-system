"""
Part 2 Phase 2.1: Causal Walk-Forward Parametric Regression Suite (Pure NumPy).

Fits and evaluates three distinct regression families separately for every Part 1 scoring stream:
  - REG_RIDGE    : Standardized L2 Ridge Regression (closed-form linear equation)
  - REG_QUANTILE : Linear Quantile Regression (q50 MFE/Time, q80 Winner MAE SL cushion)
  - REG_HGBR     : Shallow Boosted Regression Trees (max_depth=3, 25 trees, nonlinear interactions)

Targets predicted strictly at signal time t0:
  - y_mfe     : Remaining favorable spot move (mfe_30m from trigger_price)
  - y_mae_win : Downside excursion before peak on winning paths (scaled for SL sizing)
  - y_time    : Expected elapsed seconds to peak move completion (for timeout scaling)

Expanding Daily Walk-Forward Cross-Validation (trains strictly on dates < d_test; zero leakage).
"""
from dataclasses import dataclass
import json
import os
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

FEATURE_COLS: List[str] = [
    "is_flag",
    "log_spot",
    "mins_from_open",
    "atr_pct",
    "rvol",
    "rov_ratio",
    "clv",
    "bar_body_pct",
    "open_to_trigger_pct",
    "vwap_dist_atr",
    "vwap_slope_dir",
    "avwap_dist_atr",
    "day_pos",
    "seq",
    "is_flip",
    "pole_height_pct",
    "pole_bars",
    "pole_vol_mult",
    "contr_bars",
    "contr_retrace_pct",
    "contr_range_atr",
]


def extract_feature_matrix(rows: List[Dict[str, Any]]) -> np.ndarray:
    """Convert enriched signal dicts into standardized numeric feature matrix (N, F)."""
    n = len(rows)
    f = len(FEATURE_COLS)
    X = np.zeros((n, f), dtype=np.float64)
    for i, r in enumerate(rows):
        spot = float(r.get("spot_price", r.get("trigger_price", 100.0)) or 100.0)
        X[i, 0] = float(r.get("is_flag", 0.0))
        X[i, 1] = float(np.log(max(1.0, spot)))
        X[i, 2] = float(r.get("mins_from_open", 120.0)) / 360.0
        X[i, 3] = min(0.05, max(0.0, float(r.get("atr_pct", 0.003))))
        X[i, 4] = min(15.0, max(0.0, float(r.get("rvol", 2.0))))
        X[i, 5] = min(15.0, max(0.0, float(r.get("rov_ratio", 2.0))))
        X[i, 6] = min(1.0, max(0.0, float(r.get("clv", 0.75))))
        X[i, 7] = min(0.10, max(0.0, float(r.get("bar_body_pct", 0.003))))
        X[i, 8] = min(0.08, max(-0.02, float(r.get("open_to_trigger_pct", 0.002))))
        X[i, 9] = min(6.0, max(-3.0, float(r.get("vwap_dist_atr", 0.5))))
        X[i, 10] = min(0.02, max(-0.02, float(r.get("vwap_slope_dir", 0.0))))
        X[i, 11] = min(6.0, max(-3.0, float(r.get("avwap_dist_atr", 0.5))))
        X[i, 12] = min(1.0, max(0.0, float(r.get("day_pos", 0.5))))
        X[i, 13] = min(10.0, float(r.get("seq", 1.0)))
        X[i, 14] = float(r.get("is_flip", 0.0))
        X[i, 15] = min(0.15, max(0.0, float(r.get("pole_height_pct", 0.005))))
        X[i, 16] = float(r.get("pole_bars", 0.0))
        X[i, 17] = min(15.0, max(0.0, float(r.get("pole_vol_mult", 2.0))))
        X[i, 18] = float(r.get("contr_bars", 0.0))
        X[i, 19] = min(1.0, max(0.0, float(r.get("contr_retrace_pct", 0.0))))
        X[i, 20] = min(5.0, max(0.0, float(r.get("contr_range_atr", 0.0))))
    return np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)


class RidgeModel:
    def __init__(self, alpha: float = 10.0):
        self.alpha = alpha
        self.mean: Optional[np.ndarray] = None
        self.std: Optional[np.ndarray] = None
        self.weights: Optional[np.ndarray] = None
        self.bias: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> "RidgeModel":
        self.mean = np.mean(X, axis=0)
        std = np.std(X, axis=0)
        self.std = np.where(std < 1e-8, 1.0, std)
        Xs = (X - self.mean) / self.std
        yb = float(np.mean(y))
        yc = y - yb
        f = Xs.shape[1]
        A = Xs.T @ Xs + self.alpha * np.eye(f)
        self.weights = np.linalg.solve(A, Xs.T @ yc)
        self.bias = yb
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        assert self.mean is not None and self.std is not None and self.weights is not None
        Xs = (X - self.mean) / self.std
        return Xs @ self.weights + self.bias


class QuantileLinearModel:
    """Linear Quantile Regression fitted cleanly with AdaGrad on Huber-smoothed pinball loss."""

    def __init__(self, tau: float = 0.50, l2: float = 0.01, steps: int = 350, lr: float = 0.05):
        self.tau = tau
        self.l2 = l2
        self.steps = steps
        self.lr = lr
        self.mean: Optional[np.ndarray] = None
        self.std: Optional[np.ndarray] = None
        self.weights: Optional[np.ndarray] = None
        self.bias: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> "QuantileLinearModel":
        self.mean = np.mean(X, axis=0)
        std = np.std(X, axis=0)
        self.std = np.where(std < 1e-8, 1.0, std)
        Xs = (X - self.mean) / self.std
        n, f = Xs.shape
        y_scale = max(1e-6, float(np.std(y)))
        ys = y / y_scale

        w = np.zeros(f, dtype=np.float64)
        b = float(np.quantile(ys, self.tau))
        gw = np.ones(f, dtype=np.float64) * 1e-6
        gb = 1e-6
        eps = 0.05

        for _ in range(self.steps):
            pred = Xs @ w + b
            r = ys - pred  # positive => pred < y
            # Tilted derivative wrt pred:
            grad_r = np.where(r > eps, -self.tau, np.where(r < -eps, (1.0 - self.tau), -(r / eps) * 0.5 + (0.5 - self.tau)))
            g_w = (Xs.T @ grad_r) / n + self.l2 * w
            g_b = float(np.mean(grad_r))
            gw += g_w * g_w
            gb += g_b * g_b
            w -= (self.lr / np.sqrt(gw)) * g_w
            b -= (self.lr / np.sqrt(gb)) * g_b

        self.weights = w * y_scale
        self.bias = b * y_scale
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        assert self.mean is not None and self.std is not None and self.weights is not None
        Xs = (X - self.mean) / self.std
        return Xs @ self.weights + self.bias


@dataclass
class _TreeNode:
    value: float = 0.0
    feat_idx: int = -1
    thresh: float = 0.0
    left: Optional["_TreeNode"] = None
    right: Optional["_TreeNode"] = None


class ShallowGBDT:
    """Fast pure-NumPy Boosted Regression Trees (max_depth=3, quantile-binned splits)."""

    def __init__(self, n_estimators: int = 24, max_depth: int = 3, lr: float = 0.12, min_leaf: int = 20, tau: Optional[float] = None):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.lr = lr
        self.min_leaf = min_leaf
        self.tau = tau  # None => MSE/Huber, float in (0,1) => pinball gradient boosting
        self.init_val: float = 0.0
        self.trees: List[_TreeNode] = []

    def _build_tree(self, X: np.ndarray, grad: np.ndarray, depth: int) -> _TreeNode:
        n = len(grad)
        val = float(np.mean(grad))
        if depth >= self.max_depth or n < 2 * self.min_leaf:
            return _TreeNode(value=val)

        tot_sum = float(np.sum(grad))
        best_gain = 1e-12
        best_feat = -1
        best_thr = 0.0

        f = X.shape[1]
        for j in range(f):
            col = X[:, j]
            cmin, cmax = float(np.min(col)), float(np.max(col))
            if cmax - cmin < 1e-10:
                continue
            qs = np.unique(np.quantile(col, [0.15, 0.30, 0.50, 0.70, 0.85]))
            for thr in qs:
                mask = col <= thr
                nl = int(np.sum(mask))
                nr = n - nl
                if nl < self.min_leaf or nr < self.min_leaf:
                    continue
                sl = float(np.sum(grad[mask]))
                sr = tot_sum - sl
                gain = (sl * sl) / nl + (sr * sr) / nr - (tot_sum * tot_sum) / n
                if gain > best_gain:
                    best_gain = gain
                    best_feat = j
                    best_thr = float(thr)

        if best_feat < 0:
            return _TreeNode(value=val)

        mask = X[:, best_feat] <= best_thr
        left = self._build_tree(X[mask], grad[mask], depth + 1)
        right = self._build_tree(X[~mask], grad[~mask], depth + 1)
        return _TreeNode(value=val, feat_idx=best_feat, thresh=best_thr, left=left, right=right)

    def _pred_tree(self, node: _TreeNode, X: np.ndarray) -> np.ndarray:
        if node.feat_idx < 0 or node.left is None or node.right is None:
            return np.full(X.shape[0], node.value, dtype=np.float64)
        mask = X[:, node.feat_idx] <= node.thresh
        out = np.empty(X.shape[0], dtype=np.float64)
        if np.any(mask):
            out[mask] = self._pred_tree(node.left, X[mask])
        if np.any(~mask):
            out[~mask] = self._pred_tree(node.right, X[~mask])
        return out

    def fit(self, X: np.ndarray, y: np.ndarray) -> "ShallowGBDT":
        self.trees = []
        if self.tau is not None:
            self.init_val = float(np.quantile(y, self.tau))
        else:
            self.init_val = float(np.mean(y))
        pred = np.full(len(y), self.init_val, dtype=np.float64)
        for _ in range(self.n_estimators):
            r = y - pred
            if self.tau is not None:
                # Pseudo-residual for quantile loss scaled by MAD for stable tree steps
                mad = max(1e-6, float(np.mean(np.abs(r))))
                grad = np.where(r >= 0, self.tau * mad, -(1.0 - self.tau) * mad)
            else:
                grad = r
            tree = self._build_tree(X, grad, 0)
            self.trees.append(tree)
            pred += self.lr * self._pred_tree(tree, X)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        out = np.full(X.shape[0], self.init_val, dtype=np.float64)
        for tree in self.trees:
            out += self.lr * self._pred_tree(tree, X)
        return out


def fit_walk_forward_regressions(
    rows: List[Dict[str, Any]],
    min_train_rows: int = 60,
) -> Dict[str, Any]:
    """
    Fit & predict strictly out-of-sample (expanding daily walk-forward) for one scoring stream.

    Returns:
      - oos_preds: dict[model_family] -> list aligned with `rows` of {pred_mfe, pred_mae, pred_time}
      - metrics  : dict[model_family] -> {mfe_mae, mfe_r2, mae_q80_cov, time_mae, n_oos, weights...}
    """
    dates = sorted(set(r["date"] for r in rows))
    X_all = extract_feature_matrix(rows)
    y_mfe = np.array([max(0.0, float(r.get("mfe_30m", 0.0))) for r in rows], dtype=np.float64)
    y_mae = np.array([max(0.0, abs(float(r.get("mae_before_peak", 0.0)))) for r in rows], dtype=np.float64)
    y_time = np.array([min(1800.0, max(120.0, float(r.get("t_to_peak", 600.0) or 600.0))) for r in rows], dtype=np.float64)
    is_win = np.array([int(r.get("tp_03_03", 0)) == 1 for r in rows], dtype=bool)
    date_arr = np.array([r["date"] for r in rows])

    families = ("REG_RIDGE", "REG_QUANTILE", "REG_HGBR")
    oos_preds: Dict[str, List[Optional[Dict[str, float]]]] = {fam: [None] * len(rows) for fam in families}

    # Global safe fallback medians on early days (updated strictly causally)
    latest_models: Dict[str, Tuple[Any, Any, Any]] = {}

    for d_idx, d in enumerate(dates):
        test_mask = date_arr == d
        train_mask = date_arr < d
        n_tr = int(np.sum(train_mask))
        test_indices = np.flatnonzero(test_mask)

        if n_tr < min_train_rows or int(np.sum(train_mask & is_win)) < 25:
            # Causal prior fallback before enough history exists (uses strictly past data if any, else conservative defaults)
            if n_tr >= 10:
                def_mfe = float(np.median(y_mfe[train_mask]))
                tr_w = train_mask & is_win
                def_mae = float(np.quantile(y_mae[tr_w], 0.80)) if np.any(tr_w) else 0.004
                def_t = float(np.median(y_time[tr_w])) if np.any(tr_w) else 600.0
            else:
                def_mfe, def_mae, def_t = 0.0055, 0.0040, 600.0
            for fam in families:
                for idx in test_indices:
                    oos_preds[fam][idx] = {
                        "pred_mfe_spot": def_mfe,
                        "pred_mae_spot": def_mae,
                        "pred_time_sec": def_t,
                        "is_model_oos": 0.0,
                    }
            continue

        X_tr = X_all[train_mask]
        X_te = X_all[test_mask]
        win_tr_mask = train_mask & is_win
        X_tr_w = X_all[win_tr_mask]

        # 1. REG_RIDGE
        m_r_mfe = RidgeModel(alpha=15.0).fit(X_tr, y_mfe[train_mask])
        m_r_mae = RidgeModel(alpha=15.0).fit(X_tr_w, y_mae[win_tr_mask])
        m_r_t = RidgeModel(alpha=15.0).fit(X_tr_w, y_time[win_tr_mask])
        latest_models["REG_RIDGE"] = (m_r_mfe, m_r_mae, m_r_t)

        pm = np.clip(m_r_mfe.predict(X_te), 0.0020, 0.0350)
        # 1.5x predicted winner MAE cushion for SL sizing
        pdd = np.clip(m_r_mae.predict(X_te) * 1.5, 0.0015, 0.0150)
        pt = np.clip(m_r_t.predict(X_te), 180.0, 1800.0)
        for k, idx in enumerate(test_indices):
            oos_preds["REG_RIDGE"][idx] = {
                "pred_mfe_spot": float(pm[k]),
                "pred_mae_spot": float(pdd[k]),
                "pred_time_sec": float(pt[k]),
                "is_model_oos": 1.0,
            }

        # 2. REG_QUANTILE (q50 MFE, q80 Winner MAE, q50 Time)
        m_q_mfe = QuantileLinearModel(tau=0.55).fit(X_tr, y_mfe[train_mask])
        m_q_mae = QuantileLinearModel(tau=0.80).fit(X_tr_w, y_mae[win_tr_mask])
        m_q_t = QuantileLinearModel(tau=0.50).fit(X_tr_w, y_time[win_tr_mask])
        latest_models["REG_QUANTILE"] = (m_q_mfe, m_q_mae, m_q_t)

        pm = np.clip(m_q_mfe.predict(X_te), 0.0020, 0.0350)
        pdd = np.clip(m_q_mae.predict(X_te), 0.0015, 0.0150)
        pt = np.clip(m_q_t.predict(X_te), 180.0, 1800.0)
        for k, idx in enumerate(test_indices):
            oos_preds["REG_QUANTILE"][idx] = {
                "pred_mfe_spot": float(pm[k]),
                "pred_mae_spot": float(pdd[k]),
                "pred_time_sec": float(pt[k]),
                "is_model_oos": 1.0,
            }

        # 3. REG_HGBR (Shallow Regularized GBDT)
        m_g_mfe = ShallowGBDT(n_estimators=24, max_depth=3, lr=0.12, min_leaf=20, tau=None).fit(X_tr, y_mfe[train_mask])
        m_g_mae = ShallowGBDT(n_estimators=24, max_depth=3, lr=0.12, min_leaf=15, tau=0.80).fit(X_tr_w, y_mae[win_tr_mask])
        m_g_t = ShallowGBDT(n_estimators=20, max_depth=3, lr=0.12, min_leaf=15, tau=None).fit(X_tr_w, y_time[win_tr_mask])
        latest_models["REG_HGBR"] = (m_g_mfe, m_g_mae, m_g_t)

        pm = np.clip(m_g_mfe.predict(X_te), 0.0020, 0.0350)
        pdd = np.clip(m_g_mae.predict(X_te), 0.0015, 0.0150)
        pt = np.clip(m_g_t.predict(X_te), 180.0, 1800.0)
        for k, idx in enumerate(test_indices):
            oos_preds["REG_HGBR"][idx] = {
                "pred_mfe_spot": float(pm[k]),
                "pred_mae_spot": float(pdd[k]),
                "pred_time_sec": float(pt[k]),
                "is_model_oos": 1.0,
            }

    # Summarize OOS accuracy metrics
    metrics: Dict[str, Any] = {}
    for fam in families:
        oos_idx = [i for i, p in enumerate(oos_preds[fam]) if p is not None and p["is_model_oos"] == 1.0]
        if not oos_idx:
            metrics[fam] = {"n_oos": 0}
            continue
        pm_arr = np.array([oos_preds[fam][i]["pred_mfe_spot"] for i in oos_idx])
        pdd_arr = np.array([oos_preds[fam][i]["pred_mae_spot"] for i in oos_idx])
        pt_arr = np.array([oos_preds[fam][i]["pred_time_sec"] for i in oos_idx])

        ym = y_mfe[oos_idx]
        var_ym = max(1e-12, float(np.var(ym)))
        r2_mfe = 1.0 - float(np.mean((ym - pm_arr) ** 2)) / var_ym
        corr_mfe = float(np.corrcoef(ym, pm_arr)[0, 1]) if np.std(pm_arr) > 1e-9 else 0.0

        win_oos = [k for k, orig_i in enumerate(oos_idx) if is_win[orig_i]]
        mae_cov = float(np.mean(y_mae[[oos_idx[k] for k in win_oos]] <= pdd_arr[win_oos])) if win_oos else 0.0

        yt = y_time[oos_idx]
        mae_t = float(np.mean(np.abs(yt[win_oos] - pt_arr[win_oos]))) if win_oos else 0.0

        m_info: Dict[str, Any] = {
            "n_oos": len(oos_idx),
            "mfe_mae_bps": round(float(np.mean(np.abs(ym - pm_arr))) * 10000.0, 2),
            "mfe_rmse_bps": round(float(np.sqrt(np.mean((ym - pm_arr) ** 2))) * 10000.0, 2),
            "mfe_r2_oos": round(r2_mfe, 4),
            "mfe_corr": round(corr_mfe, 4),
            "win_sl_survival_rate": round(mae_cov, 4),
            "time_mae_sec": round(mae_t, 1),
        }
        if fam in latest_models and fam == "REG_RIDGE":
            rm = latest_models[fam][0]
            if rm.weights is not None:
                top_w = sorted(
                    zip(FEATURE_COLS, [round(float(w) * 10000.0, 2) for w in rm.weights]),
                    key=lambda kv: -abs(kv[1]),
                )[:8]
                m_info["top_mfe_ridge_weights_bps_per_std"] = dict(top_w)
        metrics[fam] = m_info

    return {"oos_preds": oos_preds, "metrics": metrics}
