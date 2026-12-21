"""Adım 3-4: Claude reads the context, calendar and headlines and gives each contract a daily direction.

Backends (config analyst.backend):
  claude_code: the user's own Claude Code (`claude -p`), signed in with their Pro/Max subscription. API keys are
               removed from its environment so the subscription, not API billing, is used.
  api:         the Claude API (ANTHROPIC_API_KEY), billed per use.
  none:        no Claude; the daily trend alone gives the direction.
When Claude cannot answer (not installed, signed out, usage limit, bad answer), analyst.fallback "technical" uses the
daily trend for that day; "none" makes the day neutral (no trades)."""

import json
import os
import shutil
import subprocess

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


TECH_CONFIDENCE = 60


def _technical(context, error=None, backend="none"):
    out = {"summary": "Claude'suz: yön yalnızca günlük trendden belirlendi; haberler değerlendirilmedi."}
    for k in KEYS:
        tr = (context.get(k) or {}).get("daily_trend")
        d = "up" if tr == 1 else "down" if tr == -1 else "neutral"
        out[k] = {"direction": d, "confidence": TECH_CONFIDENCE if d != "neutral" else 0,
                  "reasons": ["günlük trend (Süper Trend) %s" % ("yukarı" if tr == 1 else "aşağı")] if tr in (1, -1)
                  else [], "risk_times": []}
    out["_meta"] = {"model": None, "ok": backend == "none", "error": error, "fallback": backend != "none",
                    "backend": "technical"}
    return out


def find_claude(cfg):
    p = cfg["analyst"].get("claude_path") or shutil.which("claude")
    if not p:
        guess = os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe")
        p = guess if os.path.exists(guess) else None
    return p


def _run(cmd, stdin, env, timeout):
    r = subprocess.run(cmd, input=stdin, env=env, timeout=timeout, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    return r.returncode, r.stdout


def _from_text(text):
    t = (text or "").strip()
    i, j = t.find("{"), t.rfind("}")
    return json.loads(t[i:j + 1]) if i >= 0 and j > i else None


def ask_claude_code(system, text, schema, cfg, runner=None, timeout=None,
                    instruction="Aşağıdaki verilere göre şemaya uygun JSON ver."):
    """One headless Claude Code call with the user's subscription; returns the parsed JSON object."""
    a = cfg["analyst"]
    runner = runner or _run
    path = find_claude(cfg)
    if not path and runner is _run:
        raise FileNotFoundError("Claude Code bulunamadı (kurulu değil ya da PATH'te yok)")
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    cmd = [path or "claude", "-p", instruction, "--output-format", "json", "--tools", "",
           "--json-schema", json.dumps(schema, ensure_ascii=False), "--system-prompt", system,
           "--no-session-persistence"]
    if a.get("claude_code_model"):
        cmd += ["--model", a["claude_code_model"]]
    code, out = runner(cmd, text, env, timeout or a.get("claude_code_timeout_seconds", 300))
    try:
        res = json.loads(out)
    except ValueError:
        raise RuntimeError("Claude Code cevabı okunamadı (çıkış kodu %s): %s" % (code, (out or "")[:200]))
    if res.get("is_error"):
        raise RuntimeError("Claude Code: %s" % str(res.get("result"))[:200])
    data = res.get("structured_output")
    if data is None:
        data = _from_text(res.get("result"))
    return data


def _claude_code(context, events, headlines, cfg, runner):
    a = cfg["analyst"]
    data = ask_claude_code(SYSTEM, _prompt(context, events, headlines, a.get("max_headlines", 60)), SCHEMA, cfg,
                           runner, instruction="Aşağıdaki verilere göre bugünün analizini şemaya uygun JSON olarak ver.")
    return data, "claude-code"


def ask_api(system, text, schema, cfg, client=None):
    a = cfg["analyst"]
    client = client or _client(cfg)
    resp = client.beta.messages.create(
        model=a["model"], max_tokens=8000, system=system, messages=[{"role": "user", "content": text}],
        output_config={"effort": a.get("effort", "medium"), "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError("Claude cevabı tamamlanmadı (%s)" % resp.stop_reason)
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


def make_ask(cfg, client=None, runner=None, timeout=None):
    """ask(system, text, schema) for the configured backend, or None when Claude is not used."""
    backend = "api" if client is not None else cfg["analyst"].get("backend", "claude_code")
    if backend == "none":
        return None
    if backend == "api":
        return lambda system, text, schema: ask_api(system, text, schema, cfg, client)
    return lambda system, text, schema: ask_claude_code(system, text, schema, cfg, runner, timeout)


def _client(cfg):
    import anthropic
    return anthropic.Anthropic(timeout=float(cfg["analyst"].get("timeout_seconds", 60)), max_retries=2)


def _fail(context, error, model, cfg, backend):
    if cfg["analyst"].get("fallback", "technical") == "technical":
        return _technical(context, error, backend)
    out = _neutral(error, model)
    out["_meta"]["backend"] = backend
    return out


def analyze(context, events, headlines, cfg, client=None, runner=None):
    a = cfg["analyst"]
    backend = "api" if client is not None else a.get("backend", "claude_code")
    if backend == "none":
        return _technical(context)
    if backend == "claude_code":
        try:
            data, model = _claude_code(context, events, headlines, cfg, runner or _run)
        except Exception as e:  # noqa: BLE001
            return _fail(context, "%s: %s" % (type(e).__name__, e), "claude-code", cfg, backend)
        if not _valid(data):
            return _fail(context, "cevap beklenen biçimde değil", model, cfg, backend)
        for k in KEYS:
            data[k]["confidence"] = max(0, min(100, data[k]["confidence"]))
        data["_meta"] = {"model": model, "ok": True, "error": None, "fallback": False, "backend": backend}
        return data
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
            return _fail(context, "Claude analizi reddetti", model, cfg, "api")
        if resp.stop_reason == "max_tokens":
            return _fail(context, "cevap yarıda kesildi", model, cfg, "api")
        text = next(b.text for b in resp.content if b.type == "text")
        data = json.loads(text)
    except Exception as e:  # noqa: BLE001
        return _fail(context, "%s: %s" % (type(e).__name__, e), model, cfg, "api")
    if not _valid(data):
        return _fail(context, "cevap beklenen biçimde değil", model, cfg, "api")
    for k in KEYS:
        data[k]["confidence"] = max(0, min(100, data[k]["confidence"]))
    data["_meta"] = {"model": getattr(resp, "model", model), "ok": True, "error": None, "fallback": False,
                     "backend": "api"}
    return data
