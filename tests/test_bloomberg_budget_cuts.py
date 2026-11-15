"""
=============================================================================
SCRIPT NAME: tests/test_bloomberg_budget_cuts.py
=============================================================================

INPUT FILES (read only):
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/config/bloomberg_budget.yaml
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/config/monthly_worker.json
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/loop/collect_*_bbg.py
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/collect_bloomberg.py
  (guard + merge functions extracted by AST, so the module's import-time
  log-file handler is never created)

OUTPUT FILES: none outside pytest's tmp_path.

VERSION: 1.0
LAST UPDATED: 2026-11-14
AUTHOR: Arjun Divecha (built by agent session, Bloomberg name-budget cuts)

DESCRIPTION:
Offline proof that the 2026-11-14 Bloomberg name cuts do what they say,
WITHOUT any Bloomberg contact: the real `bbg` module is replaced by a stub
whose BBG/bloomberg_setup either raise (disabled collectors must never reach
them) or record the exact securities requested (partially enabled
collectors). Also covers the legacy monthly collector's blueprint guard and
its history-preserving merge.

USAGE:
  venv/bin/python -m pytest tests/test_bloomberg_budget_cuts.py -q
=============================================================================
"""

from __future__ import annotations

import ast
import importlib.util
import json
import logging
import sys
import types
from pathlib import Path

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.loop import bbg_budget  # noqa: E402

LOOP = ROOT / "scripts" / "loop"


# ── helpers ─────────────────────────────────────────────────────────────────
class _Forbidden(AssertionError):
    pass


def _stub_bbg(fake_cls=None):
    """A stand-in for OpusBloomberg's bbg module."""
    mod = types.ModuleType("bbg")

    def forbidden(*_a, **_k):
        raise _Forbidden("Bloomberg was contacted")

    mod.bloomberg_setup = (lambda *a, **k: None) if fake_cls else forbidden
    mod.BBG = fake_cls or forbidden
    return mod


def _load(name: str, monkeypatch, fake_cls=None):
    monkeypatch.setitem(sys.modules, "bbg", _stub_bbg(fake_cls))
    path = LOOP / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_t_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _all_on_config(tmp_path: Path) -> Path:
    cfg = yaml.safe_load(bbg_budget.CONFIG_PATH.read_text())
    for spec in cfg["families"].values():
        spec["enabled"] = True
    p = tmp_path / "bloomberg_budget.yaml"
    p.write_text(yaml.safe_dump(cfg))
    return p


class _Recorder:
    """Fake BBG session: records every security asked for, answers 10.0."""
    requested: list[str] = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ping(self):
        return True

    def hist_batch(self, securities, field, start, end, **k):
        _Recorder.requested += list(securities)
        return {s: [{"date": "2026-11-10", field: 10.0}] for s in securities}

    def hist(self, security, field, start, end, **k):
        _Recorder.requested.append(security)
        return [{"date": "2026-11-10", field: 3.0}]


# ── bbg_budget ──────────────────────────────────────────────────────────────
def test_live_config_states():
    paused = bbg_budget.paused_families()
    assert {"consensus_ecfc_year", "eco_surprise", "foreign_flows", "sovereign_cds_1y",
            "fx_options_1w_vol", "fx_options_3m_vol", "fx_options_rr25",
            "fx_options_bf25", "fx_forward_carry_3m", "commodity_curves"} == paused
    assert bbg_budget.family_enabled("fx_options_1m_vol")
    assert bbg_budget.family_enabled("risk_gauges")


def test_unknown_family_and_bad_config_fail_loudly(tmp_path):
    with pytest.raises(bbg_budget.BloombergBudgetConfigError):
        bbg_budget.family_enabled("no_such_family")
    with pytest.raises(bbg_budget.BloombergBudgetConfigError):
        bbg_budget.load_config(tmp_path / "missing.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("families:\n  x: {enabled: 'yes'}\n")
    with pytest.raises(bbg_budget.BloombergBudgetConfigError):
        bbg_budget.load_config(bad)


# ── fully disabled collectors never touch Bloomberg ─────────────────────────
@pytest.mark.parametrize("name", ["collect_consensus_bbg", "collect_eco_surprise_bbg",
                                  "collect_foreign_flows_bbg"])
def test_disabled_collector_exits_zero_without_bloomberg(name, monkeypatch, capsys):
    mod = _load(name, monkeypatch)            # BBG / bloomberg_setup raise if touched
    monkeypatch.setattr(sys, "argv", [name])
    assert mod.main() == 0
    out = capsys.readouterr().out
    assert "skipped: disabled in bloomberg_budget.yaml" in out
    planned = (mod.planned_tickers([2026, 2027]) if name == "collect_consensus_bbg"
               else mod.planned_tickers())
    assert planned == []


def test_disabled_collectors_list_full_set_when_reenabled(monkeypatch, tmp_path):
    monkeypatch.setattr(bbg_budget, "CONFIG_PATH", _all_on_config(tmp_path))
    assert len(_load("collect_consensus_bbg", monkeypatch).planned_tickers([2026, 2027])) == 124
    assert len(_load("collect_eco_surprise_bbg", monkeypatch).planned_tickers()) == 95
    assert len(_load("collect_foreign_flows_bbg", monkeypatch).planned_tickers()) == 12


# ── market-implied: only 1M vol + risk gauges are requested ────────────────
def test_market_implied_requests_only_live_families(monkeypatch):
    _Recorder.requested = []
    mod = _load("collect_market_implied_bbg", monkeypatch, fake_cls=_Recorder)
    monkeypatch.setattr(mod, "log_quota", lambda *a, **k: None)
    out = mod.collect("20261101", "20261114")
    req = set(_Recorder.requested)
    assert len(req) == 31
    assert req == set(f"{p}V1M Curncy" for p in mod.FX_PAIRS) | set(mod.RISK_TICKERS)
    variables = set(out["variable"])
    assert variables == {"FX_IMPVOL_1M_PCT"} | set(mod.RISK_TICKERS.values())


def test_market_implied_all_on_matches_pre_cut_request(monkeypatch, tmp_path):
    monkeypatch.setattr(bbg_budget, "CONFIG_PATH", _all_on_config(tmp_path))
    _Recorder.requested = []
    mod = _load("collect_market_implied_bbg", monkeypatch, fake_cls=_Recorder)
    monkeypatch.setattr(mod, "log_quota", lambda *a, **k: None)
    out = mod.collect("20261101", "20261114")
    assert len(set(_Recorder.requested)) == 24 * 5 + 50 + 7 + 10   # 187 pre-cut
    assert {"FX_RR25_1M_PCT", "FX_BF25_1M_PCT", "FX_IMPVOL_1W_PCT", "FX_IMPVOL_3M_PCT",
            "FX_CARRY_3M_PCT", "CMD_CL1"} <= set(out["variable"])


def test_market_implied_all_off_exits_zero(monkeypatch, tmp_path, capsys):
    cfg = yaml.safe_load(bbg_budget.CONFIG_PATH.read_text())
    for spec in cfg["families"].values():
        spec["enabled"] = False
    p = tmp_path / "off.yaml"
    p.write_text(yaml.safe_dump(cfg))
    monkeypatch.setattr(bbg_budget, "CONFIG_PATH", p)
    mod = _load("collect_market_implied_bbg", monkeypatch)
    monkeypatch.setattr(sys, "argv", ["collect_market_implied_bbg"])
    assert mod.main() == 0
    assert "skipped: disabled in bloomberg_budget.yaml" in capsys.readouterr().out


# ── sovereign: 1Y CDS dropped, 5Y/10Y/2Y kept ───────────────────────────────
def test_sovereign_skips_1y_cds(monkeypatch):
    _Recorder.requested = []
    mod = _load("collect_sovereign_daily_bbg", monkeypatch, fake_cls=_Recorder)
    out = mod.collect("20261101", "20261114")
    req = set(_Recorder.requested)
    assert not any(" SR 1Y " in t for t in req)
    assert sum(" SR 5Y " in t for t in req) == 19
    assert "SOV_CDS_1Y_BP" not in set(out["variable"])
    assert {"SOV_CDS_5Y_BP", "SOV_10Y_YIELD_PCT", "SOV_2Y_YIELD_PCT"} <= set(out["variable"])
    assert req == set(mod.planned_tickers())


# ── legacy monthly collector: blueprint guard + history-preserving merge ───
def _legacy_defs(names: set[str]) -> dict:
    src = (ROOT / "scripts" / "collect_bloomberg.py").read_text()
    tree = ast.parse(src)
    ns: dict = dict(pd=pd, json=json, Path=Path, logger=logging.getLogger("t"),
                    Dict=dict, List=list, Optional=None, Any=object, BBG=object)
    for n in tree.body:   # literal constants (RATING_FIELDS, T2_COUNTRIES, ...)
        if isinstance(n, ast.Assign):
            try:
                val = ast.literal_eval(n.value)
            except (ValueError, TypeError, SyntaxError):
                continue
            for t in n.targets:
                if isinstance(t, ast.Name):
                    ns[t.id] = val
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
             and n.name in names]
    assert {n.name for n in nodes} == names
    ns["WORKER_BLUEPRINT_JSON"] = ROOT / "config" / "monthly_worker.json"
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "collect_bloomberg", "exec"), ns)
    return ns


def test_blueprint_guard_blocks_non_blueprint_names():
    ns = _legacy_defs({"load_blueprint_securities", "BlueprintGuardedBBG"})
    allowed = ns["load_blueprint_securities"]()
    bp = json.loads((ROOT / "config" / "monthly_worker.json").read_text())
    assert allowed == {r["security"] for r in bp["bloomberg_requests"]} | {"AAPL US Equity"}
    assert len(allowed) == 187

    class Raw:
        calls = []

        def hist(self, s, *a, **k):
            Raw.calls.append(s)
            return [{"date": "2026-10-31", "PX_LAST": 1.0}]

        def ref(self, s, f):
            Raw.calls.append(s)
            return {"PX_LAST": 1.0}

        def ping(self):
            return True

    g = ns["BlueprintGuardedBBG"](Raw(), allowed)
    assert g.hist("AUM2YOY Index", "PX_LAST", "20000101", "20261114", periodicity="MONTHLY") == []
    assert g.ref("GTAUD10Y Govt", ["RTG_SP_LT_FC_ISSUER_CREDIT"]) == {}
    assert g.hist("GACGB10 Index", "PX_LAST", "20000101", "20261114") != []
    assert Raw.calls == ["GACGB10 Index"]
    assert set(g.skipped) == {"AUM2YOY Index", "GTAUD10Y Govt"}
    with pytest.raises(AttributeError):
        g.hist_batch(["X Index"], "PX_LAST", "a", "b")


def test_blueprint_missing_refuses(tmp_path):
    ns = _legacy_defs({"load_blueprint_securities"})
    p = tmp_path / "mw.json"
    p.write_text(json.dumps({"bloomberg_requests": []}))
    with pytest.raises(RuntimeError):
        ns["load_blueprint_securities"](p)


def test_merge_preserves_unrefreshed_series():
    ns = _legacy_defs({"merge_panels"})
    d = pd.to_datetime(["2026-09-01", "2026-10-01"])
    row = lambda var, c, v: pd.DataFrame({"date": d, "country": c, "value": v,
                                          "variable": var, "source": "bloomberg"})
    existing = pd.concat([row("BBG_Govt_Bond_10Y", "Australia", 4.0),
                          row("BBG_Govt_Bond_30Y", "Australia", 5.0),   # 30Y now skipped
                          row("BBG_ZSpread_OIS_10Y", "Australia", 0.1),  # derived, not recomputed
                          row("BBG_M2_YoY", "Korea", 6.0)])              # category NO DATA
    fresh = {"Bond Yields": row("BBG_Govt_Bond_10Y", "Australia", 4.5),
             "M2": pd.DataFrame()}
    status = {"Bond Yields": "SUCCESS", "M2": "NO DATA"}
    out = ns["merge_panels"](existing, fresh, status)
    keys = set(zip(out["variable"], out["country"]))
    assert keys == {("BBG_Govt_Bond_10Y", "Australia"), ("BBG_Govt_Bond_30Y", "Australia"),
                    ("BBG_ZSpread_OIS_10Y", "Australia"), ("BBG_M2_YoY", "Korea")}
    ten = out[out["variable"] == "BBG_Govt_Bond_10Y"]
    assert set(ten["value"]) == {4.5}            # refreshed series uses fresh rows only
    assert not out.duplicated(["date", "country", "variable"]).any()
