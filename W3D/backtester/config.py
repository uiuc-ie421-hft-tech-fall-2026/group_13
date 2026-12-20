"""All tunable numbers and the not-yet-confirmed rules, in one place.

Week 1 spec values are frozen. The "CONFIRM WITH ASHER" block was implied by
Option A but not agreed in the pairing session.
Prices are integer ticks ($0.01); money is integer 1e-4 dollars ("px4").
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # --- Week 1 spec (frozen) ---
    half_spread_ticks: int = 1
    imbalance_depth: int = 5
    max_signal_ticks: int = 1
    max_inventory_ticks: int = 2
    inventory_limit: int = 100
    base_size: int = 20
    max_spread_ticks: int = 5
    quote_age_ns: int = 500_000_000
    stale_book_ns: int = 1_000_000_000
    loss_limit_px4: int = -250_000           # -$25.00

    # --- CONFIRM WITH ASHER (defaults, not agreed) ---
    halt_is_terminal: bool = True            # False: resume once flat and P&L > limit
    pnl_basis: str = "total_net"             # total_net | total_gross | realized_net
    flatten_reprice: str = "book_boundary"   # book_boundary | never

    # --- loss-limit check (chosen by k; CONFIRM WITH ASHER) ---
    # Reference price: mid if spread <= mark_max_spread_ticks, else the last trade,
    # else (trade older than mark_trade_max_age_ns) the mid. Reported P&L stays mid-marked.
    mark_max_spread_ticks: int = 5
    mark_trade_max_age_ns: int = 30_000_000_000
    halt_confirm_ns: int = 1_000_000_000     # breach must hold this long; 0 = immediate

    # --- harness ---
    cost_px4_per_share: int = 10             # $0.001/share (assumption, CONFIRM WITH ASHER)
    cancel_ack_ns: int = 0                   # v1 fill model has no latency
