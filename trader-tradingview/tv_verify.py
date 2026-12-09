#!/usr/bin/env python3
"""Re-check a plan on TradingView bars (private use). Standard library only.

Claude pulls bars from the TradingView desktop app (tradingview data_get_ohlcv) and saves the JSON
it returns to a file; this script recomputes the plan from those bars and compares it with
trader/plan.json (made from Yahoo data).

    python3 tv_verify.py orb   --bars trader/tv_bars.json             # intraday ORB, 5-min bars
    python3 tv_verify.py swing --bars trader/tv_bars.json             # swing, daily bars
    python3 tv_verify.py orb   --bars trader/tv_bars.json --apply     # write the TradingView numbers into plan.json

Bars file: the tool's JSON ({"bars":[{"time","open","high","low","close","volume"}...]}) or a bare list.
`time` is the bar's start in Unix seconds (UTC). NSE tick 0.05: stops round down, targets to nearest.
Exit codes: 0 = matches (within --tol %), 3 = differs (use --apply or re-plan), 2 = error.
"""
import argparse, datetime, json, math, os, sys

IST = datetime.timedelta(hours=5, minutes=30)
TICK = 0.05


def tick_down(x): return round(math.floor(x / TICK + 1e-9) * TICK, 2)
def tick_up(x): return round(math.ceil(x / TICK - 1e-9) * TICK, 2)
def tick(x): return round(round(x / TICK) * TICK, 2)


def load_bars(path):
    doc = json.load(open(path, encoding="utf-8"))
    bars = doc.get("bars", doc) if isinstance(doc, dict) else doc
    out = []
    for b in bars:
        t = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=int(b["time"])) + IST
        out.append({"t": t, "o": float(b["open"]), "h": float(b["high"]), "l": float(b["low"]), "c": float(b["close"])})
    out.sort(key=lambda b: b["t"])
    if not out:
        raise SystemExit("no bars in %s" % path)
    return out


def now_ist():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + IST


def orb(bars, or_min, target_r):
    day = bars[-1]["t"].date()
    d = [b for b in bars if b["t"].date() == day]
    start = datetime.datetime.combine(day, datetime.time(9, 15))
    rng = [b for b in d if b["t"] < start + datetime.timedelta(minutes=or_min)]
    if len(rng) < max(1, or_min // 5):
        raise SystemExit("opening range incomplete in the TradingView bars (%d bars)" % len(rng))
    hi, lo = max(b["h"] for b in rng), min(b["l"] for b in rng)
    trig = None
    for b in d:
        if b["t"] >= start + datetime.timedelta(minutes=or_min) and b["c"] > hi:
            trig = b
            break
    out = {"date": day.isoformat(), "or_high": round(hi, 2), "or_low": round(lo, 2)}
    if not trig:
        out["status"] = "not triggered"
        return out
    entry = round(trig["c"], 2)
    stop = tick_down((hi + lo) / 2)
    risk = entry - stop
    out.update({"status": "triggered", "entry": entry,
                "entry_time": (trig["t"] + datetime.timedelta(minutes=5)).strftime("%-I:%M %p"),
                "stop": stop, "target": tick(entry + target_r * risk), "risk_per_share": round(risk, 2)})
    return out


def swing(bars, atr_mult, target_r):
    now = now_ist()
    if bars[-1]["t"].date() == now.date() and now.time() < datetime.time(15, 30):
        bars = bars[:-1]  # today's daily candle is not final yet
    if len(bars) < 15:
        raise SystemExit("need at least 15 daily bars, got %d" % len(bars))
    last = bars[-1]
    trs = [max(b["h"] - b["l"], abs(b["h"] - p["c"]), abs(b["l"] - p["c"])) for p, b in zip(bars[-15:-1], bars[-14:])]
    atr = sum(trs) / len(trs)
    entry = tick_up(last["h"] + TICK)
    low10 = min(b["l"] for b in bars[-10:])
    stop = tick_down(max(low10, entry - atr_mult * atr) - TICK)
    risk = entry - stop
    return {"signal_day": last["t"].date().isoformat(), "entry": entry, "stop": stop,
            "target": tick(entry + target_r * risk), "risk_per_share": round(risk, 2),
            "atr14": round(atr, 2), "low10": round(low10, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["orb", "swing"])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--plan", default="trader/plan.json")
    ap.add_argument("--or-minutes", type=int, default=15)
    ap.add_argument("--atr-mult", type=float, default=2.0)
    ap.add_argument("--target-r", type=float, default=2.0)
    ap.add_argument("--tol", type=float, default=0.3, help="% difference allowed (default 0.3)")
    ap.add_argument("--apply", action="store_true", help="write the TradingView numbers into the plan")
    a = ap.parse_args()
    bars = load_bars(a.bars)
    tv = orb(bars, a.or_minutes, a.target_r) if a.mode == "orb" else swing(bars, a.atr_mult, a.target_r)
    plan = json.load(open(a.plan, encoding="utf-8")) if os.path.exists(a.plan) else {}
    print("TradingView %s: %s" % (a.mode, json.dumps(tv)))
    if tv.get("status") == "not triggered":
        print("NOT TRIGGERED on TradingView bars: do not take this trade.")
        return 3
    worst = 0.0
    for k in ("entry", "stop", "target"):
        if plan.get(k):
            diff = abs(tv[k] - float(plan[k])) / float(plan[k]) * 100
            worst = max(worst, diff)
            print("  %-7s plan %10.2f  TradingView %10.2f  diff %.2f%%" % (k, float(plan[k]), tv[k], diff))
    if not plan:
        print("No plan to compare (%s missing)." % a.plan)
    ok = plan and worst <= a.tol
    if a.apply and plan:
        plan.update({k: tv[k] for k in ("entry", "stop", "target", "risk_per_share")})
        if tv.get("entry_time"):
            plan["entry_time"] = tv["entry_time"]
        plan["reward_risk"] = round((tv["target"] - tv["entry"]) / tv["risk_per_share"], 2)
        plan["data_source"] = "tradingview"
        json.dump(plan, open(a.plan, "w", encoding="utf-8"), indent=2)
        print("Applied TradingView numbers to %s. Re-run sizing and the risk check." % a.plan)
        return 0
    print("MATCH (within %.1f%%)" % a.tol if ok else "DIFFERS: run again with --apply, then size and risk-check again.")
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main())
