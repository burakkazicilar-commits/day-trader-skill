"""Yönetim kurulu: on a day the morning report called neutral, a strategy signal is debated by three desks
(bull, bear, risk) in one Claude call. The rule is applied here, not by Claude:
  the risk desk says no -> no trade; at least 2 of 3 say yes -> the trade opens at low appetite;
  otherwise, or when the board cannot meet (no Claude, usage limit, bad answer), it is a shadow trade:
  written to a separate paper ledger so the 2-week test shows what the board's "no" cost or saved."""

import json

MEMBERS = (("bull", "Boğa masası"), ("bear", "Ayı masası"), ("risk", "Risk masası"))
_VOTE = {"type": "object", "properties": {"vote": {"type": "string", "enum": ["evet", "hayır"]},
                                          "reason": {"type": "string"}},
         "required": ["vote", "reason"], "additionalProperties": False}
SCHEMA = {"type": "object",
          "properties": {"bull": _VOTE, "bear": _VOTE, "risk": _VOTE, "summary": {"type": "string"}},
          "required": ["bull", "bear", "risk", "summary"], "additionalProperties": False}

SYSTEM = """Sen Borsa İstanbul VİOP'ta işlem yapan bir masanın yönetim kurulusun. Üç üye var:
- Boğa masası (bull): yükseliş lehine kanıtları savunur.
- Ayı masası (bear): düşüş lehine kanıtları savunur.
- Risk masası (risk): haber ve veri saatlerine, günün kâr/zararına, oynaklığa ve üst zaman dilimlerine bakar;
  emin değilse "hayır" der.
Sabah analizi bugün bu kontrat için yönü "nötr" buldu. Şimdi stratejiden bir sinyal geldi (Süper Trend yönünde
trende ters dalga ve dalgayı yutan mum). İşlem açılırsa düşük iştahla açılacak: 1 kontrat, stop 1 ATR, hedef 2 ATR.
Her üye bu işlemin açılmasına "evet" ya da "hayır" oy versin ve tek cümlelik, verideki somut bilgilere dayanan
Türkçe bir gerekçe yazsın. summary: kurulun kararını 1-2 cümleyle özetle. Yalnızca verilen bilgilere dayan,
bilmediğin bir haberi uydurma. Bu bir yatırım tavsiyesi değildir."""


def _valid(d):
    if not isinstance(d, dict) or not isinstance(d.get("summary", ""), str):
        return False
    for k, _ in MEMBERS:
        v = d.get(k)
        if not isinstance(v, dict) or v.get("vote") not in ("evet", "hayır") or not isinstance(v.get("reason"), str):
            return False
    return True


def decide(votes):
    if votes["risk"]["vote"] != "evet":
        return "shadow", "Risk masası hayır dedi"
    yes = sum(1 for k, _ in MEMBERS if votes[k]["vote"] == "evet")
    if yes >= 2:
        return "enter", "%d/3 evet: işlem düşük iştahla açılır" % yes
    return "shadow", "%d/3 evet: çoğunluk yok" % yes


def convene(info, cfg, ask):
    """info: what the board sees (symbol, side, prices, trends, morning notes, events, day so far).
    ask(system, text, schema) -> dict; any error means the board could not meet."""
    text = "Sinyal ve piyasa durumu (JSON):\n%s" % json.dumps(info, ensure_ascii=False, default=str)
    try:
        votes = ask(SYSTEM, text, SCHEMA)
    except Exception as e:  # noqa: BLE001
        return {"decision": "shadow", "why": "kurul toplanamadı (%s: %s)" % (type(e).__name__, str(e)[:120]),
                "votes": None, "summary": ""}
    if not _valid(votes):
        return {"decision": "shadow", "why": "kurul toplanamadı (cevap beklenen biçimde değil)", "votes": None,
                "summary": ""}
    d, why = decide(votes)
    return {"decision": d, "why": why, "votes": {k: votes[k] for k, _ in MEMBERS},
            "summary": votes.get("summary", "")}
