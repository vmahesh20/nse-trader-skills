---
name: trader-tradingview
description: TradingView mode for the NSE trader skills. Re-checks the final pick's entry, stop and target on TradingView bars from the TradingView desktop app before sizing, the risk check or a paper/live order. Use when the user says "use TradingView", "verify on TradingView", "check with TradingView data", or after /trader-exit or swing.py plan and before /trader-budget.
---

# TradingView mode (personal use)

**Why:** Yahoo data can be delayed or have gaps, so the prices you trade on should come from TradingView.

Scans stay on Yahoo/NSE (496 stocks cannot be pulled from TradingView one chart at a time). This skill
re-checks only the **final picks** on TradingView bars, so every trade that reaches sizing uses
TradingView prices. Personal use only: TradingView's terms forbid automated data extraction for
redistribution, so never share or publish the bars it saves.

## Tools

Load in ONE ToolSearch: `select:mcp__remote-devices__tradingview__tv_health_check,mcp__remote-devices__tradingview__tv_launch,mcp__remote-devices__tradingview__chart_set_symbol,mcp__remote-devices__tradingview__chart_set_timeframe,mcp__remote-devices__tradingview__data_get_ohlcv,mcp__remote-devices__device_bash`

If `tv_health_check` fails: `tv_launch` with kill_existing false, wait 15 s, check again; still failing, `tv_launch` with kill_existing true (closes the user's open TradingView window, so say so).

## Steps (one stock)

1. Symbol: `RELIANCE.NS` → `NSE:RELIANCE` (drop `.NS`, prefix `NSE:`). `M&M.NS` → `NSE:M&M`.
2. Timeframe: intraday ORB `5`, swing `D`. Call `chart_set_timeframe` first, then `chart_set_symbol`, then wait ~5 s.
3. `data_get_ohlcv` with count **80** (intraday: today's session) or **30** (swing).
4. **Check the chart really switched:** the last close must be within 3% of the plan's entry. If it is not, the chart still shows the old symbol: set the symbol again, wait, and pull again.
5. Save the tool's JSON to `trader/tv_bars.json` in the working folder (on the user's PC: device_bash with a quoted heredoc, writing the JSON exactly as returned).
6. Run, from the working folder:
   - intraday: `python3 <this skill>/tv_verify.py orb --bars trader/tv_bars.json`
   - swing: `python3 <this skill>/tv_verify.py swing --bars trader/tv_bars.json`
7. Result:
   - `MATCH`: carry on to /trader-budget and /trader-risk.
   - `DIFFERS`: run the same command with `--apply` (writes the TradingView entry, stop and target into `trader/plan.json`), then size and risk-check again.
   - `NOT TRIGGERED`: the trade did not trigger on TradingView bars. Do not take it; tell the user.
8. Tell the user in one line which source the final numbers came from ("TradingView 5-min bars, verified").

## Notes

- ORB rule: 15-minute range from 9:15, entry on the first 5-min bar closing above the range high, stop at the range midpoint (rounded down to 0.05), target 2R.
- Swing rule: entry one tick above the last completed day's high, stop under the 10-day low but no wider than 2x ATR(14), target 2R. Today's daily candle counts only after 3:30 PM.
- The Time Machine and the swing backtest still use Yahoo history (60 days of 5-min bars is too much to pull from TradingView).
- Keep the numbers on screen in rupees, and keep `data_get_ohlcv` counts small to save usage.
