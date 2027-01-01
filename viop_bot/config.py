"""Settings: defaults from the design, deep-merged with the user's trader/config.json."""

import copy
import json

DEFAULTS = {
    "mode": "portfolio",             # portfolio: Turtle + IBS on daily bars | viop: the XU030 1-hour bot
    "portfolio": {
        "start_equity_tl": 200000, "risk_per_trade_pct": 1.5, "max_notional_pct": 100,
        "morning_time": "09:00", "card_time": "18:30", "target_days": 90, "claude_comment": True,
        "instruments": {
            "BTC": {"name": "Bitcoin", "yahoo": "BTC-USD", "session": "crypto", "rule": "turtle",
                    "cost_per_side_pct": 0.06, "carry_long_pct": 8.0},
            "ETH": {"name": "Ethereum", "yahoo": "ETH-USD", "session": "crypto", "rule": "turtle",
                    "cost_per_side_pct": 0.06, "carry_long_pct": 8.0},
            "SP500": {"name": "S&P 500", "yahoo": "ES=F", "session": "cme", "rule": "ibs",
                      "cost_per_side_pct": 0.015, "carry_long_pct": 2.5},
            "NASDAQ": {"name": "Nasdaq", "yahoo": "NQ=F", "session": "cme", "rule": "ibs",
                       "cost_per_side_pct": 0.015, "carry_long_pct": 2.5},
        },
        "rules": {
            "turtle": {"kind": "turtle", "entry_days": 20, "exit_days": 10, "stop_atr": 2.0, "atr_days": 20},
            "ibs": {"kind": "ibs", "entry_below": 0.10, "exit_above": 0.75, "stop_atr": 3.0, "atr_days": 20},
        },
    },
    "execution": "paper",            # paper | mt5_demo (v1: paper only)
    "price_source": "mt5",           # mt5 | yahoo
    "paper": {"start_equity_tl": 50000, "commission_per_side_pct": 0.05, "exchange_fee_pct": 0.004,
              "bsmv_pct_of_commission": 5, "slippage_ticks": 1},
    "account": {"live_trading_enabled": False},
    "contracts": {
        "XU030": {"mt5_prefix": "F_XU030", "yahoo": "XU030.IS", "trade": True, "name": "BIST 30 vadeli"},
        "GOLD": {"mt5_prefix": "F_XAUTRY", "yahoo": "GRAM_GOLD", "trade": False, "name": "Altın (gram TL) vadeli"},
        "USD": {"mt5_prefix": "F_USDTRY", "yahoo": "USDTRY=X", "trade": False, "name": "Dolar/TL vadeli"},
    },
    "contract_specs": {                # used only when MT5 cannot tell us (Yahoo mode)
        "XU030": {"multiplier": 10.0, "tick": 0.25},
        "GOLD": {"multiplier": 1.0, "tick": 0.01},
        "USD": {"multiplier": 1000.0, "tick": 0.0001},
    },
    "roll_days_before_expiry": 2,
    "mt5": {"server_utc_offset_hours": 3},
    "yahoo_delay_minutes": 15,
    "session": {"morning_report": "09:00", "first_entry": "10:30", "no_entries_after": "17:00",
                "flat_by": "17:55", "evaluate": "18:30"},
    "strategy": {"timeframe": "H1", "supertrend": [10, 3.0], "atr_period": 14, "min_wave": 2,
                 "engulf": "whole_wave", "open_tolerance": 0.0005, "stop_atr": 2.0, "target_atr": 4.0,
                 "breakeven_at_r": 1.0, "lock_after_r": 1.0, "lock_fraction": 0.5},
    "higher_timeframes": ["H4", "D1"],
    "bias": {"min_bias_confidence": 55, "require_daily_trend_agreement": True},
    "risk": {"risk_per_trade_tl": 2500, "max_daily_loss_tl": 5000, "max_trades_per_day": 2, "max_contracts": 1},
    "events": {"event_blackout_minutes": 30},
    # Risk iştahı: how much the bot does, by the morning's confidence. A neutral day goes to the board.
    "appetite": {"high_confidence": 75,
                 "high": {"max_trades": 2, "stop_atr": 2.0, "target_atr": 4.0},
                 "normal": {"max_trades": 1, "stop_atr": 2.0, "target_atr": 4.0},
                 "low": {"max_trades": 1, "stop_atr": 1.0, "target_atr": 2.0}},
    # Yönetim kurulu: on a neutral day a signal is debated by the bull, bear and risk desks (one Claude call).
    "board": {"enabled": True, "max_meetings_per_day": 3, "timeout_seconds": 180},
    "analyst": {"backend": "claude_code", "fallback": "technical", "claude_path": "", "claude_code_model": "",
                "claude_code_timeout_seconds": 300,
                "model": "claude-opus-5-5", "effort": "medium", "max_headlines": 60, "timeout_seconds": 60},
    "news_feeds": ["https://www.aa.com.tr/tr/rss/default?cat=ekonomi", "https://www.bloomberght.com/rss",
                   "https://www.haberturk.com/rss/ekonomi.xml"],
    "telegram": {"enabled": False},
    "office": {"port": 8765},
    "loop_seconds": 20,
    "test_days": 10,
    "state_dir": "trader/state",
}


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load_config(path=None):
    """Defaults, with the user's JSON file (if any) merged over them."""
    cfg = copy.deepcopy(DEFAULTS)
    if path:
        with open(path, encoding="utf-8-sig") as fh:
            _merge(cfg, json.load(fh))
    return cfg


def _hm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def validate(cfg):
    """Plain Turkish problems; an empty list means the settings are usable."""
    out = []
    st = cfg["strategy"]
    if st["stop_atr"] <= 0:
        out.append("strategy.stop_atr sıfırdan büyük olmalı")
    if st["target_atr"] <= 0:
        out.append("strategy.target_atr sıfırdan büyük olmalı")
    s = cfg["session"]
    try:
        if not _hm(s["first_entry"]) < _hm(s["no_entries_after"]) < _hm(s["flat_by"]):
            out.append("session: first_entry < no_entries_after < flat_by sırası bozuk")
    except (ValueError, KeyError):
        out.append("session saatleri SS:DD biçiminde olmalı")
    if cfg["execution"] not in ("paper", "mt5_demo"):
        out.append("execution 'paper' ya da 'mt5_demo' olmalı")
    for lvl in ("high", "normal", "low"):
        a = cfg["appetite"][lvl]
        if a["stop_atr"] <= 0 or a["target_atr"] <= 0 or a["max_trades"] < 0:
            out.append("appetite.%s: stop_atr ve target_atr sıfırdan büyük, max_trades negatif olmamalı" % lvl)
    if cfg["mode"] not in ("portfolio", "viop"):
        out.append("mode 'portfolio' ya da 'viop' olmalı")
    pf = cfg["portfolio"]
    if not 0 < pf["risk_per_trade_pct"] <= 5:
        out.append("portfolio.risk_per_trade_pct 0 ile 5 arasında olmalı")
    for k, r in pf["rules"].items():
        if r["stop_atr"] <= 0:
            out.append("portfolio.rules.%s.stop_atr sıfırdan büyük olmalı (stopsuz işlem yok)" % k)
    for k, i in pf["instruments"].items():
        if i.get("rule") not in pf["rules"] or i.get("session") not in ("crypto", "cme"):
            out.append("portfolio.instruments.%s: rule ya da session geçersiz" % k)
    if cfg["risk"]["max_contracts"] < 1:
        out.append("risk.max_contracts en az 1 olmalı")
    return out
