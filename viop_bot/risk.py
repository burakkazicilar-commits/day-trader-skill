"""GEÇER / ENGELLE before every paper entry. Reasons are short Turkish sentences."""

import math


def size_contracts(risk_tl, stop_points, multiplier, max_contracts):
    """Whole contracts whose loss at the stop fits risk_tl; 0 when even one does not."""
    per = stop_points * multiplier
    if per <= 0:
        return 0
    return max(0, min(int(max_contracts), int(math.floor(risk_tl / per))))


def _hm(s):
    h, m = s.split(":")
    return int(h), int(m)


def check_entry(ctx, cfg):
    if not ctx["trade_enabled"]:
        return False, "gölge kontrat: sadece kayıt, işlem yok"
    want = "up" if ctx["side"] > 0 else "down"
    b = ctx["bias"] or {}
    if ctx.get("mode", "net") == "board":
        if b.get("direction") not in (None, "neutral"):
            return False, "kurul yalnızca nötr günlerde toplanır"
    else:
        if b.get("direction") != want:
            return False, "günlük yön (%s) bu işlemle uyuşmuyor" % b.get("direction", "yok")
        if b.get("confidence", 0) < cfg["bias"]["min_bias_confidence"]:
            return False, "günlük yön güveni düşük (%s)" % b.get("confidence", 0)
    if not ctx["htf_ok"]:
        return False, "üst zaman dilimleri aynı yönde değil"
    now, s = ctx["now"], cfg["session"]
    if (now.hour, now.minute) < _hm(s["first_entry"]) or (now.hour, now.minute) > _hm(s["no_entries_after"]):
        return False, "giriş saati dışında"
    win = cfg["events"]["event_blackout_minutes"] * 60
    for ev in ctx.get("events") or []:
        if abs((now - ev).total_seconds()) <= win:
            return False, "önemli veri saatine yakın (%s)" % ev.strftime("%H:%M")
    card = ctx["day_card"] or {}
    if card.get("net_tl", 0.0) <= -cfg["risk"]["max_daily_loss_tl"]:
        return False, "günlük zarar limiti doldu"
    if card.get("trades", 0) >= cfg["risk"]["max_trades_per_day"]:
        return False, "günlük işlem sayısı doldu"
    if "max_trades" in ctx and ctx.get("contract_trades", card.get("trades", 0)) >= ctx["max_trades"]:
        return False, "bugünkü risk iştahına göre işlem sayısı doldu (%d)" % ctx["max_trades"]
    if any(p.get("symbol") == ctx["symbol"] for p in ctx.get("open_positions") or []):
        return False, "bu kontratta zaten açık pozisyon var"
    if ctx["contracts"] < 1:
        return False, "1 kontratın stop riski bile işlem başı risk sınırını aşıyor"
    return True, "GEÇER"
