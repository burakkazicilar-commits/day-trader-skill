"""Adım 7: the day's general direction. Claude's call is kept only when the daily trend agrees and the
confidence is high enough; otherwise the day is neutral for that contract and no trade opens."""

ARROW = {"up": "↑ Yükseliş", "down": "↓ Düşüş", "neutral": "→ Nötr"}
NAMES = {"XU030": "XU030", "GOLD": "Altın", "USD": "Dolar"}


def final_bias(analysis, context, cfg):
    out = {}
    need = cfg["bias"]["min_bias_confidence"]
    for k, a in analysis.items():
        if k.startswith("_") or not isinstance(a, dict) or "direction" not in a:
            continue
        d, c = a["direction"], a.get("confidence", 0)
        trend = (context.get(k) or {}).get("daily_trend")
        if d == "neutral":
            why = "Claude nötr dedi"
        elif c < need:
            d, why = "neutral", "güven düşük (%d < %d)" % (c, need)
        elif cfg["bias"].get("require_daily_trend_agreement", True) and trend != (1 if d == "up" else -1):
            d, why = "neutral", "günlük trend ters yönde"
        else:
            why = "Claude ve günlük trend aynı yönde"
        out[k] = {"direction": d, "confidence": c, "why": why}
    return out


def _conf(c):
    return "yüksek" if c >= 75 else "orta" if c >= 55 else "düşük"


def render_morning_report(bias, analysis, events, date, cfg):
    lines = ["SABAH RAPORU · %s" % date.strftime("%d.%m.%Y")]
    meta = analysis.get("_meta", {})
    if meta.get("fallback"):
        lines.append("⚠ Claude analizi alınamadı (%s): yön bugün yalnızca günlük trendden belirlendi." % meta.get("error"))
    elif meta.get("backend") == "technical":
        lines.append("Claude'suz mod: yön yalnızca günlük trendden belirlendi.")
    elif not meta.get("ok"):
        lines.append("⚠ Claude analizi alınamadı (%s): bugün işlem yok." % meta.get("error"))
    for k, b in bias.items():
        a = analysis.get(k, {})
        lines.append("%-6s %s (güven: %s, %d)  %s" % (NAMES.get(k, k), ARROW[b["direction"]], _conf(b["confidence"]),
                                                     b["confidence"], b["why"]))
        for r in a.get("reasons", [])[:3]:
            lines.append("        · %s" % r)
        if not cfg["contracts"].get(k, {}).get("trade", False):
            lines.append("        (gölge: işlem yok, sadece kayıt)")
        else:
            from .appetite import plan
            ap = plan(b, cfg)
            if ap["level"] in ("high", "normal"):
                lines.append("        Risk iştahı: %s (günde en fazla %d işlem, stop %g ATR, hedef %g ATR)" % (
                    ap["label"], ap["max_trades"], ap["stop_atr"], ap["target_atr"]))
            elif ap["level"] == "board":
                low = plan(b, cfg, board=True)
                lines.append("        Risk iştahı: %s (onaylarsa 1 işlem, stop %g ATR, hedef %g ATR)" % (
                    ap["label"], low["stop_atr"], low["target_atr"]))
            else:
                lines.append("        Risk iştahı: Kapalı (bugün işlem yok)")
    for e in events:
        lines.append("⚠ %s %s: saatin 30 dk öncesi ve sonrası yeni işlem yok" % (e["time"].strftime("%H:%M"), e["name"]))
    if analysis.get("summary"):
        lines.append("")
        lines.append(analysis["summary"])
    lines.append("")
    lines.append("Kâğıt işlem: gerçek emir gönderilmez. Yatırım tavsiyesi değildir.")
    return "\n".join(lines)
