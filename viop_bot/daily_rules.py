"""The two daily rules of the portfolio, as one step per daily bar. The live bot and the backtest both call step(),
so what was tested is what runs.

turtle (Richard Dennis): buy a break of the last 20 days' high, sell a break of their low; leave on the opposite
  10-day extreme or at 2 ATR. The order rests in the market, so it fills at the level (or at the open after a gap).
ibs (internal bar strength): after a day that closes in the lowest 10% of its range, buy the next open; after a day
  that closes in the top 25%, sell the next open. Stop 3 ATR."""


def ibs(bar):
    rng = bar["h"] - bar["l"]
    return (bar["c"] - bar["l"]) / rng if rng > 0 else 0.5


def atr(bars, n=20):
    out, a = [], None
    for i, x in enumerate(bars):
        p = bars[i - 1]["c"] if i else x["c"]
        tr = max(x["h"], p) - min(x["l"], p)
        a = tr if a is None else a + (tr - a) / n
        out.append(a)
    return out


def new_slot():
    """pos: open position; pending: order for the next open (ibs); done: last completed day processed;
    skip: the day the bot started (a break that happened before the start is not traded)."""
    return {"pos": None, "pending": None, "last_exit": None, "done": None, "skip": None}


def levels(hist, rule):
    """Turtle's resting orders for the next bar."""
    n, m = int(rule["entry_days"]), int(rule["exit_days"])
    return dict(buy=max(x["h"] for x in hist[-n:]), sell=min(x["l"] for x in hist[-n:]),
                exit_long=min(x["l"] for x in hist[-m:]), exit_short=max(x["h"] for x in hist[-m:]))


def _open(slot, side, price, stop, day, reason):
    slot["pos"] = dict(side=side, entry=price, stop=stop, opened=day)
    return dict(type="open", side=side, price=price, stop=stop, day=day, reason=reason)


def _close(slot, price, day, reason):
    slot["pos"], slot["last_exit"] = None, day
    return dict(type="close", price=price, day=day, reason=reason)


def _turtle(slot, hist, bar, rule, complete):
    ev, d, p, lv = [], bar["d"], slot["pos"], levels(hist, rule)
    if p:
        s = p["side"]
        far = bar["l"] if s > 0 else bar["h"]
        if p["opened"] == d:       # entry day: only what came after the entry counts
            seen = p.get("seen")
            hit = s * (bar["c"] - p["stop"]) <= 0 or (complete and s * (far - p["stop"]) <= 0
                                                      and (seen is None or s * (far - seen) < 0))
            if hit:
                ev.append(_close(slot, p["stop"], d, "stop"))
            return ev
        ch = lv["exit_long"] if s > 0 else lv["exit_short"]
        ex = max(p["stop"], ch) if s > 0 else min(p["stop"], ch)
        if s * (far - ex) <= 0:
            px = min(ex, bar["o"]) if s > 0 else max(ex, bar["o"])
            ev.append(_close(slot, px, d, "stop" if ex == p["stop"] else "10 günlük ters uç"))
        return ev
    if slot["skip"] == d or slot["last_exit"] == d:
        return ev
    up, dn = bar["h"] > lv["buy"], bar["l"] < lv["sell"]
    if not (up or dn):
        return ev
    s = (1 if bar["c"] > bar["o"] else -1) if up and dn else 1 if up else -1
    px = max(lv["buy"], bar["o"]) if s > 0 else min(lv["sell"], bar["o"])
    stop = px - s * float(rule["stop_atr"]) * atr(hist, int(rule["atr_days"]))[-1]
    ev.append(_open(slot, s, px, stop, d, "%d günün %s aşıldı" % (rule["entry_days"], "zirvesi" if s > 0 else "dibi")))
    far = bar["l"] if s > 0 else bar["h"]
    if not complete:
        slot["pos"]["seen"] = far
    elif s * (far - stop) <= 0:    # replayed day: the order of moves is unknown, assume the worse one
        ev.append(_close(slot, stop, d, "stop"))
    return ev


def _ibs(slot, hist, bar, rule, complete):
    ev, d = [], bar["d"]
    if slot["pos"] and slot["pending"] == "exit":
        ev.append(_close(slot, bar["o"], d, "güçlü kapanış sonrası çıkış"))
        slot["pending"] = None
    elif not slot["pos"] and slot["pending"] == "entry":
        a = atr(hist, int(rule["atr_days"]))[-1]
        ev.append(_open(slot, 1, bar["o"], bar["o"] - float(rule["stop_atr"]) * a, d, "dünkü kapanış günün dibinde"))
        slot["pending"] = None
    p = slot["pos"]
    if p and bar["l"] <= p["stop"]:
        ev.append(_close(slot, p["stop"] if p["opened"] == d else min(p["stop"], bar["o"]), d, "stop"))
    if complete:
        v = ibs(bar)
        want = ("exit" if v > rule["exit_above"] else None) if slot["pos"] else \
            ("entry" if v < rule["entry_below"] else None)
        slot["pending"] = want
        if want:
            ev.append(dict(type="signal", want=want, ibs=v, day=d))
    return ev


def step(slot, hist, bar, rule, complete):
    """One daily bar. hist: the completed bars before it. complete=False: the day is still going on; may be called
    again and again with the growing bar."""
    return (_turtle if rule["kind"] == "turtle" else _ibs)(slot, hist, bar, rule, complete)
