def target(bars, position, params):
    lookback = int(params.get("lookback", 20))
    if lookback < 2 or len(bars) <= lookback:
        return 0
    previous = bars[-lookback - 1 : -1]
    close = bars[-1]["close"]
    if close > max(b["high"] for b in previous):
        return 1
    if close < min(b["low"] for b in previous):
        return -1
    return position
