# -*- coding: utf-8 -*-
"""Ҳақиқий Claude LLM клиенти: Claude Code CLI ('claude -p') орқали, ОБУНА билан (API калит ишлатилмайди).

Хавфсизлик:
- LLM'га ҳеч қандай инструмент берилмайди (--tools ""): у файл ўқий олмайди, команда ишга туширмайди, тармоққа чиқмайди.
- MCP серверлар ва фойдаланувчи созламалари (hooks, plugins) ўчирилган, сессия сақланмайди.
- ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN муҳитдан олиб ташланади: пуллик API'га тушиб қолиш мумкин эмас.
- Ҳар бир чақирув ўзгармас (ҳеш занжирли) 'llm_calls' журналига ёзилади: бу ҳақиқий LLM ишлаганининг исботи.
- LLM чиқиши ИШОНЧСИЗ маълумот: уни агент коди текширади, қарорлар (тасдиқ, статус, чиқариш) кодда қолади.
"""
import glob
import datetime
import json
import os
import re
import subprocess
import time
from pathlib import Path

from . import core


class LLMError(core.ToolUnavailable):
    pass


def find_claude():
    env = os.environ.get("AICO_CLAUDE_BIN")
    if env and Path(env).exists():
        return env
    la = os.environ.get("LOCALAPPDATA", "")
    cands = glob.glob(os.path.join(la, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe"))
    cands += glob.glob(os.path.join(la, "Microsoft", "WinGet", "Packages", "Anthropic.ClaudeCode*", "claude.exe"))

    def ver(p):
        m = re.search(r"claude-code[\\/]([\d.]+)[\\/]", p)
        return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)
    for p in sorted(cands, key=ver, reverse=True):
        try:
            r = subprocess.run([p, "--version"], capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and "Claude Code" in r.stdout:
                return p
        except Exception:
            continue
    return None


def extract_json(text):
    """Матндан биринчи тўлиқ JSON объектни ажратиб олади (``` белгилари бўлса, олиб ташлайди)."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b < a:
        raise LLMError("LLM жавобида JSON топилмади")
    try:
        return json.loads(t[a:b + 1])
    except json.JSONDecodeError as e:
        raise LLMError("LLM JSON'и яроқсиз: %s" % e)


class LLMClient:
    def __init__(self, store, workdir, models=None, timeout=300, cache=False, max_calls_per_hour=None,
                 cache_ttl_hours=24):
        self.store = store
        self.workdir = Path(workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.bin = find_claude()
        self.timeout = timeout
        self.models = {"writer": "sonnet", "reviewer": "sonnet", "ceo": "sonnet"}
        if models:
            self.models.update(models)
        self.calls = 0
        self.last_call_id = None
        self.cache = cache                      # бир хил промпт қайта юборилмайди (узилишдан кейин ҳам)
        self.cache_ttl = cache_ttl_hours
        self.max_calls_per_hour = max_calls_per_hour   # обуна лимитини асраш учун чегара
        self.cache_hits = 0

    def calls_last_hour(self):
        since = core.now() - datetime.timedelta(hours=1)
        return sum(1 for c in self.store.read_log("llm_calls")
                   if not c.get("cached") and core.parse_iso(c["ts"]) >= since)

    def _cache_key(self, model, system, user):
        return core.chash({"m": model, "s": system, "u": user})[:32]

    def available(self):
        return self.bin is not None

    def complete(self, agent, task_id, system, user, role="writer"):
        if not self.bin:
            raise LLMError("Claude Code CLI топилмади")
        model = self.models.get(role, "sonnet")
        ckey = self._cache_key(model, system, user)
        if self.cache:
            with self.store._lock:
                hit = self.store._read_json("llm_cache.json", {}).get(ckey)
            if hit and core.now() - core.parse_iso(hit["ts"]) < datetime.timedelta(hours=self.cache_ttl):
                self.last_call_id = self.store.next_id("L", 4)
                self.cache_hits += 1
                self.store._append("llm_calls", {
                    "call_id": self.last_call_id, "ts": core.iso(), "agent": agent, "task_id": task_id,
                    "role": role, "ok": True, "cached": True, "cached_from": hit["call_id"],
                    "prompt_sha256": ckey[:16], "response": hit["response"],
                    "models_used": hit.get("models_used"), "session_id": hit.get("session_id"),
                    "api_key_source": hit.get("api_key_source")})
                return hit["response"]
        if self.max_calls_per_hour is not None and self.calls_last_hour() >= self.max_calls_per_hour:
            raise LLMError("Соатлик LLM лимити тўлди (%d). Обунани асраш учун чақирув қилинмади; кейинроқ қайта уриниб кўринг."
                           % self.max_calls_per_hour)
        cmd = [self.bin, "-p", "--output-format", "json", "--model", model,
               "--system-prompt", system, "--tools", "", "--no-session-persistence",
               "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", ""]
        env = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                            "CLAUDE_CODE_USE_VERTEX")}
        t0 = time.time()
        self.last_call_id = self.store.next_id("L", 4)
        rec = {"call_id": self.last_call_id, "ts": core.iso(), "agent": agent, "task_id": task_id,
               "model_requested": model, "role": role,
               "prompt_sha256": core.chash({"s": system, "u": user})[:16],
               "system_prompt": system, "prompt": user}
        try:
            p = subprocess.run(cmd, input=user, capture_output=True, text=True, encoding="utf-8",
                               timeout=self.timeout, cwd=str(self.workdir), env=env)
            data = json.loads(p.stdout) if p.stdout.strip().startswith("{") else {}
            if p.returncode != 0 or data.get("is_error") or "result" not in data:
                raise LLMError("CLI хатоси (код %s): %s" % (p.returncode, (data.get("result") or p.stderr or p.stdout)[:300]))
            usage = data.get("usage", {}) or {}
            rec.update({
                "ok": True, "response": data["result"], "session_id": data.get("session_id"),
                "models_used": sorted((data.get("modelUsage") or {}).keys()),
                "duration_ms_cli": data.get("duration_ms"), "duration_s_wall": round(time.time() - t0, 1),
                "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
                "cache_read_tokens": usage.get("cache_read_input_tokens"),
                "cost_usd_reported": data.get("total_cost_usd"), "num_turns": data.get("num_turns"),
                "api_key_source": data.get("apiKeySource"),
            })
            self.store._append("llm_calls", rec)
            self.calls += 1
            if self.cache:
                with self.store._lock:
                    c = self.store._read_json("llm_cache.json", {})
                    c[ckey] = {"ts": core.iso(), "call_id": rec["call_id"], "response": data["result"],
                               "models_used": rec["models_used"], "session_id": rec["session_id"],
                               "api_key_source": rec["api_key_source"]}
                    self.store._write_json("llm_cache.json", c)
            return data["result"]
        except subprocess.TimeoutExpired:
            rec.update({"ok": False, "error": "timeout", "duration_s_wall": round(time.time() - t0, 1)})
            self.store._append("llm_calls", rec)
            raise LLMError("LLM %d сония ичида жавоб бермади" % self.timeout)
        except LLMError as e:
            rec.update({"ok": False, "error": str(e), "duration_s_wall": round(time.time() - t0, 1)})
            self.store._append("llm_calls", rec)
            raise

    def complete_json(self, agent, task_id, system, user, role="writer", retries=1):
        """JSON талаб қилади; яроқсиз бўлса, бир марта қайта сўрайди."""
        last = None
        for i in range(retries + 1):
            txt = self.complete(agent, task_id, system, user if i == 0 else
                                user + "\n\nЭСЛАТМА: олдинги жавобинг яроқсиз JSON эди. ФАҚАТ битта тўғри JSON объект қайтар.",
                                role)
            try:
                return extract_json(txt)
            except LLMError as e:
                last = e
        raise last
