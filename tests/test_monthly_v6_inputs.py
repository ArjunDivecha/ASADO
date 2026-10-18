"""
=============================================================================
SCRIPT NAME: tests/test_monthly_v6_inputs.py
=============================================================================
INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/config/t2_bbg_manifest.json (read only)
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/config/monthly_worker.json (read only)
OUTPUT FILES: none (temporary fixture directories only)
VERSION: 1.0
LAST UPDATED: 2026-10-18
AUTHOR: Claude (Opus 5.5) for Arjun Divecha
DESCRIPTION:
Guards the 2026-10-18 T2 NN v6d adoption (Issue 6 input hygiene):
  1. the monthly Bloomberg plan requests Shiller PE (LONG_TERM_PRICE_EARNINGS_RATIO) and
     10Yr Bond in LOCAL terms (no USD override) and every other T2 field in USD, with the
     approved securities and hit count unchanged;
  2. a month published under an earlier model is checked against the factor set it was
     issued with (accepted_factor_set_sha256), and every other month against the current one.
USAGE: venv/bin/python -m pytest -q tests/test_monthly_v6_inputs.py
=============================================================================
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import monthly_collect as C  # noqa: E402
from monthly_readiness import accepted_factor_set, consumer  # noqa: E402


class LocalShillerRequest(unittest.TestCase):
    def test_shiller_and_bonds_local_everything_else_usd(self):
        cfg = json.loads((ROOT / "config/monthly_worker.json").read_text())
        reqs = C.requests_for({"root": str(ROOT), "observation_month": "2026-10"}, cfg)
        t2 = [r for r in reqs if r["kind"] == "t2"]
        local = {(r["fields"][0], sec) for r in t2 if r["currency"] is None for sec in r["securities"]}
        manifest = json.loads((ROOT / "scripts/config/t2_bbg_manifest.json").read_text())
        expected = {(c["field"], c["ticker"]) for s in manifest["sheets"] if s["sheet"] in ("10Yr Bond", "Shiller PE") for c in s["columns"]}
        self.assertEqual(local, expected)
        self.assertIn("LONG_TERM_PRICE_EARNINGS_RATIO", {f for f, _ in local})
        self.assertTrue(all(r["currency"] == "USD" for r in t2 if r["currency"] is not None))


class AcceptedFactorSet(unittest.TestCase):
    def test_lookup(self):
        cfg = {"accepted_factor_set_sha256": {"2026-10": "old"}}
        self.assertEqual(accepted_factor_set(cfg, "2026-10", "new"), "old")
        self.assertEqual(accepted_factor_set(cfg, "2026-11", "new"), "new")
        self.assertEqual(accepted_factor_set({}, "2026-10", "new"), "new")

    def test_consumer_accepts_month_under_its_own_model_only(self):
        with tempfile.TemporaryDirectory() as td:
            nn = Path(td)
            (nn / "production/output/contracts").mkdir(parents=True)
            (nn / "production/state").mkdir(parents=True)
            basket = list("ABCDEFGH")
            (nn / "production/output/contracts/nn_contract_2026-10.json").write_text(json.dumps(
                {"trade_month": "2026-10", "factor_set_sha256": "old", "freshness": {"passed": True}, "basket": basket}))
            (nn / "production/output/contracts/nn_contract_2026-10.parquet").write_bytes(b"x")
            (nn / "production/state/holdings.json").write_text(json.dumps({"months": {"2026-10": {"held": basket}}}))
            cfg = {"accepted_factor_set_sha256": {"2026-10": "old"}}
            self.assertTrue(consumer(nn, "2026-10", accepted_factor_set(cfg, "2026-10", "new"))["passed"])
            self.assertFalse(consumer(nn, "2026-10", "new")["passed"])


if __name__ == "__main__":
    unittest.main()
