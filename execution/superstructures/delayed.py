"""
Delayed Superstructure: Thread-Free Event-Driven Delayed Execution (CRIT-007).
Maintains priority release queue triggered by QuotesBroker 1-second heartbeats and incoming ticks,
executing delayed fills with zero OS sleep threads.
"""
import heapq
import random
import time

# Dedicated OS-entropy RNG so delayed release timestamps remain unseeded across runs
_DELAY_RNG = random.SystemRandom()
from typing import Any, Dict, List, Optional, Tuple
import zmq

from core.common.ipc_schemas import OrderRequest, OrderResult
from execution.superstructures.base_superstructure import (
    BaseSuperstructure,
    DEFAULT_HB_SUB_IPC,
    DEFAULT_RMS_SUB_IPC,
    DEFAULT_QUOTES_ROUTER_IPC,
    DEFAULT_QUOTES_STREAM_IPC,
)


class DelayedSuperstructure(BaseSuperstructure):
    def __init__(
        self,
        track_names: List[str],
        delay_sec: Optional[float] = None,
        min_delay_ms: Optional[float] = None,
        max_delay_ms: Optional[float] = None,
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
            mode="paper_delayed",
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
        delayed_cfg = self._cfg.get_execution_mode_config("paper_delayed")
        if delay_sec is not None:
            self.min_delay_ms = float(delay_sec) * 1000.0
            self.max_delay_ms = float(delay_sec) * 1000.0
        else:
            self.min_delay_ms = float(min_delay_ms if min_delay_ms is not None else delayed_cfg.get("min_delay_ms", 10000.0))
            self.max_delay_ms = float(max_delay_ms if max_delay_ms is not None else delayed_cfg.get("max_delay_ms", 60000.0))
        self.delay_sec = self.max_delay_ms / 1000.0

        # Priority queue for pending orders: (release_timestamp, order_counter, OrderRequest)
        self._order_counter = 0
        self._queue: List[Tuple[float, int, OrderRequest]] = []

        # Re-enqueue any unfilled TRADE_ENTRY_SUBMITTED trades recovered via --continue
        if getattr(self, "_pending_delayed_recovery", None):
            now_ts = time.time()
            for trade in self._pending_delayed_recovery:
                delay_s = (
                    _DELAY_RNG.uniform(self.min_delay_ms, self.max_delay_ms) / 1000.0
                    if self.max_delay_ms > self.min_delay_ms
                    else self.min_delay_ms / 1000.0
                )
                release_ts = max(now_ts, float(trade.entry_time or now_ts) + delay_s)
                req = OrderRequest(
                    order_id=f"ORD_{trade.trade_id}",
                    mode=self.mode,
                    track=trade.track,
                    instrument_token=trade.token,
                    symbol=trade.symbol,
                    transaction_type="BUY",
                    order_type="MARKET",
                    quantity=trade.quantity,
                    price=float(trade.entry_ask or trade.entry_price or 0.0),
                    trigger_price=0.0,
                    timestamp=float(trade.entry_time or now_ts),
                )
                self._order_counter += 1
                heapq.heappush(self._queue, (release_ts, self._order_counter, req))

    def submit_order(self, request: OrderRequest) -> None:
        """
        Enqueue order for release after random delay between min_delay_ms and max_delay_ms.
        System latency is measured strictly up to enqueueing BEFORE applying _DELAY_RNG wait.
        """
        enqueue_ns = time.time_ns()
        self._record_latency_sample(request, internal_exec_ns=enqueue_ns, broker_rtt_ms=0.0)
        delay_sec = (
            _DELAY_RNG.uniform(self.min_delay_ms, self.max_delay_ms) / 1000.0
            if self.max_delay_ms > self.min_delay_ms
            else self.min_delay_ms / 1000.0
        )
        release_ts = (request.timestamp or time.time()) + delay_sec
        self._order_counter += 1
        heapq.heappush(self._queue, (release_ts, self._order_counter, request))

    def cancel_order(self, order_id: str) -> None:
        self._queue = [item for item in self._queue if item[2].order_id != order_id]
        heapq.heapify(self._queue)

    def _process_queue(self, current_ts: float) -> None:
        """Process all queued orders whose release_timestamp <= current_ts."""
        while self._queue and self._queue[0][0] <= current_ts:
            release_ts, _, req = heapq.heappop(self._queue)
            track = self.tracks.get(req.track)
            if not track:
                continue

            # Query executable quote at release time from QuotesBroker cache
            q = self.quotes_client.get_quote(req.instrument_token) if self.quotes_client else None

            if req.transaction_type == "MODIFY":
                mod_tid = track._pending_modify_orders.get(req.order_id)
                t_obj = track.active_trades.get(mod_tid) if mod_tid else None
                if t_obj is None or t_obj.status != "OPEN":
                    res = OrderResult(
                        order_id=req.order_id,
                        status="REJECTED",
                        fill_price=0.0,
                        fill_quantity=0,
                        fill_timestamp=release_ts,
                        error_message="MODIFY_FAILED_SL_HIT_EARLIER",
                    )
                else:
                    rel_bid = float(q.get("bid", 0.0)) if q else float(t_obj.current_bid or 0.0)
                    if 0.0 < rel_bid <= float(req.trigger_price):
                        res = OrderResult(
                            order_id=req.order_id,
                            status="REJECTED",
                            fill_price=0.0,
                            fill_quantity=0,
                            fill_timestamp=release_ts,
                            error_message="MODIFY_FAILED_PRICE_BELOW_SL",
                        )
                    else:
                        res = OrderResult(
                            order_id=req.order_id,
                            status="FILLED",
                            fill_price=float(req.trigger_price),
                            fill_quantity=req.quantity,
                            fill_timestamp=release_ts,
                        )
                track.on_order_result(res)
                continue

            price_field = "ask" if req.transaction_type == "BUY" else "bid"

            if q and float(q.get(price_field, 0.0)) > 0.0:
                fill_price = float(q[price_field])
            else:
                fill_price = req.price

            new_required = fill_price * req.quantity
            initial_committed = req.price * req.quantity
            capital_delta = new_required - initial_committed

            # If fill price rose, check if track has sufficient available cash for the difference
            if capital_delta > 0 and track.available_capital < capital_delta:
                result = OrderResult(
                    order_id=req.order_id,
                    status="REJECTED",
                    fill_price=0.0,
                    fill_quantity=0,
                    fill_timestamp=release_ts,
                )
                track.on_order_result(result)
                continue

            # Adjust committed capital for the price delta
            if capital_delta > 0:
                track.commit_capital(capital_delta)
            elif capital_delta < 0:
                track.release_capital(abs(capital_delta), 0.0)

            result = OrderResult(
                order_id=req.order_id,
                status="FILLED",
                fill_price=fill_price,
                fill_quantity=req.quantity,
                fill_timestamp=release_ts,
            )
            track.on_order_result(result)

    def on_heartbeat(self, ts: float) -> None:
        """CRIT-007: QuotesBroker 1s heartbeat drives delayed release queue progression and trade timers."""
        self._process_queue(ts)
        super().on_heartbeat(ts)

    def on_tick(
        self,
        token: str,
        ltp: float,
        bid: float,
        ask: float,
        ts: float,
        topic_token: str = "",
        symbol: str = "",
        tick_recv_ns: int = 0,
    ) -> None:
        """Market tick progresses queue and evaluates active trades."""
        self._process_queue(ts)
        super().on_tick(
            token=token,
            ltp=ltp,
            bid=bid,
            ask=ask,
            ts=ts,
            topic_token=topic_token,
            symbol=symbol,
            tick_recv_ns=tick_recv_ns,
        )
