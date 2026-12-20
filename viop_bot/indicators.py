"""ATR (Wilder) and Supertrend on closed bars."""


def atr(bars, n=14):
    out, a = [], None
    for i, x in enumerate(bars):
        tr = x["h"] - x["l"] if i == 0 else max(x["h"], bars[i - 1]["c"]) - min(x["l"], bars[i - 1]["c"])
        a = tr if a is None else (a * (n - 1) + tr) / n
        out.append(a)
    return out


def supertrend(bars, n=10, m=3.0):
    """+1 (up) / -1 (down) per bar. Bands carry like the common TradingView definition; starts at +1."""
    if not bars:
        return []
    av = atr(bars, n)
    out, d = [], 1
    up_band = dn_band = None
    for i, x in enumerate(bars):
        hl2 = (x["h"] + x["l"]) / 2
        ub, lb = hl2 + m * av[i], hl2 - m * av[i]
        if i == 0:
            up_band, dn_band = ub, lb
            out.append(1)
            continue
        pc = bars[i - 1]["c"]
        up_band = ub if (ub < up_band or pc > up_band) else up_band
        dn_band = lb if (lb > dn_band or pc < dn_band) else dn_band
        if d == 1 and x["c"] < dn_band:
            d = -1
        elif d == -1 and x["c"] > up_band:
            d = 1
        out.append(d)
    return out
