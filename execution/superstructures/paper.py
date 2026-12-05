"""
Paper Superstructure: Instantaneous Simulated Execution Engine.
Fills orders immediately against latest Ask/Bid quotes with zero artificial lag.
"""
from typing import Any, Dict, List, Optional
import time
import zmq

from core.common.ipc_schemas import OrderRequest, OrderResult
from execution.superstructures.base_superstructure import (
    BaseSuperstructure,
    DEFAULT_HB_SUB_IPC,
    DEFAULT_RMS_SUB_IPC,
    DEFAULT_QUOTES_ROUTER_IPC,
    DEFAULT_QUOTES_STREAM_IPC,
)


class PaperSuperstructure(BaseSuperstructure):
    def __init__(
        self,
        track_names: List[str],
        rms_ipc: Optional[str] = None,
        feed_ipc: Optional[str] = None,
        quotes_stream_ipc: Optional[str] = None,
        hb_ipc: Optional[str] = None,
        quotes_router_ipc: Optional[str] = None,
        recordings_dir: Optional[str] = None,
        ctx: Optional[zmq.Context] = None,
        continue_state: bool = False,
        starting_capital: Optional[float] = None,
        strategy_cfg: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            mode="paper",
            track_names=track_names,
            rms_ipc=rms_ipc,
            feed_ipc=feed_ipc,
            quotes_stream_ipc=quotes_stream_ipc,
            hb_ipc=hb_ipc,
            quotes_router_ipc=quotes_router_ipc,
            recordings_dir=recordings_dir,
            ctx=ctx,
            continue_state=continue_state,
            starting_capital=starting_capital,
            strategy_cfg=strategy_cfg,
        )

    def submit_order(self, request: OrderRequest) -> None:
        """Instantaneous simulated fill with live latency profiling."""
        fill_price = request.price
        fill_qty = request.quantity
        done_ns = time.time_ns()
        self._record_latency_sample(request, internal_exec_ns=done_ns, broker_rtt_ms=0.0)

        result = OrderResult(
            order_id=request.order_id,
            status="FILLED",
            fill_price=fill_price,
            fill_quantity=fill_qty,
            fill_timestamp=time.time(),
            submitted_ns=done_ns,
        )

        track = self.tracks.get(request.track)
        if track:
            track.on_order_result(result)

    def cancel_order(self, order_id: str) -> None:
        pass
