"""Risk iştahı: how much the bot may do today in one contract, from the morning direction and its confidence.

  high   (direction clear, confidence >= appetite.high_confidence): up to 2 trades, stop 2 ATR, target 4 ATR
  normal (direction clear, confidence below that):                  1 trade,  stop 2 ATR, target 4 ATR
  board  (neutral day): a signal is taken to the board; if it says yes, the trade runs at "low" appetite
  low    (board approved): 1 trade, stop 1 ATR, target 2 ATR (one contract cannot be halved, so the stop is)
  off    (neutral day, board disabled): no trades
"""

LABELS = {"high": "Yüksek", "normal": "Normal", "low": "Düşük (kurul onaylı)",
          "board": "Nötr: sinyal gelirse kurul toplanır", "off": "Kapalı"}


def plan(bias, cfg, board=False):
    ap = cfg["appetite"]
    b = bias or {}
    if board:
        lvl = "low"
    elif b.get("direction") not in ("up", "down"):
        lvl = "board" if cfg["board"].get("enabled", True) else "off"
    elif b.get("confidence", 0) >= ap["high_confidence"]:
        lvl = "high"
    else:
        lvl = "normal"
    base = ap["low"] if lvl in ("low", "board") else ap.get(lvl, {"max_trades": 0, "stop_atr": 0, "target_atr": 0})
    if lvl == "off":
        base = {"max_trades": 0, "stop_atr": 0, "target_atr": 0}
    return dict(level=lvl, label=LABELS[lvl], max_trades=int(base["max_trades"]), stop_atr=float(base["stop_atr"]),
                target_atr=float(base["target_atr"]), direction=b.get("direction", "neutral"),
                confidence=b.get("confidence", 0))
