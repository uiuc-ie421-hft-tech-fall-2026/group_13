# Week 1 Strategy Specification: Inventory-Aware Market Making

## 1. Objective

The strategy provides passive, two-sided liquidity in AAPL on IEX. It attempts
to earn the bid-ask spread while using order-book imbalance as a short-term
price signal and inventory skew to keep its position bounded.

These values are the frozen Week 1 baseline. They are starting hypotheses for
backtesting, not claims of optimality.

## 2. Data scope

| Item | Week 1 value | Rationale |
| --- | --- | --- |
| Venue and feed | IEX DEEP price-level and trade data | Matches the existing parser and provides the book updates needed by the strategy. The reconstructed book is IEX-only, not the consolidated NBBO. |
| Symbol | `AAPL` | AAPL is already parsed, is actively traded, and provides a controlled first test without introducing cross-symbol differences. |
| Session date | `2026-11-03` | This is the assigned November 3 session. |
| Book warm-up | `09:59:55-10:00:00 America/New_York` | Builds the initial book before any orders are submitted. |
| Trading window | `10:00:00-10:59:30 America/New_York` | Avoids the unusually volatile opening 30 minutes while retaining an active part of the session. |
| Shutdown window | `10:59:30-11:00:00 America/New_York` | Provides time to cancel quotes and flatten inventory. |
| Equivalent UTC window | Warm-up at `14:59:55 UTC`; trading begins at `15:00:00 UTC`; session ends at `16:00:00 UTC` | New York is on EST (`UTC-5`) on November 3, 2026. |
| Book depth used | First 5 price levels on each side | Smooths single-level noise, uses the IEX depth feed, and remains focused on liquidity near the market. Five means five distinct bid prices and five distinct ask prices, not five individual orders. |

### Why Week 1 uses only AAPL

- AAPL is already supported by the parser, so strategy work does not depend on
  downloading and validating another symbol first.
- A single actively traded symbol should provide enough quote changes and fills
  for an initial one-hour test.
- One symbol isolates errors in quoting, fill handling, inventory, and P&L.
  With multiple symbols, results could instead reflect differences in
  liquidity, volatility, or data quality.
- The strategy needs only one inventory limit and one P&L stream, making its
  behavior easier to audit.

Additional symbols can be tested after the AAPL baseline works correctly. They
should receive symbol-specific spread, size, skew, and risk parameters rather
than automatically reusing the AAPL values.

### Why the imbalance uses five book levels

The strategy aggregates displayed quantity at the five prices nearest the best
bid and the five prices nearest the best ask. Five refers to price levels, not
to five individual orders.

Using five levels is a deliberate Week 1 compromise:

- Level 1 alone can be noisy. One small order, cancellation, or replacement at
  the best price could reverse a top-of-book imbalance even when the nearby
  book still points in the opposite direction.
- Levels 1 through 5 capture more of the liquidity that could affect AAPL over
  the strategy's short holding horizon. This also makes meaningful use of the
  IEX DEEP data instead of reducing it to a best-bid/best-ask feed.
- Much deeper liquidity is farther from the executable market and less likely
  to trade during the 100 ms to 5 second horizons evaluated in Week 1. Including
  too many levels could allow distant orders to dilute the near-touch signal.
- Fixing the depth at five before examining November 3 results keeps the first
  test simple and reduces the risk of selecting a depth only because it performs
  well on this one session.

Five levels are neither an assignment requirement nor a claim of optimality.
Because this is an IEX-only rather than consolidated book, the fifth level can
occasionally be far from the best price. The backtest must therefore record the
price distance from the best quote to level 5. After the fixed Week 1 baseline,
the same window should be rerun with 1, 3, 5, and 10 levels to test whether the
result depends heavily on this choice. If level 5 is routinely far from the
touch, a later version should use a maximum price-distance rule instead of a
fixed level count.

## 3. Fixed Week 1 parameters

| Parameter | Value | Rationale |
| --- | ---: | --- |
| Tick size | `$0.01` | Standard executable price increment for AAPL. |
| Target half-spread | `$0.01` | Quotes are nominally one cent below and above calculated fair value. |
| Target total spread | `$0.02` | Provides a small adverse-selection cushion while remaining close to the market. |
| Base order size | `20 shares` per side | Produces multiple fill observations without accumulating inventory too quickly. |
| Hard inventory limit | `-100` to `+100 shares` | Five base-size fills separate a flat position from either limit. |
| Imbalance depth | `5 price levels` per side | Reduces sensitivity to a single top-of-book event without allowing distant liquidity to dominate the short-horizon signal. |
| Maximum imbalance shift | `+/-$0.01` | Allows the signal to influence quotes without dominating the spread. |
| Maximum inventory shift | `+/-$0.02` | Inventory control is deliberately twice as strong as the predictive signal. |
| Requote threshold | `$0.01` | Prevents cancel-and-replace activity for sub-tick changes. |
| Maximum quote age | `500 ms` | Refreshes old quotes even when the calculated price has not changed. |
| Stale-data cutoff | `1,000 ms` | A one-second-old book is considered unsafe for quoting. |
| Maximum IEX spread | `$0.05` | Wider venue spreads are treated as abnormal or insufficiently liquid. |
| Session loss limit | `$25` | Bounds losses from adverse selection, bad data, or an implementation error during the small Week 1 test. |
| Working orders | At most one bid and one ask | Makes order state and worst-case inventory deterministic. |

## 4. Signal and fair value

Let:

- `B` be the IEX best bid.
- `A` be the IEX best ask.
- `q` be filled net inventory, with buys positive and sells negative.
- `bid_depth_5` be displayed bid quantity over the first five bid levels.
- `ask_depth_5` be displayed ask quantity over the first five ask levels.

Calculate:

```text
mid = (B + A) / 2

imbalance =
    (bid_depth_5 - ask_depth_5)
    / (bid_depth_5 + ask_depth_5)

signal_shift = $0.01 * imbalance
inventory_shift = $0.02 * (q / 100)

fair_value = mid + signal_shift - inventory_shift
```

`imbalance` is clipped to `[-1, +1]`. If total five-level depth is zero,
the strategy cancels both quotes and does not trade.

A positive imbalance raises fair value by at most one cent. A long inventory
lowers fair value, discouraging additional buys; a short inventory raises fair
value, discouraging additional sells.

## 5. Quote prices

Desired prices are:

```text
raw_bid = floor_to_cent(fair_value - $0.01)
raw_ask = ceil_to_cent(fair_value + $0.01)

bid_price = min(raw_bid, current_IEX_best_bid)
ask_price = max(raw_ask, current_IEX_best_ask)
```

The passive constraints are:

```text
bid_price <= current_IEX_best_bid
ask_price >= current_IEX_best_ask
bid_price < ask_price
```

The strategy therefore does not cross the spread during normal quoting. The
two-cent spread is a target: passive clamping can make the submitted spread
wider when the IEX book is wide or inventory is skewed.

## 6. Inventory skew

Inventory moves both quote calculations away from the side that would increase
risk. The exact fair-value shift is linear:

| Net inventory `q` | Fair-value shift from inventory | Result |
| ---: | ---: | --- |
| `-100` | `+$0.020` | No additional ask is allowed; quotes favor buying. |
| `-75` | `+$0.015` | Strong upward skew. |
| `-50` | `+$0.010` | Moderate upward skew. |
| `-25` | `+$0.005` | Small upward skew. |
| `0` | `$0.000` | Symmetric quotes. |
| `+25` | `-$0.005` | Small downward skew. |
| `+50` | `-$0.010` | Moderate downward skew. |
| `+75` | `-$0.015` | Strong downward skew. |
| `+100` | `-$0.020` | No additional bid is allowed; quotes favor selling. |

Because submitted AAPL prices use one-cent increments, half-cent calculated
shifts affect the next outward-rounded quote. The formula remains continuous,
while actual quote changes occur in one-cent steps.

The maximum two-cent inventory shift is larger than the maximum one-cent
imbalance shift. At high inventory, reducing risk therefore takes precedence
over following the predictive signal.

## 7. Order size and hard-cap enforcement

The normal order size is 20 shares. Before submitting an order, include all
same-side working quantity in the worst-case position calculation:

```text
buy_capacity =
    100 - q - working_buy_quantity

sell_capacity =
    100 + q - working_sell_quantity

bid_size = min(20, max(0, buy_capacity))
ask_size = min(20, max(0, sell_capacity))
```

Examples:

- At `q = +90`, the largest permitted new bid is 10 shares.
- At `q = +100`, no bid is permitted.
- At `q = -90`, the largest permitted new ask is 10 shares.
- At `q = -100`, no ask is permitted.

This prevents simultaneous fills of outstanding orders from intentionally
taking inventory beyond the 100-share limit.

## 8. Quote maintenance and order handling

Maintain at most one live order on each side. Cancel and replace a quote when:

- Its desired price changes by at least one cent.
- Its permitted quantity changes.
- A partial or complete fill changes inventory.
- Its age reaches 500 ms.
- A market-data or risk condition becomes invalid.

After sending a cancellation, wait for its acknowledgement before submitting a
replacement on that side. Do not assume an order is cancelled merely because a
request was sent.

Fill handling must follow these rules:

- A buy fill increases `q`; a sell fill decreases `q`.
- Partial fills update inventory immediately and trigger a recalculation.
- Duplicate, late, or out-of-order updates must not change inventory twice.
- Rejected orders become inactive and are not retried until a later valid
  market-data update.

## 9. Risk and shutdown controls

Cancel both quotes and stop submitting new normal orders when:

- Market-data age exceeds 1,000 ms.
- The reconstructed book is empty, crossed, or invalid.
- The displayed IEX spread exceeds five cents.
- Absolute inventory exceeds 100 shares.
- Realized plus mid-marked unrealized P&L reaches `-$25`.
- Order state is unresolved or inconsistent.

At `10:59:30 America/New_York`, cancel both normal quotes and stop increasing
exposure. Flatten any remaining position using a marketable limit order before
`11:00:00`, and include the liquidation fill in reported P&L. If the simulator
cannot complete the liquidation, mark the residual position at the final mid
and report it separately rather than treating it as flat.

## 10. Week 1 evaluation

Run the same AAPL window with three configurations:

1. Symmetric quoting around the mid-price, with no signal or inventory shift.
2. Quoting with the five-level imbalance shift.
3. Quoting with both imbalance and inventory shifts.

Report:

- Gross P&L and cost-adjusted P&L under the backtester's documented cost model.
- Total fills and passive fill rate.
- Average realized spread.
- Maximum absolute inventory.
- Inventory distribution and average holding time.
- Inventory remaining at shutdown.
- Post-fill markouts at 100 ms, 1 second, and 5 seconds.
- Quote submissions, cancellations, and rejected orders.
- Distance in cents from each best quote to its fifth book level.

The full strategy is considered a successful Week 1 baseline only if it obeys
the hard inventory limit, ends flat or explicitly reports residual inventory,
and produces internally consistent fills and P&L. Profitability is an outcome
to measure, not a Week 1 acceptance requirement.

After completing the fixed baseline, rerun the imbalance calculation with
`N = 1`, `3`, `5`, and `10` levels while holding every other parameter constant.
This is a robustness check for later tuning and does not change the frozen
five-level Week 1 specification.
