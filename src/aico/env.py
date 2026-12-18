# -*- coding: utf-8 -*-
"""Тест муҳитини йиғиш: ҳар бир сценарий учун алоҳида тоза 'sandbox' папка."""
import datetime
import json
import shutil
from pathlib import Path

from . import core
from .agents import ContentAgent, Ctx, MarketingHead, QualificationAgent, SalesHead
from .bus import Bus
from .ceo import CEO
from .gate import Gate, LeadVault
from .kb import KnowledgeBase
from .storage import Store
from .tools import FakeTrendTool, ToolRegistry

BASE = Path(__file__).resolve().parents[2]
RUN_ID = datetime.datetime.now().strftime("run_%Y%m%d_%H%M%S")


class Env:
    pass


def cleanup_old_runs():
    """Эски тест папкаларини ўчиришга уринади (OneDrive қулфлаши мумкин, шунда ўтказиб юборилади)."""
    root = BASE / "runtime"
    if not root.exists():
        return
    for child in root.iterdir():
        if child.is_dir() and child.name != RUN_ID and (child.name.startswith("run_") or child.name.startswith("mut_")):
            shutil.rmtree(child, ignore_errors=True)


MODE = {"value": "stub"}   # "stub" (қоидали симуляция) ёки "llm" (ҳақиқий Claude)


def build_env(sid, kb_extra=None, mode=None, base_dir=None, llm_budget=None, data_dir=None):
    mode = mode or MODE["value"]
    core.set_clock(None)
    if not core.TEST_MODE:
        return _build_real(mode, base_dir, data_dir, llm_budget)
    persist = base_dir is not None      # панел: мавжуд иш папкасини тозаламайди, давом эттиради
    sandbox = Path(base_dir) if persist else BASE / "runtime" / RUN_ID / sid
    store = Store(sandbox) if persist else Store.reset(sandbox)
    if persist:
        store.repair_logs()
    if not (persist and (sandbox / "kb.json").exists()):
        shutil.copy(BASE / "policy" / "policy.json", sandbox / "policy.json")
        shutil.copy(BASE / "test_data" / "leads.json", sandbox / "leads.json")
        kb_data = json.loads((BASE / "kb" / "kb.json").read_text(encoding="utf-8"))
        if kb_extra:
            kb_data["entries"].extend(kb_extra)
        (sandbox / "kb.json").write_text(json.dumps(kb_data, ensure_ascii=False, indent=2), encoding="utf-8")

    e = Env()
    e.sandbox, e.store = sandbox, store
    e.kb = KnowledgeBase(sandbox / "kb.json")
    e.gate = Gate(store, sandbox / "policy.json")
    e.vault = LeadVault(sandbox / "leads.json", e.gate)
    e.tools = ToolRegistry(store)
    e.trend = FakeTrendTool()
    e.tools.register("trend_lookup", e.trend)
    ctx = Ctx(store, e.kb, e.vault, e.tools)
    e.mode, e.llm = mode, None
    e.bus = Bus(store)
    if mode == "llm":
        from .llm import LLMClient
        from .llm_agents import (LLMContentAgent, LLMCEO, LLMMarketingHead, LLMQualificationAgent,
                                 LLMSalesHead)
        import tempfile
        e.llm = LLMClient(store, Path(tempfile.gettempdir()) / "aico_llm_cwd", cache=persist,
                          max_calls_per_hour=llm_budget)
        if not e.llm.available():
            raise core.ToolUnavailable("Claude Code CLI топилмади: LLM режими ишламайди")
        e.content, e.qual = LLMContentAgent(ctx, e.llm), LLMQualificationAgent(ctx, e.llm)
        e.mhead, e.shead = LLMMarketingHead(ctx, e.llm), LLMSalesHead(ctx, e.llm)
        for a in (e.content, e.qual, e.mhead, e.shead):
            e.bus.register(a.name, a.handle)
        e.ceo = LLMCEO(store, e.kb, e.gate, e.bus, e.tools, e.vault, e.llm)
    else:
        e.content, e.qual = ContentAgent(ctx), QualificationAgent(ctx)
        e.mhead, e.shead = MarketingHead(ctx), SalesHead(ctx)
        for a in (e.content, e.qual, e.mhead, e.shead):
            e.bus.register(a.name, a.handle)
        e.ceo = CEO(store, e.kb, e.gate, e.bus, e.tools, e.vault)
    return e


def _build_real(mode, base_dir, data_dir, llm_budget):
    """REAL: ҳақиқий бизнес маълумоти (real/data), алоҳида иш папкаси, фақат ҳақиқий LLM, сохта инструментсиз."""
    from .real_data import ensure_real_data
    if mode != "llm":
        raise core.PolicyViolation("REAL режими фақат ҳақиқий LLM агентлари билан ишлайди (симуляция рад этилди)",
                                   code="real_requires_llm")
    if base_dir is None or data_dir is None:
        raise core.PolicyViolation("REAL режими учун иш папкаси ва маълумот папкаси кўрсатилиши шарт", code="real_paths")
    sandbox, data = Path(base_dir).resolve(), Path(data_dir).resolve()
    if sandbox == data or sandbox in data.parents or data in sandbox.parents:
        raise core.PolicyViolation("Иш папкаси ва маълумот папкаси бир-бирининг ичида бўлмаслиги керак", code="real_paths")
    for p in (sandbox, data):
        if "runtime" in p.parts and "real" not in p.parts:
            raise core.PolicyViolation("REAL папкаси TEST 'runtime' ичида бўлмаслиги керак", code="mode_mix")
    store = Store(sandbox)
    store.repair_logs()
    ensure_real_data(data, BASE / "policy" / "policy.json")
    e = Env()
    e.sandbox, e.store, e.data_dir = sandbox, store, data
    e.kb = KnowledgeBase(data / "kb.json")
    e.gate = Gate(store, data / "policy.json")
    e.vault = LeadVault(data / "leads.json", e.gate)
    e.tools = ToolRegistry(store)          # REAL: тренд манбаси уланмаган (сохта инструмент йўқ)
    e.trend = None
    ctx = Ctx(store, e.kb, e.vault, e.tools)
    e.mode, e.bus = mode, Bus(store)
    from .llm import LLMClient
    from .llm_agents import LLMContentAgent, LLMCEO, LLMMarketingHead, LLMQualificationAgent, LLMSalesHead
    import tempfile
    e.llm = LLMClient(store, Path(tempfile.gettempdir()) / "aico_llm_cwd_real", cache=True,
                      max_calls_per_hour=llm_budget)
    if not e.llm.available():
        raise core.ToolUnavailable("Claude Code CLI топилмади: REAL режими ишламайди")
    e.content, e.qual = LLMContentAgent(ctx, e.llm), LLMQualificationAgent(ctx, e.llm)
    e.mhead, e.shead = LLMMarketingHead(ctx, e.llm), LLMSalesHead(ctx, e.llm)
    for a in (e.content, e.qual, e.mhead, e.shead):
        e.bus.register(a.name, a.handle)
    e.ceo = LLMCEO(store, e.kb, e.gate, e.bus, e.tools, e.vault, e.llm)
    return e
