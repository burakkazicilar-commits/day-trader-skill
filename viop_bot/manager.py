"""Adım 8: keep the profit, cut the loss. The stop only ever moves in the trader's favour."""


def next_stop(side, entry, stop, initial_risk_pts, peak_fav_pts, st_cfg):
    """peak_fav_pts: best favourable move since entry, in price points (>= 0)."""
    r = float(initial_risk_pts)
    new = stop
    if r > 0 and peak_fav_pts >= float(st_cfg["breakeven_at_r"]) * r:
        new = entry
    if r > 0 and peak_fav_pts >= float(st_cfg["lock_after_r"]) * r:
        new = entry + side * float(st_cfg["lock_fraction"]) * peak_fav_pts
    if side > 0:
        return max(stop, new)
    return min(stop, new)


def _hm(s):
    h, m = s.split(":")
    return int(h), int(m)


def should_flatten(now, session_cfg):
    h, m = _hm(session_cfg["flat_by"])
    return (now.hour, now.minute) >= (h, m)
