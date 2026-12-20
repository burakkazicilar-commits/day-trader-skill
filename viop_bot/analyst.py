"""Adım 3-4: Claude reads the context, calendar and headlines and gives each contract a daily direction.

Any failure (no key, timeout, refusal, bad JSON) gives "neutral" for every contract, and the bot then opens
no trade that day. The API key comes from the environment (ANTHROPIC_API_KEY or an `ant auth login` profile)."""

import json

KEYS = ("XU030", "GOLD", "USD")
DIRS = ("up", "down", "neutral")

_ONE = {
    "type": "object",
    "properties": {
        "direction": {"type": "string", "enum": list(DIRS)},
        "confidence": {"type": "integer"},
        "reasons": {"type": "array", "items": {"type": "string"}},
        "risk_times": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["direction", "confidence", "reasons", "risk_times"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": dict({"summary": {"type": "string"}}, **{k: _ONE for k in KEYS}),
    "required": ["summary"] + list(KEYS),
    "additionalProperties": False,
}

SYSTEM = """Sen Borsa İstanbul VİOP için sabah analizi yapan bir piyasa analistisin. Sana BIST 30 endeks vadelisi
(XU030), gram altın vadelisi (GOLD) ve dolar/TL vadelisi (USD) için önceki gün verileri, günlük ve 4 saatlik trend,
gece dünya piyasalarının hareketi, günün ekonomik takvimi ve son 24 saatin haber başlıkları verilecek.

Her kontrat için bugünün gün içi yönünü tahmin et: "up", "down" ya da "neutral". confidence 0-100 arası bir sayı
olsun; kanıt zayıfsa ya da işaretler çelişiyorsa düşük ver ve "neutral" de. Emin olmadığın günlerde "neutral"
demek doğru cevaptır. reasons: en fazla 4 kısa Türkçe gerekçe, verideki somut bilgilere dayansın. risk_times:
yeni işlem açmanın riskli olduğu saatler ("14:00 TCMB" gibi). summary: piyasanın 2-3 cümlelik Türkçe özeti.
Bu bir yatırım tavsiyesi değildir; yalnızca verilen bilgilere dayan, bilmediğin bir haberi uydurma."""


def _neutral(error, model):
    out = {k: {"direction": "neutral", "confidence": 0, "reasons": [], "risk_times": []} for k in KEYS}
    out["summary"] = ""
    out["_meta"] = {"model": model, "ok": False, "error": error}
    return out


def _valid(d):
    if not isinstance(d, dict) or not isinstance(d.get("summary"), str):
        return False
    for k in KEYS:
        x = d.get(k)
        if not isinstance(x, dict) or x.get("direction") not in DIRS or not isinstance(x.get("confidence"), int):
            return False
        if not isinstance(x.get("reasons"), list) or not isinstance(x.get("risk_times"), list):
            return False
    return True


def _prompt(context, events, headlines, limit):
    ev = [{"saat": e["time"].strftime("%H:%M"), "olay": e["name"], "önem": e.get("importance")} for e in events]
    hl = [{"başlık": h["title"], "özet": h.get("summary", "")[:200]} for h in headlines[:limit]]
    return ("Piyasa durumu (JSON):\n%s\n\nBugünün takvimi:\n%s\n\nSon 24 saatin haberleri:\n%s"
            % (json.dumps(context, ensure_ascii=False, default=str), json.dumps(ev, ensure_ascii=False),
               json.dumps(hl, ensure_ascii=False)))


def _client(cfg):
    import anthropic
    return anthropic.Anthropic(timeout=float(cfg["analyst"].get("timeout_seconds", 60)), max_retries=2)


def analyze(context, events, headlines, cfg, client=None):
    a = cfg["analyst"]
    model = a["model"]
    try:
        client = client or _client(cfg)
        resp = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM,
            messages=[{"role": "user", "content": _prompt(context, events, headlines, a.get("max_headlines", 60))}],
            output_config={"effort": a.get("effort", "medium"), "format": {"type": "json_schema", "schema": SCHEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            return _neutral("Claude analizi reddetti", model)
        if resp.stop_reason == "max_tokens":
            return _neutral("cevap yarıda kesildi", model)
        text = next(b.text for b in resp.content if b.type == "text")
        data = json.loads(text)
    except Exception as e:  # noqa: BLE001  (any failure means: no direction today)
        return _neutral("%s: %s" % (type(e).__name__, e), model)
    if not _valid(data):
        return _neutral("cevap beklenen biçimde değil", model)
    for k in KEYS:
        data[k]["confidence"] = max(0, min(100, data[k]["confidence"]))
    data["_meta"] = {"model": getattr(resp, "model", model), "ok": True, "error": None}
    return data
