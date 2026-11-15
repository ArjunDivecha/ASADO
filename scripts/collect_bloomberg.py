#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: collect_bloomberg.py
=============================================================================

INPUT FILES:
- config/country_mapping.json: Maps 34 T2 countries to source-specific codes
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/config/monthly_worker.json
    `bloomberg_requests` = the approved monthly Bloomberg blueprint. Since
    v1.2 this collector may only request securities listed there (plus the
    AAPL connectivity ping); every other ticker in the dictionaries below is
    skipped before any request is sent and logged as
    "SKIP (not in monthly_worker.json blueprint)".

OUTPUT FILES:
- Data/processed/bloomberg_factors_panel.parquet  (primary — tidy panel)
- Data/processed/bloomberg_factors_panel.csv      (secondary — CSV copy)
- Data/processed/bloomberg_variable_catalog.csv   (metadata per variable)

VERSION: 1.2
LAST UPDATED: 2026-11-14 (v1.2: blueprint guard + history-preserving merge.
              Arjun 2026-11-14: stop spending Bloomberg names on series with
              no live consumer. The 2026-11-01 run of this script touched 206
              names beyond the worker blueprint — 195 with no live use, 53
              invalid tickers.)
AUTHOR: Arjun Divecha

DESCRIPTION:
Downloads country-level sovereign data from Bloomberg via the OpusBloomberg
BLPAPI connection (macOS → Parallels → bbcomm → Bloomberg Terminal), aligns
to the 34-country T2 Master universe, and outputs a tidy panel matching the
same schema as all other ASADO collector scripts.

Bloomberg connection uses the OpusBloomberg pathway:
  macOS Python ──TCP:8194──> Windows 11 VM (Parallels, IP auto-detected)
                                 │ netsh port forward
                             bbcomm.exe (127.0.0.1:8194)
                                 │
                             Bloomberg Terminal → Bloomberg Servers

Data collected (Phase 1 + Phase 2 + Phase 3):

  Phase 1 — Market-Implied (daily → monthly):
    1. Government bond yields: 2Y, 5Y, 10Y, 30Y per country
    2. Sovereign 5Y CDS spreads per country
    3. Inflation breakeven rates (where available)
    4. Sovereign credit ratings (S&P, Moody's, Fitch — LC + FC)

  Phase 2 — Forward-Looking & Derived:
    5. MIPD: Market-implied default probability (derived from CDS)
    6. OIS 10Y swap rates + sovereign Z-spread vs OIS
    7. WIRP: Central bank rate change probabilities
    8. ECFC: Consensus GDP/CPI forecasts (with GDP fallback tickers)
    9. DDIS: Sovereign debt maturity distribution (snapshot)

  Phase 3 — ECST Activity & Monetary:
   10. PMI: S&P Global Manufacturing & Services indices per country
   11. M2: Money supply YoY growth per country

  Phase 4 — ETF Passive / Mechanical-Flow Layer:
   12. Country ETF AUM, net flows, creation basket metadata, and passive-share
       proxies derived from representative single-country ETFs plus World Bank
       market-cap data

PREREQUISITES:
- Bloomberg Terminal open and logged in on Windows (Parallels)
- Run via OpusBloomberg conda env:
    conda run -p "/Users/arjundivecha/Dropbox/AAA Backup/A Working/OpusBloomberg/.venv" \\
        python scripts/collect_bloomberg.py

DEPENDENCIES:
- blpapi (from OpusBloomberg conda env), pandas, numpy, pyarrow, openpyxl

USAGE:
  conda run -p "...OpusBloomberg/.venv" python scripts/collect_bloomberg.py
  conda run -p "...OpusBloomberg/.venv" python scripts/collect_bloomberg.py --force
  conda run -p "...OpusBloomberg/.venv" python scripts/collect_bloomberg.py --dry-run

NOTES:
- Caches pulled data to Data/raw/bloomberg/ as parquet (24h expiry)
- Each data category in try/except — partial failures keep existing data
- Timestamped backup before every overwrite
- Bloomberg data is precious — always backed up before overwriting
- Designed to run as part of monthly_update.py pipeline
- BLUEPRINT GUARD (v1.2): BlueprintGuardedBBG wraps the BBG session and
  drops every security not in config/monthly_worker.json bloomberg_requests
  (single source of truth; 186 names as of 2026-11-14). Dropped: M2
  candidates, rolling ECFC GDP + EHGD fallbacks, alternate CPI/PMI/policy
  tickers, xxDEGDP debt tickers, OIS swaps, 30Y yields, breakevens, services
  PMI, the GT***10Y Govt rating-anchor generics (except the 4 that are also
  blueprint 10Y yields), Denmark 5Y. To restore a series, add it to the
  blueprint (which the monthly worker pins and Arjun approves) — there is
  deliberately no override flag. A missing/empty blueprint aborts the run
  before the Bloomberg connection is opened.
- HISTORY-PRESERVING MERGE (v1.2): merge_panels keeps every existing
  (variable, country) series that this run did not refresh, so skipped or
  failed series keep their stored history instead of vanishing from the
  panel (previously a SUCCESS category replaced all of its variables, and a
  derived category absent from this run was dropped entirely).
- NOTE: --dry-run still SENDS Bloomberg requests (it only skips file
  writes). It is not an offline mode.
=============================================================================
"""

import argparse
import json
import logging
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

# ── OpusBloomberg import ──────────────────────────────────────────────────
sys.path.insert(0, '/Users/arjundivecha/Dropbox/AAA Backup/A Working/OpusBloomberg')
from bbg import BBG, bloomberg_setup

# ── Paths ─────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "Data"
RAW_DIR = DATA_DIR / "raw" / "bloomberg"
PROCESSED_DIR = DATA_DIR / "processed"
BACKUP_DIR = DATA_DIR / "backups"
CONFIG_DIR = BASE_DIR / "config"

PANEL_PQ = PROCESSED_DIR / "bloomberg_factors_panel.parquet"
PANEL_CSV = PROCESSED_DIR / "bloomberg_factors_panel.csv"
CATALOG_CSV = PROCESSED_DIR / "bloomberg_variable_catalog.csv"
HISTORY_JSON = PROCESSED_DIR / "bloomberg_run_history.json"
WORLD_BANK_API_BASE = "https://api.worldbank.org/v2"
WORLD_BANK_MARKET_CAP_USD_INDICATOR = "CM.MKT.LCAP.CD"

WORKER_BLUEPRINT_JSON = CONFIG_DIR / "monthly_worker.json"
PING_SECURITY = "AAPL US Equity"   # OpusBloomberg connectivity ping (bbg.ping)

CACHE_HOURS = 24
HIST_START = "20000101"
ETF_HISTORY_START = "20150101"

for d in [RAW_DIR, PROCESSED_DIR, BACKUP_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ── Logging ───────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            RAW_DIR / f"collection_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        ),
    ],
)
logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────
T2_COUNTRIES = [
    "Australia", "Brazil", "Canada", "Chile", "ChinaA", "ChinaH",
    "Denmark", "France", "Germany", "Hong Kong", "India", "Indonesia",
    "Italy", "Japan", "Korea", "Malaysia", "Mexico", "NASDAQ",
    "Netherlands", "Philippines", "Poland", "Saudi Arabia", "Singapore",
    "South Africa", "Spain", "Sweden", "Switzerland", "Taiwan",
    "Thailand", "Turkey", "U.K.", "U.S.", "US SmallCap", "Vietnam",
]

# Bloomberg country codes differ from ISO — these are the BBG ticker prefixes
# Each entry: t2_name → { tickers for govt bonds, CDS name, breakeven ticker, etc. }
# Tickers verified against Bloomberg terminal on 2026-04-12; full re-audit
# 2026-06-11 (every entry below re-checked via SECURITY_NAME):
#   - Saudi Arabia's old GSAB5YR/GSAB10YR/GSAB30YR are SOUTH AFRICA's series
#     (GSAB = generic South African Bond) -> replaced with GTSAR*Y Govt
#   - Chile CHILE10, Taiwan TAIBON10, Malaysia MALAY*, Thailand THAI*,
#     Turkey TURKBON*, Philippines PHLGB*, South Africa SAGB10Y all dead
#   - France/Italy/Poland/Spain EUR CDS and SOAFR CDS dead -> ISDA-2014
#     USD contracts ([NAME] CDS USD SR 5Y D14 Corp, REPSOU for South Africa)
# FIELD RULE: "* Govt" generics carry PRICE in PX_LAST — yields must be pulled
# with YLD_YTM_MID (handled in collect_bond_yields via _bond_field()).
COUNTRY_TICKERS = {
    # Verified tickers — Bloomberg generic government bond naming convention:
    #   DM: G[CC][tenor] Index  (e.g. GDBR10 for Germany 10Y)
    #   EM: varies — some use USGG style, some country-specific, some only
    #       exist as GT[CCY][tenor]Y Govt generics (yield via YLD_YTM_MID)
    # CDS: [ISSUER] CDS USD SR 5Y Corp ([ISSUER] ... D14 Corp post-2014 names)
    # Breakevens: [CC]GGBE10 Index
    "Australia":     {"bond_2y": "GACGB2 Index",   "bond_5y": "GACGB5 Index",   "bond_10y": "GACGB10 Index",   "bond_30y": "GACGB30 Index",  "cds_5y": "AUSTLA CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "Brazil":        {"bond_2y": "GTBRL2Y Govt",    "bond_5y": "GEBR5Y Index",    "bond_10y": "GEBR10Y Index",   "bond_30y": None,              "cds_5y": "BRAZIL CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "Canada":        {"bond_2y": "GCAN2YR Index",   "bond_5y": "GCAN5YR Index",   "bond_10y": "GCAN10YR Index",  "bond_30y": "GCAN30YR Index",  "cds_5y": None,                           "breakeven_10y": "C90510Y Index"},
    "Chile":         {"bond_2y": None,               "bond_5y": None,               "bond_10y": "CLGB10Y Index",   "bond_30y": None,              "cds_5y": "CHILE CDS USD SR 5Y Corp",    "breakeven_10y": None},
    "ChinaA":        {"bond_2y": "GCNY2YR Index",   "bond_5y": "GCNY5YR Index",   "bond_10y": "GCNY10YR Index",  "bond_30y": "GCNY30YR Index",  "cds_5y": "CHINAG CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "ChinaH":        {"bond_2y": "GCNY2YR Index",   "bond_5y": "GCNY5YR Index",   "bond_10y": "GCNY10YR Index",  "bond_30y": "GCNY30YR Index",  "cds_5y": "CHINAG CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "Denmark":       {"bond_2y": "GDGB2YR Index",   "bond_5y": "GDGB5YR Index",   "bond_10y": "GDGB10YR Index",  "bond_30y": None,              "cds_5y": None,                           "breakeven_10y": None},
    "France":        {"bond_2y": "GFRN2 Index",     "bond_5y": "GFRN5 Index",     "bond_10y": "GFRN10 Index",    "bond_30y": "GFRN30 Index",    "cds_5y": "FRANCE CDS USD SR 5Y D14 Corp", "breakeven_10y": "JGFR10 Index"},
    "Germany":       {"bond_2y": "GDBR2 Index",     "bond_5y": "GDBR5 Index",     "bond_10y": "GDBR10 Index",    "bond_30y": "GDBR30 Index",    "cds_5y": None,                           "breakeven_10y": "DBIBE10 Index"},
    "Hong Kong":     {"bond_2y": None,               "bond_5y": None,               "bond_10y": None,              "bond_30y": None,              "cds_5y": None,                           "breakeven_10y": None},
    "India":         {"bond_2y": "GIND2YR Index",   "bond_5y": "GIND5YR Index",   "bond_10y": "GIND10YR Index",  "bond_30y": None,              "cds_5y": None,                           "breakeven_10y": None},
    "Indonesia":     {"bond_2y": "GIDN2YR Index",   "bond_5y": "GIDN5YR Index",   "bond_10y": "GIDN10YR Index",  "bond_30y": None,              "cds_5y": "INDON CDS USD SR 5Y Corp",    "breakeven_10y": None},
    "Italy":         {"bond_2y": "GBTPGR2 Index",   "bond_5y": "GBTPGR5 Index",   "bond_10y": "GBTPGR10 Index",  "bond_30y": "GBTPGR30 Index",  "cds_5y": "ITALY CDS USD SR 5Y D14 Corp", "breakeven_10y": "ITIBY10 Index"},
    "Japan":         {"bond_2y": "GJGB2 Index",     "bond_5y": "GJGB5 Index",     "bond_10y": "GJGB10 Index",    "bond_30y": "GJGB30 Index",    "cds_5y": "JAPAN CDS USD SR 5Y Corp",    "breakeven_10y": "JYGGBE10 Index"},
    "Korea":         {"bond_2y": "GVSK2YR Index",   "bond_5y": "GVSK5YR Index",   "bond_10y": "GVSK10YR Index",  "bond_30y": "GVSK30YR Index",  "cds_5y": "KOREA CDS USD SR 5Y Corp",    "breakeven_10y": None},
    "Malaysia":      {"bond_2y": None,               "bond_5y": "GTMYR5Y Govt",    "bond_10y": "GTMYR10Y Govt",   "bond_30y": None,              "cds_5y": "MALAYS CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "Mexico":        {"bond_2y": "GMXN02YR Index",  "bond_5y": "GMXN05YR Index",  "bond_10y": "GMXN10YR Index",  "bond_30y": "GMXN30YR Index",  "cds_5y": "MEXICO CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "NASDAQ":        {"bond_2y": "USGG2YR Index",   "bond_5y": "USGG5YR Index",   "bond_10y": "USGG10YR Index",  "bond_30y": "USGG30YR Index",  "cds_5y": None,                           "breakeven_10y": "USGGBE10 Index"},
    "Netherlands":   {"bond_2y": "GNTH2YR Index",   "bond_5y": "GNTH5YR Index",   "bond_10y": "GNTH10YR Index",  "bond_30y": "GNTH30YR Index",  "cds_5y": None,                           "breakeven_10y": None},
    "Philippines":   {"bond_2y": None,               "bond_5y": "GTPHP5Y Govt",    "bond_10y": "GTPHP10Y Govt",   "bond_30y": None,              "cds_5y": "PHILIP CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "Poland":        {"bond_2y": "POGB2YR Index",   "bond_5y": "POGB5YR Index",   "bond_10y": "POGB10YR Index",  "bond_30y": None,              "cds_5y": "POLAND CDS USD SR 5Y D14 Corp", "breakeven_10y": None},
    "Saudi Arabia":  {"bond_2y": None,               "bond_5y": "GTSAR5Y Govt",    "bond_10y": "GTSAR10Y Govt",   "bond_30y": "GTSAR30Y Govt",   "cds_5y": "SAUDI CDS USD SR 5Y Corp",    "breakeven_10y": None},
    "Singapore":     {"bond_2y": "MASB2Y Index",    "bond_5y": "MASB5Y Index",    "bond_10y": "MASB10Y Index",   "bond_30y": None,              "cds_5y": None,                           "breakeven_10y": None},
    "South Africa":  {"bond_2y": "GSAB2YR Index",   "bond_5y": "GSAB5Y Index",    "bond_10y": "GSAB10YR Index",  "bond_30y": None,              "cds_5y": "REPSOU CDS USD SR 5Y D14 Corp", "breakeven_10y": None},
    "Spain":         {"bond_2y": "GSPG2YR Index",   "bond_5y": "GSPG5YR Index",   "bond_10y": "GSPG10YR Index",  "bond_30y": "GSPG30YR Index",  "cds_5y": "SPAIN CDS USD SR 5Y D14 Corp", "breakeven_10y": None},
    "Sweden":        {"bond_2y": "GSGB2YR Index",   "bond_5y": "GSGB5YR Index",   "bond_10y": "GSGB10YR Index",  "bond_30y": None,              "cds_5y": None,                           "breakeven_10y": None},
    "Switzerland":   {"bond_2y": "GSWISS2 Index",   "bond_5y": None,               "bond_10y": "GSWISS10 Index",  "bond_30y": None,              "cds_5y": None,                           "breakeven_10y": None},
    "Taiwan":        {"bond_2y": None,               "bond_5y": None,               "bond_10y": "TPGBTW10 Index",  "bond_30y": None,              "cds_5y": None,                           "breakeven_10y": None},
    "Thailand":      {"bond_2y": "GVTL2YR Index",   "bond_5y": "GVTL5YR Index",   "bond_10y": "GVTL10YR Index",  "bond_30y": None,              "cds_5y": "THAI CDS USD SR 5Y Corp",     "breakeven_10y": None},
    "Turkey":        {"bond_2y": "GTTRY2Y Govt",    "bond_5y": "GTTRY5Y Govt",    "bond_10y": "GTTRY10Y Govt",   "bond_30y": None,              "cds_5y": "TURKEY CDS USD SR 5Y Corp",   "breakeven_10y": None},
    "U.K.":          {"bond_2y": "GUKG2 Index",     "bond_5y": "GUKG5 Index",     "bond_10y": "GUKG10 Index",    "bond_30y": "GUKG30 Index",    "cds_5y": None,                           "breakeven_10y": "UKGGBE10 Index"},
    "U.S.":          {"bond_2y": "USGG2YR Index",   "bond_5y": "USGG5YR Index",   "bond_10y": "USGG10YR Index",  "bond_30y": "USGG30YR Index",  "cds_5y": None,                           "breakeven_10y": "USGGBE10 Index"},
    "US SmallCap":   {"bond_2y": "USGG2YR Index",   "bond_5y": "USGG5YR Index",   "bond_10y": "USGG10YR Index",  "bond_30y": "USGG30YR Index",  "cds_5y": None,                           "breakeven_10y": "USGGBE10 Index"},
    "Vietnam":       {"bond_2y": None,               "bond_5y": None,               "bond_10y": None,              "bond_30y": None,              "cds_5y": "VIETNM CDS USD SR 5Y Corp",   "breakeven_10y": None},
}

# Sovereign credit rating fields (BDP reference data, not time series)
RATING_FIELDS = {
    "RTG_SP_LT_LC_ISSUER_CREDIT":   "BBG_Rating_SP_LC",
    "RTG_SP_LT_FC_ISSUER_CREDIT":   "BBG_Rating_SP_FC",
    "RTG_MOODY_LT_LC_DEBT_RATING":  "BBG_Rating_Moody_LC",
    "RTG_MOODY_LT_FC_DEBT_RATING":  "BBG_Rating_Moody_FC",
    "RTG_FITCH_LT_LC_ISSUER_DEFAULT": "BBG_Rating_Fitch_LC",
    "RTG_FITCH_LT_FC_ISSUER_DEFAULT": "BBG_Rating_Fitch_FC",
}

# Sovereign tickers for ratings — rating fields (RTG_*) only exist on actual
# bond securities, NOT on generic yield indices (GACGB10 etc. return nothing —
# which is why the panel historically had ZERO rating rows). The GT[CCY]10Y
# Govt generics resolve to a real on-the-run bond and carry live ratings;
# verified per-country on the Terminal 2026-06-11. Hong Kong / Vietnam have
# no resolvable GT generic -> skipped (loud in the pull count).
RATING_TICKER_OVERRIDES = {
    "Australia": "GTAUD10Y Govt", "Brazil": "GTBRL10Y Govt",
    "Canada": "GTCAD10Y Govt", "Chile": "GTCLP10Y Govt",
    "ChinaA": "GTCNY10Y Govt", "ChinaH": "GTCNY10Y Govt",
    "Denmark": "GTDKK10Y Govt", "France": "GTFRF10Y Govt",
    "Germany": "GTDEM10Y Govt", "Hong Kong": None,
    "India": "GTINR10Y Govt", "Indonesia": "GTIDR10Y Govt",
    "Italy": "GTITL10Y Govt", "Japan": "GTJPY10Y Govt",
    "Korea": "GTKRW10Y Govt", "Malaysia": "GTMYR10Y Govt",
    "Mexico": "GTMXN10Y Govt", "NASDAQ": "GTUSD10Y Govt",
    "Netherlands": "GTNLG10Y Govt", "Philippines": "GTPHP10Y Govt",
    "Poland": "GTPLN10Y Govt", "Saudi Arabia": "GTSAR10Y Govt",
    "Singapore": "GTSGD10Y Govt", "South Africa": "GTZAR10Y Govt",
    "Spain": "GTESP10Y Govt", "Sweden": "GTSEK10Y Govt",
    "Switzerland": "GTCHF10Y Govt", "Taiwan": "GTTWD10Y Govt",
    "Thailand": "GTTHB10Y Govt", "Turkey": "GTTRY10Y Govt",
    "U.K.": "GTGBP10Y Govt", "U.S.": "GTUSD10Y Govt",
    "US SmallCap": "GTUSD10Y Govt", "Vietnam": None,
}

# ── Phase 2: OIS Swap Rate tickers ───────────────────────────────────────
# Maps each T2 country to the 10Y OIS (or IRS) swap rate ticker for its currency.
# Multiple countries share the same currency (EUR, USD) so they share the OIS ticker.
COUNTRY_OIS_10Y = {
    "Australia":     "ADSWAP10 Curncy",
    "Brazil":        "BCSW10 Curncy",
    "Canada":        "CDSW10 Curncy",
    "Chile":         None,
    "ChinaA":        None,
    "ChinaH":        None,
    "Denmark":       "DKSW10 Curncy",
    "France":        "EUSA10 Curncy",
    "Germany":       "EUSA10 Curncy",
    "Hong Kong":     None,
    "India":         "IRSW10 Curncy",
    "Indonesia":     None,
    "Italy":         "EUSA10 Curncy",
    "Japan":         "JYSW10 Curncy",
    "Korea":         "KWSW10 Curncy",
    "Malaysia":      None,
    "Mexico":        "MPSW10 Curncy",
    "NASDAQ":        "USSW10 Curncy",
    "Netherlands":   "EUSA10 Curncy",
    "Philippines":   None,
    "Poland":        "PZSW10 Curncy",
    "Saudi Arabia":  None,
    "Singapore":     None,
    "South Africa":  "SASW10 Curncy",
    "Spain":         "EUSA10 Curncy",
    "Sweden":        "SKSW10 Curncy",
    "Switzerland":   "SFSW10 Curncy",
    "Taiwan":        None,
    "Thailand":      "THSW10 Curncy",
    "Turkey":        "TYSW10 Curncy",
    "U.K.":          "BPSW10 Curncy",
    "U.S.":          "USSW10 Curncy",
    "US SmallCap":   "USSW10 Curncy",
    "Vietnam":       None,
}

# ── Phase 2: WIRP — Central bank policy rate tickers ─────────────────────
# Each entry: T2 country name → central bank policy rate ticker for WIRP
# Countries sharing a central bank (Eurozone) share the same ticker.
COUNTRY_CB_TICKER = {
    "Australia":     "RBATCTR Index",
    "Brazil":        "BZSTSETA Index",
    "Canada":        "CABROVER Index",
    "Chile":         "CHOVCHOV Index",
    "ChinaA":        "CHLR12M Index",
    "ChinaH":        "CHLR12M Index",
    "Denmark":       None,
    "France":        "EURR002W Index",
    "Germany":       "EURR002W Index",
    "Hong Kong":     None,
    "India":         "INRPYLDP Index",
    "Indonesia":     "IDBIRATE Index",
    "Italy":         "EURR002W Index",
    "Japan":         "BOJDPBAL Index",
    "Korea":         "KORP7DR Index",
    "Malaysia":      "MAOPRATE Index",
    "Mexico":        "MXONBR Index",
    "NASDAQ":        "FDTR Index",
    "Netherlands":   "EURR002W Index",
    "Philippines":   "PPCBKRPO Index",
    "Poland":        "PORTEFCT Index",
    "Saudi Arabia":  None,
    "Singapore":     None,
    "South Africa":  "SARPRT Index",
    "Spain":         "EURR002W Index",
    "Sweden":        "SWRRATEI Index",
    "Switzerland":   "SZLTTR Index",
    "Taiwan":        "TABIRATE Index",
    "Thailand":      "BTRR1DAY Index",
    "Turkey":        "TRINT1W Index",
    "U.K.":          "UKBRBASE Index",
    "U.S.":          "FDTR Index",
    "US SmallCap":   "FDTR Index",
    "Vietnam":       None,
}

# ── Phase 2: ECFC — Consensus forecast tickers ──────────────────────────
# Bloomberg consensus GDP/CPI forecast tickers by country.
# Pattern: CO[indicator][country_code] Index
# These are Bloomberg ECFC survey-derived time series pullable via bdh().
COUNTRY_ECFC_TICKERS = {
    # GDP: try ECGD[CC] (consensus forecast) first, fallback to EHGD[CC]Y (actual YoY).
    # CPI: country-specific CPI YoY tickers (no uniform pattern).
    # BBG country codes: CH=China, SW=Switzerland, JN=Japan, BZ=Brazil, etc.
    "Australia":     {"gdp": "ECGDAU Index", "gdp_fallback": "EHGDAUY Index", "cpi": "AUCPIYOY Index"},
    "Brazil":        {"gdp": "ECGDBZ Index", "gdp_fallback": "EHGDBZY Index", "cpi": "BZCPIYOY Index"},
    "Canada":        {"gdp": "ECGDCA Index", "gdp_fallback": "EHGDCAY Index", "cpi": "CACPIYOY Index"},
    "Chile":         {"gdp": "ECGDCL Index", "gdp_fallback": "EHGDCLY Index", "cpi": "CLCPIYOY Index"},
    "ChinaA":        {"gdp": "ECGDCH Index", "gdp_fallback": "EHGDCHY Index", "cpi": "CHCPIYOY Index"},
    "ChinaH":        {"gdp": "ECGDCH Index", "gdp_fallback": "EHGDCHY Index", "cpi": "CHCPIYOY Index"},
    "Denmark":       {"gdp": "ECGDDK Index", "gdp_fallback": "EHGDDKY Index", "cpi": None},
    "France":        {"gdp": "ECGDFR Index", "gdp_fallback": "EHGDFRY Index", "cpi": "FRCPIYOY Index"},
    "Germany":       {"gdp": "ECGDDE Index", "gdp_fallback": "EHGDDEY Index", "cpi": "GRCP20YY Index"},
    "Hong Kong":     {"gdp": "ECGDHK Index", "gdp_fallback": "EHGDHKY Index", "cpi": "HKCPIY Index"},
    "India":         {"gdp": "ECGDIN Index", "gdp_fallback": "EHGDINY Index", "cpi": "INCPIYOY Index"},
    "Indonesia":     {"gdp": "ECGDID Index", "gdp_fallback": "EHGDIDY Index", "cpi": "IDCPIY Index"},
    "Italy":         {"gdp": "ECGDIT Index", "gdp_fallback": "EHGDITY Index", "cpi": "ITCPNICY Index"},
    "Japan":         {"gdp": "ECGDJN Index", "gdp_fallback": "EHGDJNY Index", "cpi": "JNCPIYOY Index"},
    "Korea":         {"gdp": "ECGDKO Index", "gdp_fallback": "EHGDKOY Index", "cpi": "KOCPIYOY Index"},
    "Malaysia":      {"gdp": "ECGDMY Index", "gdp_fallback": "EHGDMYY Index", "cpi": "MACPIYOY Index"},
    "Mexico":        {"gdp": "ECGDMX Index", "gdp_fallback": "EHGDMXY Index", "cpi": "MXCPIYOY Index"},
    "NASDAQ":        {"gdp": "ECGDUS Index", "gdp_fallback": "EHGDUSY Index", "cpi": "CPI YOY Index"},
    "Netherlands":   {"gdp": "ECGDNL Index", "gdp_fallback": "EHGDNLY Index", "cpi": None},
    "Philippines":   {"gdp": "ECGDPH Index", "gdp_fallback": "EHGDPHY Index", "cpi": "PHCPIYOY Index"},
    "Poland":        {"gdp": "ECGDPL Index", "gdp_fallback": "EHGDPLY Index", "cpi": "POCPIYOY Index"},
    "Saudi Arabia":  {"gdp": "ECGDSA Index", "gdp_fallback": "EHGDSAY Index", "cpi": None},
    "Singapore":     {"gdp": "ECGDSG Index", "gdp_fallback": "EHGDSGY Index", "cpi": "SICPIYOY Index"},
    "South Africa":  {"gdp": "ECGDZA Index", "gdp_fallback": "EHGDZAY Index", "cpi": "SACPIYOY Index"},
    "Spain":         {"gdp": "ECGDES Index", "gdp_fallback": "EHGDESY Index", "cpi": "SPCPIYOY Index"},
    "Sweden":        {"gdp": "ECGDSE Index", "gdp_fallback": "EHGDSEY Index", "cpi": "SWCPIYOY Index"},
    "Switzerland":   {"gdp": "ECGDSW Index", "gdp_fallback": "EHGDSWY Index", "cpi": "SZCPIYOY Index"},
    "Taiwan":        {"gdp": "ECGDTW Index", "gdp_fallback": "EHGDTWY Index", "cpi": "TWCPIYOY Index"},
    "Thailand":      {"gdp": "ECGDTH Index", "gdp_fallback": "EHGDTHY Index", "cpi": "THCPIYOY Index"},
    "Turkey":        {"gdp": "ECGDTU Index", "gdp_fallback": "EHGDTUY Index", "cpi": "TUCPIYOY Index"},
    "U.K.":          {"gdp": "ECGDGB Index", "gdp_fallback": "EHGDGBY Index", "cpi": "UKRPCJYR Index"},
    "U.S.":          {"gdp": "ECGDUS Index", "gdp_fallback": "EHGDUSY Index", "cpi": "CPI YOY Index"},
    "US SmallCap":   {"gdp": "ECGDUS Index", "gdp_fallback": "EHGDUSY Index", "cpi": "CPI YOY Index"},
    "Vietnam":       {"gdp": "ECGDVN Index", "gdp_fallback": "EHGDVNY Index", "cpi": None},
}

# ── Phase 2: DDIS — Sovereign external debt metrics ──────────────────────
# Bloomberg sovereign external debt tickers accessible via BLPAPI.
# These pull total external debt (in USD millions) from IMF/BIS data relayed
# through Bloomberg. Ticker pattern: [CC]EXDBT Index or [CC]EXDBTG Index.
# NOTE: DDIS proper maturity distribution requires terminal-side ticker
# discovery (DDIS function on Bloomberg Terminal). These tickers are best-effort;
# if unavailable, DDIS data will be empty — not critical since IMF WEO
# debt data already in the ASADO database covers debt-to-GDP.
COUNTRY_DEBT_TICKERS = {
    "Australia":     {"debt_gdp": "AUDEGDP Index"},
    "Brazil":        {"debt_gdp": "BZDEGDP Index"},
    "Canada":        {"debt_gdp": "CADEGDP Index"},
    "Chile":         {"debt_gdp": None},
    "ChinaA":        {"debt_gdp": None},
    "ChinaH":        {"debt_gdp": None},
    "Denmark":       {"debt_gdp": None},
    "France":        {"debt_gdp": "FRDEGDP Index"},
    "Germany":       {"debt_gdp": "DEDEGDP Index"},
    "Hong Kong":     {"debt_gdp": None},
    "India":         {"debt_gdp": "INDEGDP Index"},
    "Indonesia":     {"debt_gdp": "IDDEGDP Index"},
    "Italy":         {"debt_gdp": "ITDEGDP Index"},
    "Japan":         {"debt_gdp": "JPDEGDP Index"},
    "Korea":         {"debt_gdp": "KODEGDP Index"},
    "Malaysia":      {"debt_gdp": None},
    "Mexico":        {"debt_gdp": "MXDEGDP Index"},
    "NASDAQ":        {"debt_gdp": "USDEGDP Index"},
    "Netherlands":   {"debt_gdp": None},
    "Philippines":   {"debt_gdp": None},
    "Poland":        {"debt_gdp": "PLDEGDP Index"},
    "Saudi Arabia":  {"debt_gdp": None},
    "Singapore":     {"debt_gdp": None},
    "South Africa":  {"debt_gdp": "ZADEGDP Index"},
    "Spain":         {"debt_gdp": "ESDEGDP Index"},
    "Sweden":        {"debt_gdp": None},
    "Switzerland":   {"debt_gdp": None},
    "Taiwan":        {"debt_gdp": None},
    "Thailand":      {"debt_gdp": "THDEGDP Index"},
    "Turkey":        {"debt_gdp": "TRDEGDP Index"},
    "U.K.":          {"debt_gdp": "GBDEGDP Index"},
    "U.S.":          {"debt_gdp": "USDEGDP Index"},
    "US SmallCap":   {"debt_gdp": "USDEGDP Index"},
    "Vietnam":       {"debt_gdp": None},
}

# ── Phase 2B: ETF passive / creation-redemption structure ────────────────
# Each T2 country is mapped to one liquid U.S.-listed ETF proxy so we can
# retrieve a durable, automatable read on ETF AUM, net creations/redemptions,
# and basket mechanics. China is split explicitly:
#   - ChinaA  → ASHR (onshore A-shares proxy)
#   - ChinaH  → FXI  (offshore/H-share large-cap proxy)
COUNTRY_ETF_TICKERS = {
    "Australia": "EWA US Equity",
    "Brazil": "EWZ US Equity",
    "Canada": "EWC US Equity",
    "Chile": "ECH US Equity",
    "ChinaA": "ASHR US Equity",
    "ChinaH": "FXI US Equity",
    "Denmark": "EDEN US Equity",
    "France": "EWQ US Equity",
    "Germany": "EWG US Equity",
    "Hong Kong": "EWH US Equity",
    "India": "INDA US Equity",
    "Indonesia": "EIDO US Equity",
    "Italy": "EWI US Equity",
    "Japan": "EWJ US Equity",
    "Korea": "EWY US Equity",
    "Malaysia": "EWM US Equity",
    "Mexico": "EWW US Equity",
    "NASDAQ": "QQQ US Equity",
    "Netherlands": "EWN US Equity",
    "Philippines": "EPHE US Equity",
    "Poland": "EPOL US Equity",
    "Saudi Arabia": "KSA US Equity",
    "Singapore": "EWS US Equity",
    "South Africa": "EZA US Equity",
    "Spain": "EWP US Equity",
    "Sweden": "EWD US Equity",
    "Switzerland": "EWL US Equity",
    "Taiwan": "EWT US Equity",
    "Thailand": "THD US Equity",
    "Turkey": "TUR US Equity",
    "U.K.": "EWU US Equity",
    "U.S.": "SPY US Equity",
    "US SmallCap": "IWM US Equity",
    "Vietnam": "VNM US Equity",
}

ETF_STATIC_FIELD_MAP = {
    "FUND_CREATION_UNIT_SIZE": "MS_ETF_Creation_Unit_Size_Shares",
    "CREATION_FEE": "MS_ETF_Creation_Fee_USD",
    "FUND_REDEMPTION_FLAT": "MS_ETF_Redemption_Fee_USD",
}

PASSIVE_DISTORTION_COMPONENTS = (
    "MS_Passive_AUM_to_MarketCap",
    "MS_Index_Weight",
    "MS_Index_Weight_Change",
    "MS_ETF_NetFlow_to_MarketCap",
)

# ── Phase 3: PMI — Purchasing Managers' Indices ──────────────────────────
# S&P Global/Markit PMI tickers follow pattern: MPMI[CC]MA (Manufacturing),
# MPMI[CC]SA (Services). Gotcha: Japan uses "JA" not "JN" in PMI tickers.
COUNTRY_PMI_TICKERS = {
    "Australia":     {"mfg": "MPMIAUMA Index", "svc": "MPMIAUSA Index"},
    "Brazil":        {"mfg": "MPMIBZMA Index", "svc": "MPMIBZSA Index"},
    "Canada":        {"mfg": "MPMICAMA Index", "svc": "MPMICASA Index"},
    "Chile":         {"mfg": None,              "svc": None},
    "ChinaA":        {"mfg": "MPMICNMA Index", "svc": "MPMICNSA Index"},
    "ChinaH":        {"mfg": "MPMICNMA Index", "svc": "MPMICNSA Index"},
    "Denmark":       {"mfg": None,              "svc": None},
    "France":        {"mfg": "MPMIFRMA Index", "svc": "MPMIFRSA Index"},
    "Germany":       {"mfg": "MPMIDEMA Index", "svc": "MPMIDESA Index"},
    "Hong Kong":     {"mfg": "MPMIHKMA Index", "svc": None},
    "India":         {"mfg": "MPMIINMA Index", "svc": "MPMIINSA Index"},
    "Indonesia":     {"mfg": "MPMIIDMA Index", "svc": None},
    "Italy":         {"mfg": "MPMIITMA Index", "svc": "MPMIITSA Index"},
    "Japan":         {"mfg": "JNPMMAFI Index", "svc": "JNPMSVFI Index"},
    "Korea":         {"mfg": "MPMIKOMA Index", "svc": None},
    "Malaysia":      {"mfg": "MPMIMYMA Index", "svc": None},
    "Mexico":        {"mfg": "MPMIMXMA Index", "svc": None},
    "NASDAQ":        {"mfg": "MPMIUSMA Index", "svc": "MPMIUSSA Index"},
    "Netherlands":   {"mfg": "MPMINLMA Index", "svc": None},
    "Philippines":   {"mfg": "MPMIPHMA Index", "svc": None},
    "Poland":        {"mfg": "MPMIPLMA Index", "svc": None},
    "Saudi Arabia":  {"mfg": "MPMISAMA Index", "svc": None},
    "Singapore":     {"mfg": "MPMISGMA Index", "svc": None},
    "South Africa":  {"mfg": "MPMIZAMA Index", "svc": None},
    "Spain":         {"mfg": "MPMIESMA Index", "svc": "MPMIESSA Index"},
    "Sweden":        {"mfg": "MPMISEMA Index", "svc": "MPMISESA Index"},
    "Switzerland":   {"mfg": None,              "svc": None},
    "Taiwan":        {"mfg": "MPMITWMA Index", "svc": None},
    "Thailand":      {"mfg": "MPMITHMA Index", "svc": None},
    "Turkey":        {"mfg": "MPMITRMA Index", "svc": None},
    "U.K.":          {"mfg": "MPMIGBMA Index", "svc": "MPMIGBSA Index"},
    "U.S.":          {"mfg": "MPMIUSMA Index", "svc": "MPMIUSSA Index"},
    "US SmallCap":   {"mfg": "MPMIUSMA Index", "svc": "MPMIUSSA Index"},
    "Vietnam":       {"mfg": "MPMIVNMA Index", "svc": None},
}

# ── Phase 3: M2 Money Supply YoY ─────────────────────────────────────────
# No uniform pattern; some confirmed tickers plus two candidate patterns
# tried per country: [CC]M2YOY Index and [CC]MSM2Y Index.
COUNTRY_M2_TICKERS = {
    "Australia":     ["AUM2YOY Index",   "AUMSM2Y Index"],
    "Brazil":        ["BZM2YOY Index",   "BZMSM2Y Index"],
    "Canada":        ["CAM2YOY Index",   "CAMSM2Y Index"],
    "Chile":         ["CLM2YOY Index",   "CLMSM2Y Index"],
    "ChinaA":        ["CNMS2YOY Index"],
    "ChinaH":        ["CNMS2YOY Index"],
    "Denmark":       ["DKM2YOY Index",   "DKMSM2Y Index"],
    "France":        ["FRM2YOY Index",   "FRMSM2Y Index"],
    "Germany":       ["DEM2YOY Index",   "DEMSM2Y Index"],
    "Hong Kong":     ["HKM2YOY Index",   "HKMSM2Y Index"],
    "India":         ["INM2YOY Index",   "INMSM2Y Index"],
    "Indonesia":     ["IDM2YOY Index"],
    "Italy":         ["ITM2YOY Index",   "ITMSM2Y Index"],
    "Japan":         ["JMNSM2Y Index"],
    "Korea":         ["KOM2YOY Index",   "KOMSM2Y Index"],
    "Malaysia":      ["MYM2YOY Index",   "MYMSM2Y Index"],
    "Mexico":        ["MXM2YOY Index",   "MXMSM2Y Index"],
    "NASDAQ":        ["M2 YOY Index"],
    "Netherlands":   ["NLM2YOY Index",   "NLMSM2Y Index"],
    "Philippines":   ["PHM2YOY Index",   "PHMSM2Y Index"],
    "Poland":        ["PLM2YOY Index",   "PLMSM2Y Index"],
    "Saudi Arabia":  ["SAM2YOY Index",   "SAMSM2Y Index"],
    "Singapore":     ["SGM2YOY Index",   "SGMSM2Y Index"],
    "South Africa":  ["ZAM2YOY Index",   "ZAMSM2Y Index"],
    "Spain":         ["ESM2YOY Index",   "ESMSM2Y Index"],
    "Sweden":        ["SEM2YOY Index",   "SEMSM2Y Index"],
    "Switzerland":   ["SWM2YOY Index",   "SWMSM2Y Index"],
    "Taiwan":        ["TWM2YOY Index",   "TWMSM2Y Index"],
    "Thailand":      ["THM2YOY Index",   "THMSM2Y Index"],
    "Turkey":        ["TRM2YOY Index",   "TRMSM2Y Index"],
    "U.K.":          ["GBM2YOY Index",   "GBMSM2Y Index"],
    "U.S.":          ["M2 YOY Index"],
    "US SmallCap":   ["M2 YOY Index"],
    "Vietnam":       ["VNM2YOY Index",   "VNMSM2Y Index"],
}


# ── Helpers ───────────────────────────────────────────────────────────────

# =============================================================================
# BLUEPRINT GUARD (v1.2, 2026-11-14)
# =============================================================================

def load_blueprint_securities(path: Path = WORKER_BLUEPRINT_JSON) -> set:
    """Securities this collector may request: config/monthly_worker.json
    bloomberg_requests[].security plus the connectivity ping. Raises if the
    blueprint is missing or empty — never falls back to the full ticker maps."""
    cfg = json.loads(Path(path).read_text())
    requests = cfg.get("bloomberg_requests") or []
    names = {r["security"] for r in requests if r.get("security")}
    if not names:
        raise RuntimeError(f"{path}: no bloomberg_requests — refusing to run unrestricted")
    return names | {PING_SECURITY}


class BlueprintGuardedBBG:
    """Wraps an open BBG session so only blueprint securities reach Bloomberg.

    A non-blueprint security is answered locally with an empty result
    (hist -> [], ref -> {}), exactly what the collectors already handle for a
    ticker with no data, and is logged once. Only the methods this collector
    uses are exposed (hist, ref, ping); any other BBG method raises so a
    future edit cannot bypass the guard unnoticed."""

    def __init__(self, bbg: BBG, allowed: set):
        self._bbg = bbg
        self.allowed = set(allowed)
        self.skipped: Dict[str, int] = {}
        self.sent: set = set()

    def _permit(self, security: str) -> bool:
        if security in self.allowed:
            self.sent.add(security)
            return True
        if security not in self.skipped:
            logger.info(f"  SKIP (not in monthly_worker.json blueprint): {security}")
        self.skipped[security] = self.skipped.get(security, 0) + 1
        return False

    def hist(self, security: str, fields, start_date: str, end_date: str, **kwargs):
        if not self._permit(security):
            return []
        return self._bbg.hist(security, fields, start_date, end_date, **kwargs)

    def ref(self, security: str, fields):
        if not self._permit(security):
            return {}
        return self._bbg.ref(security, fields)

    def ping(self) -> bool:
        return self._bbg.ping()

    def __getattr__(self, name):
        raise AttributeError(
            f"BBG.{name} is not permitted through BlueprintGuardedBBG "
            f"(collect_bloomberg.py only uses hist/ref/ping)")


def load_country_mapping() -> Dict[str, Dict]:
    """Load country_mapping.json."""
    with open(CONFIG_DIR / "country_mapping.json") as f:
        return json.load(f)["countries"]


def build_wb_to_t2(country_mapping: Dict[str, Dict]) -> Dict[str, List[str]]:
    """Build World Bank code -> T2 country mapping."""
    wb_to_t2: Dict[str, List[str]] = {}
    for t2_name, codes in country_mapping.items():
        wb_code = codes.get("wb")
        if wb_code:
            wb_to_t2.setdefault(wb_code, []).append(t2_name)
    return wb_to_t2


def _cache_path(category: str) -> Path:
    return RAW_DIR / f"{category}.parquet"


def _is_cached(path: Path, force: bool) -> bool:
    if force or not path.exists():
        return False
    age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
    return age < timedelta(hours=CACHE_HOURS)


def backup_panel():
    """Create timestamped backup of existing panel before overwriting."""
    if PANEL_PQ.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = BACKUP_DIR / f"bloomberg_factors_panel_{ts}.parquet"
        shutil.copy2(PANEL_PQ, dest)
        logger.info(f"  Backed up existing panel → {dest.name}")


def load_existing_panel() -> Optional[pd.DataFrame]:
    """Load existing bloomberg panel if it exists (for source-level merge)."""
    if PANEL_PQ.exists():
        df = pd.read_parquet(PANEL_PQ)
        df["date"] = pd.to_datetime(df["date"])
        logger.info(f"  Existing panel loaded: {len(df):,} rows, "
                     f"{df['variable'].nunique()} variables")
        return df
    return None


def to_monthly_first(dates: pd.Series) -> pd.Series:
    """Convert dates to first-of-month for ASADO standard alignment."""
    return dates.dt.to_period("M").dt.to_timestamp()


def _coerce_float(value: Any) -> Optional[float]:
    """Convert Bloomberg string-ish payloads to floats when possible."""
    if value is None:
        return None
    if isinstance(value, (int, float, np.number)):
        return float(value)

    text = str(value).strip().replace(",", "")
    if text in {"", "N/A", "NA", "None", "null"}:
        return None

    try:
        return float(text)
    except ValueError:
        return None


def _hist_to_df(hist_data: list, ticker: str, variable: str,
                country: str, field: str = "PX_LAST") -> pd.DataFrame:
    """Convert BBG hist() output to a tidy DataFrame row set."""
    if not hist_data:
        return pd.DataFrame()

    rows = []
    for point in hist_data:
        val = point.get(field)
        if val is None:
            continue
        try:
            rows.append({
                "date": pd.to_datetime(point["date"]),
                "value": float(val),
            })
        except (ValueError, TypeError):
            continue

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df["date"] = to_monthly_first(df["date"])
    df = df.groupby("date", as_index=False)["value"].last()
    df["country"] = country
    df["variable"] = variable
    df["source"] = "bloomberg"
    return df[["date", "country", "value", "variable", "source"]]


def _fetch_world_bank_indicator(
    wb_codes: List[str],
    indicator: str,
    cache_name: str,
    force: bool,
) -> List[dict]:
    """Fetch a World Bank indicator payload and cache the raw JSON rows."""
    cache = _cache_path(cache_name)
    if _is_cached(cache, force):
        return pd.read_parquet(cache).to_dict("records")

    if not wb_codes:
        return []

    country_batch = ";".join(wb_codes)
    query = urlencode({"format": "json", "per_page": 20000})
    url = f"{WORLD_BANK_API_BASE}/country/{country_batch}/indicator/{indicator}?{query}"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})

    with urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))

    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
    pd.DataFrame(rows).to_parquet(cache, index=False)
    return rows


def fetch_world_bank_market_cap_usd(country_mapping: Dict[str, Dict], force: bool) -> pd.DataFrame:
    """Fetch annual listed-equity market cap in current USD for tracked countries."""
    wb_to_t2 = build_wb_to_t2(country_mapping)
    wb_codes = sorted(wb_to_t2)
    rows = _fetch_world_bank_indicator(
        wb_codes=wb_codes,
        indicator=WORLD_BANK_MARKET_CAP_USD_INDICATOR,
        cache_name="worldbank_market_cap_usd",
        force=force,
    )

    records: List[Dict[str, Any]] = []
    for row in rows:
        wb_code = row.get("countryiso3code")
        year = str(row.get("date", ""))
        value = row.get("value")
        if wb_code not in wb_to_t2 or not year.isdigit() or value in (None, ""):
            continue

        dt = pd.Timestamp(int(year), 12, 1)
        for t2_name in wb_to_t2[wb_code]:
            records.append(
                {
                    "date": dt,
                    "country": t2_name,
                    "market_cap_usd": float(value),
                }
            )

    if not records:
        return pd.DataFrame(columns=["date", "country", "market_cap_usd"])

    result = pd.DataFrame(records)
    result = (
        result.sort_values(["country", "date"])
        .drop_duplicates(subset=["date", "country"], keep="last")
        .reset_index(drop=True)
    )
    return result


def _merge_latest_market_cap(series_df: pd.DataFrame, market_cap_df: pd.DataFrame) -> pd.DataFrame:
    """Attach the latest available annual market cap to a monthly series."""
    if series_df.empty or market_cap_df.empty:
        return pd.DataFrame()

    merged_parts: List[pd.DataFrame] = []

    for country in sorted(set(series_df["country"]) & set(market_cap_df["country"])):
        left = series_df[series_df["country"] == country].sort_values("date").copy()
        right = market_cap_df[market_cap_df["country"] == country].sort_values("date").copy()
        if left.empty or right.empty:
            continue

        merged = pd.merge_asof(
            left,
            right[["date", "market_cap_usd"]],
            on="date",
            direction="backward",
        )
        merged["country"] = country
        merged_parts.append(merged)

    if not merged_parts:
        return pd.DataFrame()

    combined = pd.concat(merged_parts, ignore_index=True)
    return combined[combined["market_cap_usd"].notna() & (combined["market_cap_usd"] > 0)].copy()


def _percentile_score(series: pd.Series) -> pd.Series:
    return series.rank(method="average", pct=True, ascending=True) * 100.0


def compute_index_weight_proxies(market_cap_df: pd.DataFrame) -> pd.DataFrame:
    """Convert annual country market caps into transparent index-weight proxies."""
    if market_cap_df.empty:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    weights = market_cap_df.copy()
    totals = weights.groupby("date")["market_cap_usd"].transform("sum")
    weights = weights[totals > 0].copy()
    if weights.empty:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    weights["value"] = weights["market_cap_usd"] / totals[totals > 0] * 100.0
    weights["variable"] = "MS_Index_Weight"
    weights["source"] = "bloomberg"
    weight_panel = weights[["date", "country", "value", "variable", "source"]].copy()

    changes = weight_panel.copy()
    changes = changes.sort_values(["country", "date"])
    changes["value"] = changes.groupby("country")["value"].diff()
    changes = changes.dropna(subset=["value"]).copy()
    changes["variable"] = "MS_Index_Weight_Change"

    return pd.concat([weight_panel, changes], ignore_index=True)


def compute_passive_ratio_proxies(etf_panel: pd.DataFrame, market_cap_df: pd.DataFrame) -> pd.DataFrame:
    """Combine ETF AUM/flows with market cap to derive passive-share ratios."""
    if etf_panel.empty or market_cap_df.empty:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    frames: List[pd.DataFrame] = []

    aum = etf_panel[etf_panel["variable"] == "MS_Country_ETF_AUM_USD"][["date", "country", "value"]].copy()
    aum_ratio = _merge_latest_market_cap(aum, market_cap_df)
    if not aum_ratio.empty:
        aum_ratio["value"] = aum_ratio["value"] / aum_ratio["market_cap_usd"] * 100.0
        aum_ratio["variable"] = "MS_Passive_AUM_to_MarketCap"
        aum_ratio["source"] = "bloomberg"
        frames.append(aum_ratio[["date", "country", "value", "variable", "source"]])

    flows = etf_panel[etf_panel["variable"] == "MS_Country_ETF_NetFlow_USD"][["date", "country", "value"]].copy()
    flow_ratio = _merge_latest_market_cap(flows, market_cap_df)
    if not flow_ratio.empty:
        flow_ratio["value"] = flow_ratio["value"] / flow_ratio["market_cap_usd"] * 100.0
        flow_ratio["variable"] = "MS_ETF_NetFlow_to_MarketCap"
        flow_ratio["source"] = "bloomberg"
        frames.append(flow_ratio[["date", "country", "value", "variable", "source"]])

    if not frames:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    return pd.concat(frames, ignore_index=True)


def compute_passive_flow_distortion(panel: pd.DataFrame) -> pd.DataFrame:
    """Build a transparent passive-flow distortion score from available proxies."""
    subset = panel[panel["variable"].isin(PASSIVE_DISTORTION_COMPONENTS)].copy()
    if subset.empty:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    pivot = subset.pivot_table(
        index=["date", "country"],
        columns="variable",
        values="value",
        aggfunc="last",
    ).reset_index()
    if pivot.empty:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    score_columns: List[str] = []
    for variable in PASSIVE_DISTORTION_COMPONENTS:
        if variable not in pivot.columns:
            continue
        score_col = f"score__{variable}"
        pivot[score_col] = pivot.groupby("date")[variable].transform(_percentile_score)
        score_columns.append(score_col)

    if not score_columns:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    pivot["component_count"] = pivot[score_columns].notna().sum(axis=1)
    pivot["value"] = pivot[score_columns].mean(axis=1, skipna=True)
    pivot = pivot[pivot["component_count"] >= 2].copy()
    if pivot.empty:
        return pd.DataFrame(columns=["date", "country", "value", "variable", "source"])

    pivot["variable"] = "MS_Passive_Flow_Distortion"
    pivot["source"] = "bloomberg"
    return pivot[["date", "country", "value", "variable", "source"]]


# =============================================================================
# COLLECTOR 1: GOVERNMENT BOND YIELDS (2Y, 5Y, 10Y, 30Y)
# =============================================================================

def collect_bond_yields(bbg: BBG, force: bool) -> pd.DataFrame:
    """Pull monthly government bond yields for all 34 countries."""
    logger.info("[1/11] Government Bond Yields (2Y, 5Y, 10Y, 30Y) ...")

    cache = _cache_path("bond_yields")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []

    tenors = {
        "bond_2y":  "BBG_Govt_Bond_2Y",
        "bond_5y":  "BBG_Govt_Bond_5Y",
        "bond_10y": "BBG_Govt_Bond_10Y",
        "bond_30y": "BBG_Govt_Bond_30Y",
    }

    total_tickers = sum(
        1 for c in COUNTRY_TICKERS.values()
        for t in tenors if c.get(t) is not None
    )
    pulled = 0
    errors = 0

    for country, tickers in COUNTRY_TICKERS.items():
        for tenor_key, variable_name in tenors.items():
            ticker = tickers.get(tenor_key)
            if ticker is None:
                continue

            # "* Govt" generics carry PRICE in PX_LAST; the yield lives in
            # YLD_YTM_MID (audit 2026-06-11). "* Index" generics are yields.
            field = "YLD_YTM_MID" if ticker.endswith(" Govt") else "PX_LAST"
            try:
                hist = bbg.hist(ticker, field, HIST_START, end_date,
                                periodicity="MONTHLY")
                df = _hist_to_df(hist, ticker, variable_name, country, field=field)
                if not df.empty:
                    frames.append(df)
                    pulled += 1
                else:
                    logger.debug(f"  No data: {country} {tenor_key} ({ticker})")
            except Exception as e:
                errors += 1
                logger.warning(f"  Error: {country} {tenor_key} ({ticker}): {e}")

    logger.info(f"  Pulled {pulled}/{total_tickers} series ({errors} errors)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  Bond yields: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# COLLECTOR 2: SOVEREIGN CDS SPREADS (5Y)
# =============================================================================

def collect_cds_spreads(bbg: BBG, force: bool) -> pd.DataFrame:
    """Pull monthly sovereign 5Y CDS spreads."""
    logger.info("[2/11] Sovereign 5Y CDS Spreads ...")

    cache = _cache_path("cds_spreads")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []
    pulled = 0
    errors = 0

    cds_countries = {c: t["cds_5y"] for c, t in COUNTRY_TICKERS.items()
                     if t.get("cds_5y") is not None}

    for country, ticker in cds_countries.items():
        try:
            hist = bbg.hist(ticker, "PX_LAST", HIST_START, end_date,
                            periodicity="MONTHLY")
            df = _hist_to_df(hist, ticker, "BBG_CDS_5Y", country)
            if not df.empty:
                frames.append(df)
                pulled += 1
        except Exception as e:
            errors += 1
            logger.warning(f"  Error: {country} CDS ({ticker}): {e}")

    logger.info(f"  Pulled {pulled}/{len(cds_countries)} countries ({errors} errors)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  CDS spreads: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# COLLECTOR 3: INFLATION BREAKEVEN RATES
# =============================================================================

def collect_breakevens(bbg: BBG, force: bool) -> pd.DataFrame:
    """Pull monthly inflation breakeven rates (where available)."""
    logger.info("[3/11] Inflation Breakeven Rates ...")

    cache = _cache_path("breakevens")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []
    pulled = 0
    errors = 0

    be_countries = {c: t["breakeven_10y"] for c, t in COUNTRY_TICKERS.items()
                    if t.get("breakeven_10y") is not None}

    for country, ticker in be_countries.items():
        try:
            hist = bbg.hist(ticker, "PX_LAST", HIST_START, end_date,
                            periodicity="MONTHLY")
            df = _hist_to_df(hist, ticker, "BBG_Breakeven_10Y", country)
            if not df.empty:
                frames.append(df)
                pulled += 1
        except Exception as e:
            errors += 1
            logger.warning(f"  Error: {country} breakeven ({ticker}): {e}")

    logger.info(f"  Pulled {pulled}/{len(be_countries)} countries ({errors} errors)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  Breakevens: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# COLLECTOR 4: SOVEREIGN CREDIT RATINGS (SNAPSHOT)
# =============================================================================

# Letter ratings -> 21-point numeric scale (AAA/Aaa = 21 ... C = 1, D/SD = 0).
# The panel's tidy schema requires DOUBLE values; raw letters crash the final
# parquet write (found 2026-06-11). Higher = better credit, so deltas and
# cross-sections work like any other factor.
RATING_SCALE = {
    # S&P / Fitch                     # Moody's
    "AAA": 21,                        "Aaa": 21,
    "AA+": 20, "AA": 19, "AA-": 18,   "Aa1": 20, "Aa2": 19, "Aa3": 18,
    "A+": 17, "A": 16, "A-": 15,      "A1": 17, "A2": 16, "A3": 15,
    "BBB+": 14, "BBB": 13, "BBB-": 12, "Baa1": 14, "Baa2": 13, "Baa3": 12,
    "BB+": 11, "BB": 10, "BB-": 9,    "Ba1": 11, "Ba2": 10, "Ba3": 9,
    "B+": 8, "B": 7, "B-": 6,         "B1": 8, "B2": 7, "B3": 6,
    "CCC+": 5, "CCC": 4, "CCC-": 3,   "Caa1": 5, "Caa2": 4, "Caa3": 3,
    "CC": 2, "C": 1,                  "Ca": 2,
    "D": 0, "SD": 0, "RD": 0,
}


def _rating_to_score(raw: str) -> Optional[float]:
    """Map a Bloomberg rating string to the 21-point scale.

    Strips common Bloomberg suffixes: 'u' (unsolicited), '*+'/'*-' (watch),
    '(P)' (provisional), 'e' (expected). Returns None (and the caller logs)
    for anything unmappable — never a silent guess.
    """
    s = str(raw).strip()
    for token in ("*+", "*-", "(P)", " PRELIM"):
        s = s.replace(token, "")
    s = s.strip().rstrip("ue").strip()
    return float(RATING_SCALE[s]) if s in RATING_SCALE else None


def collect_credit_ratings(bbg: BBG, force: bool) -> pd.DataFrame:
    """Pull current sovereign credit ratings (S&P, Moody's, Fitch) as
    numeric 21-point scores (see RATING_SCALE)."""
    logger.info("[4/11] Sovereign Credit Ratings (S&P, Moody's, Fitch) ...")

    cache = _cache_path("credit_ratings")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        cached = pd.read_parquet(cache)
        # Older caches stored raw letters (object OR arrow-string dtype);
        # convert idempotently on load.
        if not cached.empty and not pd.api.types.is_numeric_dtype(cached["value"]):
            cached["value"] = cached["value"].map(_rating_to_score)
            cached = cached.dropna(subset=["value"])
            cached["value"] = cached["value"].astype(float)
        return cached

    today = pd.Timestamp.now().normalize()
    today_first = to_monthly_first(pd.Series([today]))[0]

    tickers_to_pull = {}
    for country, t in COUNTRY_TICKERS.items():
        if country in RATING_TICKER_OVERRIDES:
            rating_ticker = RATING_TICKER_OVERRIDES[country]
        else:
            rating_ticker = t.get("bond_10y")
        if rating_ticker:
            tickers_to_pull[country] = rating_ticker

    bbg_fields = list(RATING_FIELDS.keys())

    frames = []
    pulled = 0
    errors = 0

    for country, ticker in tickers_to_pull.items():
        try:
            data = bbg.ref(ticker, bbg_fields)
            if "error" in data:
                logger.warning(f"  Error: {country} ratings ({ticker}): {data['error']}")
                errors += 1
                continue

            for bbg_field, variable_name in RATING_FIELDS.items():
                val = data.get(bbg_field)
                if val is None or val == "":
                    continue
                score = _rating_to_score(val)
                if score is None:
                    logger.warning(f"  Unmappable rating {country} {variable_name}: {val!r} — skipped")
                    continue
                frames.append({
                    "date": today_first,
                    "country": country,
                    "value": score,
                    "variable": variable_name,
                    "source": "bloomberg",
                })
            pulled += 1

        except Exception as e:
            errors += 1
            logger.warning(f"  Error: {country} ratings ({ticker}): {e}")

    logger.info(f"  Pulled {pulled}/{len(tickers_to_pull)} countries ({errors} errors)")

    if frames:
        result = pd.DataFrame(frames)
        result["date"] = pd.to_datetime(result["date"])
        result.to_parquet(cache, index=False)
        logger.info(f"  Ratings: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# DERIVED SIGNALS
# =============================================================================

def compute_yield_curve_slope(panel: pd.DataFrame) -> pd.DataFrame:
    """Compute 10Y-2Y yield curve slope from existing bond yield data."""
    logger.info("  Computing derived signal: Yield Curve Slope (10Y-2Y) ...")

    y10 = panel[panel["variable"] == "BBG_Govt_Bond_10Y"][["date", "country", "value"]].copy()
    y2 = panel[panel["variable"] == "BBG_Govt_Bond_2Y"][["date", "country", "value"]].copy()

    if y10.empty or y2.empty:
        logger.warning("  Cannot compute slope — missing 10Y or 2Y data")
        return pd.DataFrame()

    merged = y10.merge(y2, on=["date", "country"], suffixes=("_10y", "_2y"))
    if merged.empty:
        return pd.DataFrame()

    merged["value"] = merged["value_10y"] - merged["value_2y"]
    merged["variable"] = "BBG_Yield_Curve_10Y2Y"
    merged["source"] = "bloomberg"

    result = merged[["date", "country", "value", "variable", "source"]].copy()
    logger.info(f"  Yield curve slope: {len(result):,} rows, "
                 f"{result['country'].nunique()} countries")
    return result


# =============================================================================
# COLLECTOR 5: MARKET-IMPLIED DEFAULT PROBABILITY (DERIVED FROM CDS)
# =============================================================================

def compute_mipd(cds_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute Market-Implied Probability of Default from CDS spreads.

    Uses the reduced-form hazard rate model:
        MIPD_5Y = 1 - exp(-spread_bps / 10000 * tenor / (1 - recovery))

    Standard assumptions: 5Y tenor, 40% recovery rate (ISDA standard).
    """
    logger.info("  Computing derived signal: MIPD (from CDS spreads) ...")

    if cds_df.empty:
        logger.warning("  Cannot compute MIPD — no CDS data")
        return pd.DataFrame()

    TENOR = 5.0
    RECOVERY = 0.40

    df = cds_df[cds_df["variable"] == "BBG_CDS_5Y"].copy()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])

    if df.empty:
        return pd.DataFrame()

    df["value"] = 1 - np.exp(-df["value"] / 10000 * TENOR / (1 - RECOVERY))
    df["variable"] = "BBG_MIPD_5Y"

    logger.info(f"  MIPD: {len(df):,} rows, {df['country'].nunique()} countries")
    return df[["date", "country", "value", "variable", "source"]].copy()


# =============================================================================
# COLLECTOR 6: OIS SWAP RATES + SOVEREIGN Z-SPREAD
# =============================================================================

def collect_ois_swap_rates(bbg: BBG, force: bool) -> pd.DataFrame:
    """Pull 10Y OIS/IRS swap rates and compute Z-spread vs govt bonds."""
    logger.info("[6/11] OIS 10Y Swap Rates ...")

    cache = _cache_path("ois_swap_rates")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []
    pulled = 0
    errors = 0

    ois_countries = {c: t for c, t in COUNTRY_OIS_10Y.items() if t is not None}
    seen_tickers = set()

    for country, ticker in ois_countries.items():
        if ticker in seen_tickers:
            continue
        seen_tickers.add(ticker)

        try:
            hist = bbg.hist(ticker, "PX_LAST", HIST_START, end_date,
                            periodicity="MONTHLY")
            if not hist:
                continue

            rows = []
            for point in hist:
                val = point.get("PX_LAST")
                if val is None:
                    continue
                try:
                    rows.append({
                        "date": pd.to_datetime(point["date"]),
                        "value": float(val),
                    })
                except (ValueError, TypeError):
                    continue

            if rows:
                df_raw = pd.DataFrame(rows)
                df_raw["date"] = to_monthly_first(df_raw["date"])
                df_raw = df_raw.groupby("date", as_index=False)["value"].last()

                for c, t in ois_countries.items():
                    if t == ticker:
                        df_c = df_raw.copy()
                        df_c["country"] = c
                        df_c["variable"] = "BBG_OIS_10Y"
                        df_c["source"] = "bloomberg"
                        frames.append(df_c[["date", "country", "value",
                                           "variable", "source"]])
                pulled += 1
        except Exception as e:
            errors += 1
            logger.warning(f"  Error OIS ({ticker}): {e}")

    logger.info(f"  Pulled {pulled}/{len(seen_tickers)} unique tickers ({errors} errors)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  OIS rates: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


def compute_zspread_ois(bond_df: pd.DataFrame,
                        ois_df: pd.DataFrame) -> pd.DataFrame:
    """Compute sovereign Z-spread = 10Y govt yield - 10Y OIS rate."""
    logger.info("  Computing derived signal: Z-Spread vs OIS ...")

    if bond_df.empty or ois_df.empty:
        logger.warning("  Cannot compute Z-spread — missing data")
        return pd.DataFrame()

    b10 = bond_df[bond_df["variable"] == "BBG_Govt_Bond_10Y"][
        ["date", "country", "value"]].copy()
    b10["value"] = pd.to_numeric(b10["value"], errors="coerce")

    ois = ois_df[ois_df["variable"] == "BBG_OIS_10Y"][
        ["date", "country", "value"]].copy()
    ois["value"] = pd.to_numeric(ois["value"], errors="coerce")

    merged = b10.merge(ois, on=["date", "country"], suffixes=("_bond", "_ois"))
    if merged.empty:
        return pd.DataFrame()

    merged["value"] = merged["value_bond"] - merged["value_ois"]
    merged["variable"] = "BBG_ZSpread_OIS_10Y"
    merged["source"] = "bloomberg"

    result = merged[["date", "country", "value", "variable", "source"]].copy()
    logger.info(f"  Z-spread OIS: {len(result):,} rows, "
                 f"{result['country'].nunique()} countries")
    return result


# =============================================================================
# COLLECTOR 7: WIRP — CENTRAL BANK RATE PROBABILITIES
# =============================================================================

def collect_wirp(bbg: BBG, force: bool) -> pd.DataFrame:
    """
    Pull implied policy rate from Bloomberg for each central bank.

    Uses ref() to get the current implied next-meeting rate from the
    central bank policy rate ticker.
    """
    logger.info("[7/11] WIRP — Central Bank Rate Probabilities ...")

    cache = _cache_path("wirp")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    today = pd.Timestamp.now().normalize()
    today_first = to_monthly_first(pd.Series([today]))[0]

    frames = []
    pulled = 0
    errors = 0
    seen = set()

    cb_countries = {c: t for c, t in COUNTRY_CB_TICKER.items() if t is not None}

    for country, ticker in cb_countries.items():
        if ticker in seen:
            continue
        seen.add(ticker)

        try:
            data = bbg.ref(ticker, ["PX_LAST", "NAME"])
            if "error" in data:
                errors += 1
                logger.warning(f"  Error: {country} WIRP ({ticker}): {data['error']}")
                continue

            px_last = data.get("PX_LAST")
            if px_last is None or px_last == "":
                continue

            for c, t in cb_countries.items():
                if t == ticker:
                    frames.append({
                        "date": today_first,
                        "country": c,
                        "value": float(px_last),
                        "variable": "BBG_WIRP_ImpliedRate",
                        "source": "bloomberg",
                    })
            pulled += 1

        except Exception as e:
            errors += 1
            logger.warning(f"  Error: {country} WIRP ({ticker}): {e}")

    # Also try pulling historical policy rates for time series
    end_date = datetime.now().strftime("%Y%m%d")
    hist_frames = []
    seen_hist = set()

    for country, ticker in cb_countries.items():
        if ticker in seen_hist:
            continue
        seen_hist.add(ticker)

        try:
            hist = bbg.hist(ticker, "PX_LAST", HIST_START, end_date,
                            periodicity="MONTHLY")
            if not hist:
                continue

            rows = []
            for point in hist:
                val = point.get("PX_LAST")
                if val is None:
                    continue
                try:
                    rows.append({
                        "date": pd.to_datetime(point["date"]),
                        "value": float(val),
                    })
                except (ValueError, TypeError):
                    continue

            if rows:
                df_raw = pd.DataFrame(rows)
                df_raw["date"] = to_monthly_first(df_raw["date"])
                df_raw = df_raw.groupby("date", as_index=False)["value"].last()

                for c, t in cb_countries.items():
                    if t == ticker:
                        df_c = df_raw.copy()
                        df_c["country"] = c
                        df_c["variable"] = "BBG_WIRP_ImpliedRate"
                        df_c["source"] = "bloomberg"
                        hist_frames.append(df_c[["date", "country", "value",
                                                 "variable", "source"]])
        except Exception as e:
            logger.debug(f"  WIRP hist skip {ticker}: {e}")

    logger.info(f"  Pulled {pulled}/{len(seen)} unique CB tickers ({errors} errors)")

    all_frames = hist_frames
    if not all_frames and frames:
        all_frames = [pd.DataFrame(frames)]

    if all_frames:
        result = pd.concat(all_frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  WIRP: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# COLLECTOR 8: ECFC — CONSENSUS MACRO FORECASTS
# =============================================================================

def collect_ecfc(bbg: BBG, force: bool) -> pd.DataFrame:
    """
    Pull consensus GDP and CPI forecasts from Bloomberg ECFC survey tickers.

    GDP strategy: try ECGD[CC] (consensus) first; if it fails, fall back to
    EHGD[CC]Y (actual GDP YoY).  CPI uses country-specific tickers directly.
    """
    logger.info("[8/11] ECFC — Consensus Macro Forecasts (GDP, CPI) ...")

    cache = _cache_path("ecfc")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []
    pulled = 0
    errors = 0
    seen_tickers = set()
    fallback_used = 0

    for country, tickers in COUNTRY_ECFC_TICKERS.items():
        # ── CPI ──
        cpi_ticker = tickers.get("cpi")
        if cpi_ticker is not None and cpi_ticker not in seen_tickers:
            try:
                hist = bbg.hist(cpi_ticker, "PX_LAST", "20100101", end_date,
                                periodicity="MONTHLY")
                df = _hist_to_df(hist, cpi_ticker, "BBG_ECFC_CPI", country)
                if not df.empty:
                    frames.append(df)
                    pulled += 1
                seen_tickers.add(cpi_ticker)
            except Exception as e:
                errors += 1
                seen_tickers.add(cpi_ticker)
                logger.warning(f"  Error: {country} CPI ({cpi_ticker}): {e}")

        # ── GDP with fallback ──
        gdp_ticker = tickers.get("gdp")
        gdp_fallback = tickers.get("gdp_fallback")
        gdp_ok = False

        if gdp_ticker is not None and gdp_ticker not in seen_tickers:
            try:
                hist = bbg.hist(gdp_ticker, "PX_LAST", "20100101", end_date,
                                periodicity="MONTHLY")
                df = _hist_to_df(hist, gdp_ticker, "BBG_ECFC_GDP", country)
                if not df.empty:
                    frames.append(df)
                    pulled += 1
                    gdp_ok = True
                seen_tickers.add(gdp_ticker)
            except Exception as e:
                errors += 1
                seen_tickers.add(gdp_ticker)
                logger.warning(f"  Error: {country} GDP ({gdp_ticker}): {e}")

        if not gdp_ok and gdp_fallback is not None and gdp_fallback not in seen_tickers:
            try:
                hist = bbg.hist(gdp_fallback, "PX_LAST", "20100101", end_date,
                                periodicity="MONTHLY")
                df = _hist_to_df(hist, gdp_fallback, "BBG_ECFC_GDP", country)
                if not df.empty:
                    frames.append(df)
                    pulled += 1
                    fallback_used += 1
                    logger.info(f"  {country}: GDP fallback ticker worked ({gdp_fallback})")
                seen_tickers.add(gdp_fallback)
            except Exception as e:
                errors += 1
                seen_tickers.add(gdp_fallback)
                logger.debug(f"  {country}: GDP fallback also failed ({gdp_fallback}): {e}")

    # Ensure alias groups share data: whichever alias pulled data, copy to all others
    alias_groups = [
        ["ChinaA", "ChinaH"],
        ["U.S.", "NASDAQ", "US SmallCap"],
    ]
    for group in alias_groups:
        for variable_name in ("BBG_ECFC_GDP", "BBG_ECFC_CPI"):
            # Find which alias in the group has data
            source_df = None
            for member in group:
                match = [f for f in frames
                        if isinstance(f, pd.DataFrame) and not f.empty
                        and f["country"].iloc[0] == member
                        and f["variable"].iloc[0] == variable_name]
                if match:
                    source_df = match[0]
                    break
            if source_df is not None:
                for member in group:
                    already = any(isinstance(f, pd.DataFrame) and not f.empty
                                 and f["country"].iloc[0] == member
                                 and f["variable"].iloc[0] == variable_name
                                 for f in frames)
                    if not already:
                        dup = source_df.copy()
                        dup["country"] = member
                        frames.append(dup)

    logger.info(f"  Pulled {pulled} unique ticker series ({errors} errors, "
                f"{fallback_used} GDP fallbacks used)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  ECFC: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# COLLECTOR 9: DDIS — SOVEREIGN DEBT MATURITY DISTRIBUTION
# =============================================================================

def collect_ddis(bbg: BBG, force: bool) -> pd.DataFrame:
    """
    Pull sovereign debt-to-GDP ratio time series from Bloomberg.

    Uses bdh() on [CC]DEBT2G Index tickers — the standard Bloomberg
    government debt-to-GDP indicators from ECST/WCDM.
    """
    logger.info("[9/11] DDIS — Sovereign Debt Metrics ...")

    cache = _cache_path("ddis")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []
    pulled = 0
    errors = 0
    seen_tickers = set()

    for country, tickers in COUNTRY_DEBT_TICKERS.items():
        ticker = tickers.get("debt_gdp")
        if ticker is None or ticker in seen_tickers:
            if ticker in seen_tickers:
                pass
            continue

        try:
            hist = bbg.hist(ticker, "PX_LAST", "20000101", end_date,
                            periodicity="MONTHLY")
            if not hist:
                seen_tickers.add(ticker)
                continue

            rows = []
            for point in hist:
                val = point.get("PX_LAST")
                if val is None:
                    continue
                try:
                    rows.append({
                        "date": pd.to_datetime(point["date"]),
                        "value": float(val),
                    })
                except (ValueError, TypeError):
                    continue

            if rows:
                df_raw = pd.DataFrame(rows)
                df_raw["date"] = to_monthly_first(df_raw["date"])
                df_raw = df_raw.groupby("date", as_index=False)["value"].last()

                for c, t in COUNTRY_DEBT_TICKERS.items():
                    if t.get("debt_gdp") == ticker:
                        df_c = df_raw.copy()
                        df_c["country"] = c
                        df_c["variable"] = "BBG_Debt_GDP_Ratio"
                        df_c["source"] = "bloomberg"
                        frames.append(df_c[["date", "country", "value",
                                           "variable", "source"]])
                pulled += 1

            seen_tickers.add(ticker)

        except Exception as e:
            errors += 1
            seen_tickers.add(ticker)
            logger.warning(f"  Error: {country} DDIS ({ticker}): {e}")

    logger.info(f"  Pulled {pulled}/{len(seen_tickers)} unique tickers ({errors} errors)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  DDIS: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# COLLECTOR 10: ETF PASSIVE / CREATION-REDEMPTION STRUCTURE
# =============================================================================

def collect_country_etf_passive_flows(bbg: BBG, force: bool) -> pd.DataFrame:
    """
    Pull representative country ETF mechanics using a lightweight Bloomberg load.

    This collector intentionally uses a shorter history window and a narrow
    field set so it does not overload the shared Bloomberg pathway.
    """
    logger.info("[10/11] ETF Passive / Mechanical-Flow Layer ...")

    cache = _cache_path("country_etf_passive")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    today = pd.Timestamp.now().normalize()
    current_month = to_monthly_first(pd.Series([today]))[0]
    end_date = datetime.now().strftime("%Y%m%d")
    country_mapping = load_country_mapping()
    market_cap_df = fetch_world_bank_market_cap_usd(country_mapping, force)

    frames: List[pd.DataFrame] = []
    pulled = 0
    errors = 0

    for country, ticker in COUNTRY_ETF_TICKERS.items():
        try:
            hist = bbg.hist(
                ticker,
                ["PX_LAST", "EQY_SH_OUT", "FUND_FLOW"],
                ETF_HISTORY_START,
                end_date,
                periodicity="MONTHLY",
            )

            hist_rows: List[Dict[str, Any]] = []
            for point in hist:
                dt = point.get("date")
                if not dt:
                    continue
                hist_rows.append(
                    {
                        "date": pd.to_datetime(dt),
                        "px_last": _coerce_float(point.get("PX_LAST")),
                        "shares_out": _coerce_float(point.get("EQY_SH_OUT")),
                        "fund_flow": _coerce_float(point.get("FUND_FLOW")),
                    }
                )

            monthly = pd.DataFrame(hist_rows)
            if not monthly.empty:
                monthly["date"] = to_monthly_first(monthly["date"])
                monthly = (
                    monthly.groupby("date", as_index=False)
                    .agg(
                        px_last=("px_last", "last"),
                        shares_out=("shares_out", "last"),
                        fund_flow=("fund_flow", "sum"),
                    )
                    .sort_values("date")
                    .reset_index(drop=True)
                )

                if monthly["px_last"].notna().any() and monthly["shares_out"].notna().any():
                    aum = monthly[monthly["px_last"].notna() & monthly["shares_out"].notna()].copy()
                    aum["value"] = aum["px_last"] * aum["shares_out"]
                    aum["country"] = country
                    aum["variable"] = "MS_Country_ETF_AUM_USD"
                    aum["source"] = "bloomberg"
                    frames.append(aum[["date", "country", "value", "variable", "source"]])

                if monthly["fund_flow"].notna().any():
                    flows = monthly[monthly["fund_flow"].notna()].copy()
                    flows["value"] = flows["fund_flow"]
                    flows["country"] = country
                    flows["variable"] = "MS_Country_ETF_NetFlow_USD"
                    flows["source"] = "bloomberg"
                    frames.append(flows[["date", "country", "value", "variable", "source"]])

                if monthly["shares_out"].notna().sum() >= 2:
                    creations = monthly[monthly["shares_out"].notna()][["date", "shares_out"]].copy()
                    creations["value"] = creations["shares_out"].diff()
                    creations = creations.dropna(subset=["value"])
                    if not creations.empty:
                        creations["country"] = country
                        creations["variable"] = "MS_ETF_NetCreation_Shares"
                        creations["source"] = "bloomberg"
                        frames.append(creations[["date", "country", "value", "variable", "source"]])

            ref = bbg.ref(ticker, list(ETF_STATIC_FIELD_MAP.keys()))
            if "error" not in ref:
                static_rows = []
                for field, variable in ETF_STATIC_FIELD_MAP.items():
                    value = _coerce_float(ref.get(field))
                    if value is None:
                        continue
                    static_rows.append(
                        {
                            "date": current_month,
                            "country": country,
                            "value": value,
                            "variable": variable,
                            "source": "bloomberg",
                        }
                    )
                if static_rows:
                    frames.append(pd.DataFrame(static_rows))

            pulled += 1
        except Exception as e:
            errors += 1
            logger.warning(f"  Error ETF passive ({country}, {ticker}): {e}")

    logger.info(f"  Pulled {pulled}/{len(COUNTRY_ETF_TICKERS)} ETF proxies ({errors} errors)")

    raw_panel = (
        pd.concat(frames, ignore_index=True)
        if frames
        else pd.DataFrame(columns=["date", "country", "value", "variable", "source"])
    )
    if raw_panel.empty:
        return raw_panel

    derived_frames: List[pd.DataFrame] = [raw_panel]

    index_weights = compute_index_weight_proxies(market_cap_df)
    if not index_weights.empty:
        derived_frames.append(index_weights)

    passive_ratios = compute_passive_ratio_proxies(raw_panel, market_cap_df)
    if not passive_ratios.empty:
        derived_frames.append(passive_ratios)

    combined = pd.concat(derived_frames, ignore_index=True)

    passive_distortion = compute_passive_flow_distortion(combined)
    if not passive_distortion.empty:
        combined = pd.concat([combined, passive_distortion], ignore_index=True)

    combined["date"] = pd.to_datetime(combined["date"])
    combined["value"] = pd.to_numeric(combined["value"], errors="coerce")
    combined = (
        combined.dropna(subset=["date", "country", "value", "variable", "source"])
        .sort_values(["variable", "country", "date"])
        .drop_duplicates(subset=["date", "country", "variable"], keep="last")
        .reset_index(drop=True)
    )

    combined.to_parquet(cache, index=False)
    logger.info(
        f"  ETF passive layer: {len(combined):,} rows, "
        f"{combined['variable'].nunique()} variables, "
        f"{combined['country'].nunique()} countries"
    )
    return combined


# =============================================================================
# COLLECTOR 11: PMI — PURCHASING MANAGERS' INDICES
# =============================================================================

def collect_pmi(bbg: BBG, force: bool) -> pd.DataFrame:
    """
    Pull S&P Global/Markit PMI Manufacturing and Services indices.

    Tries MPMI[CC]MA/SA tickers for each country. Countries without
    liquid PMI data will fail gracefully and be skipped.
    """
    logger.info("[11/11] PMI — Manufacturing & Services ...")

    cache = _cache_path("pmi")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []
    pulled = 0
    errors = 0
    seen_tickers = set()

    indicator_map = {
        "mfg": "BBG_PMI_Manufacturing",
        "svc": "BBG_PMI_Services",
    }

    for country, tickers in COUNTRY_PMI_TICKERS.items():
        for ind_key, variable_name in indicator_map.items():
            ticker = tickers.get(ind_key)
            if ticker is None or ticker in seen_tickers:
                continue

            try:
                hist = bbg.hist(ticker, "PX_LAST", HIST_START, end_date,
                                periodicity="MONTHLY")
                df = _hist_to_df(hist, ticker, variable_name, country)
                if not df.empty:
                    frames.append(df)
                    pulled += 1
                seen_tickers.add(ticker)
            except Exception as e:
                errors += 1
                seen_tickers.add(ticker)
                logger.warning(f"  Error: {country} {ind_key} ({ticker}): {e}")

    # Ensure alias groups share data
    alias_groups = [
        ["ChinaA", "ChinaH"],
        ["U.S.", "NASDAQ", "US SmallCap"],
    ]
    for group in alias_groups:
        for variable_name in indicator_map.values():
            source_df = None
            for member in group:
                match = [f for f in frames
                        if isinstance(f, pd.DataFrame) and not f.empty
                        and f["country"].iloc[0] == member
                        and f["variable"].iloc[0] == variable_name]
                if match:
                    source_df = match[0]
                    break
            if source_df is not None:
                for member in group:
                    already = any(isinstance(f, pd.DataFrame) and not f.empty
                                 and f["country"].iloc[0] == member
                                 and f["variable"].iloc[0] == variable_name
                                 for f in frames)
                    if not already:
                        dup = source_df.copy()
                        dup["country"] = member
                        frames.append(dup)

    logger.info(f"  Pulled {pulled}/{len(seen_tickers)} unique tickers ({errors} errors)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  PMI: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# COLLECTOR 11: M2 — MONEY SUPPLY YEAR-OVER-YEAR
# =============================================================================

def collect_m2(bbg: BBG, force: bool) -> pd.DataFrame:
    """
    Pull M2 money supply YoY growth for each country.

    No uniform ticker pattern exists; for each country we try a list of
    candidate tickers and keep the first one that returns data.
    """
    logger.info("[11/11] M2 — Money Supply YoY ...")

    cache = _cache_path("m2")
    if _is_cached(cache, force):
        logger.info("  Using cached data")
        return pd.read_parquet(cache)

    end_date = datetime.now().strftime("%Y%m%d")
    frames = []
    pulled = 0
    errors = 0
    seen_tickers = set()

    for country, candidates in COUNTRY_M2_TICKERS.items():
        got_data = False
        for ticker in candidates:
            if ticker in seen_tickers:
                # Already pulled this exact ticker for another country alias
                existing_src = [f for f in frames
                               if isinstance(f, pd.DataFrame) and
                               not f.empty and
                               ticker in f.attrs.get("ticker", "")]
                continue

            try:
                hist = bbg.hist(ticker, "PX_LAST", HIST_START, end_date,
                                periodicity="MONTHLY")
                df = _hist_to_df(hist, ticker, "BBG_M2_YoY", country)
                if not df.empty:
                    df.attrs["ticker"] = ticker
                    frames.append(df)
                    pulled += 1
                    got_data = True
                    seen_tickers.add(ticker)
                    break
                seen_tickers.add(ticker)
            except Exception as e:
                errors += 1
                seen_tickers.add(ticker)
                logger.debug(f"  {country}: M2 ticker failed ({ticker}): {e}")

        if not got_data:
            logger.debug(f"  {country}: no M2 ticker worked")

    # Ensure alias groups share data
    alias_groups = [
        ["ChinaA", "ChinaH"],
        ["U.S.", "NASDAQ", "US SmallCap"],
    ]
    for group in alias_groups:
        source_df = None
        for member in group:
            match = [f for f in frames
                    if isinstance(f, pd.DataFrame) and not f.empty
                    and f["country"].iloc[0] == member]
            if match:
                source_df = match[0]
                break
        if source_df is not None:
            for member in group:
                already = any(isinstance(f, pd.DataFrame) and not f.empty
                             and f["country"].iloc[0] == member
                             for f in frames)
                if not already:
                    dup = source_df.copy()
                    dup["country"] = member
                    frames.append(dup)

    logger.info(f"  Pulled {pulled}/{len(seen_tickers)} unique tickers ({errors} errors)")

    if frames:
        result = pd.concat(frames, ignore_index=True)
        result.to_parquet(cache, index=False)
        logger.info(f"  M2: {len(result):,} rows, "
                     f"{result['country'].nunique()} countries")
        return result

    return pd.DataFrame()


# =============================================================================
# MERGE / ASSEMBLY
# =============================================================================

def merge_panels(existing: Optional[pd.DataFrame],
                 fresh: Dict[str, pd.DataFrame],
                 status: Dict[str, str]) -> pd.DataFrame:
    """
    Source-level merge: for each category, if fresh data succeeded, replace
    that category; if it failed, keep existing data for that category.
    """
    category_vars = {
        "Bond Yields":    ["BBG_Govt_Bond_2Y", "BBG_Govt_Bond_5Y",
                           "BBG_Govt_Bond_10Y", "BBG_Govt_Bond_30Y"],
        "CDS Spreads":    ["BBG_CDS_5Y"],
        "Breakevens":     ["BBG_Breakeven_10Y"],
        "Credit Ratings": [v for v in RATING_FIELDS.values()],
        "Yield Curve":    ["BBG_Yield_Curve_10Y2Y"],
        "MIPD":           ["BBG_MIPD_5Y"],
        "OIS Rates":      ["BBG_OIS_10Y"],
        "Z-Spread OIS":   ["BBG_ZSpread_OIS_10Y"],
        "WIRP":           ["BBG_WIRP_ImpliedRate"],
        "ECFC":           ["BBG_ECFC_GDP", "BBG_ECFC_CPI"],
        "DDIS":           ["BBG_Debt_GDP_Ratio"],
        "ETF Passive":    [
            "MS_Country_ETF_AUM_USD",
            "MS_Country_ETF_NetFlow_USD",
            "MS_ETF_NetCreation_Shares",
            "MS_ETF_Creation_Unit_Size_Shares",
            "MS_ETF_Creation_Fee_USD",
            "MS_ETF_Redemption_Fee_USD",
            "MS_Index_Weight",
            "MS_Index_Weight_Change",
            "MS_Passive_AUM_to_MarketCap",
            "MS_ETF_NetFlow_to_MarketCap",
            "MS_Passive_Flow_Distortion",
        ],
        "PMI":            ["BBG_PMI_Manufacturing", "BBG_PMI_Services"],
        "M2":             ["BBG_M2_YoY"],
    }

    parts = []

    for cat_name, df in fresh.items():
        if status.get(cat_name) == "SUCCESS" and not df.empty:
            parts.append(df)
        elif existing is not None and cat_name in category_vars:
            keep_vars = category_vars[cat_name]
            old = existing[existing["variable"].isin(keep_vars)]
            if not old.empty:
                parts.append(old)
                logger.info(f"  Keeping existing data for {cat_name} "
                             f"({len(old):,} rows)")

    if not parts:
        return existing if existing is not None else pd.DataFrame()

    merged = pd.concat(parts, ignore_index=True)

    # v1.2: never drop stored history. Any existing (variable, country)
    # series this run did not refresh — skipped by the blueprint guard, a
    # ticker that returned nothing, or a derived category that was not
    # recomputed — is carried forward unchanged (and logged).
    if existing is not None and not existing.empty:
        fresh_keys = set(zip(merged["variable"], merged["country"]))
        keys = pd.Series(list(zip(existing["variable"], existing["country"])),
                         index=existing.index)
        carried = existing[~keys.isin(fresh_keys)]
        if not carried.empty:
            n_series = carried.groupby(["variable", "country"]).ngroups
            logger.info(f"  Preserving {len(carried):,} existing rows in {n_series} "
                        f"(variable, country) series not refreshed this run "
                        f"({carried['variable'].nunique()} variables)")
            merged = pd.concat([merged, carried], ignore_index=True)

    # Architecture rule: the panel carries exact T2 names ONLY. The ETF
    # passive-flow collector can emit non-T2 index constituents (Austria,
    # Greece, ...) via MSCI weights — drop them loudly, never silently.
    non_t2 = sorted(set(merged["country"].unique()) - set(T2_COUNTRIES))
    if non_t2:
        n_drop = int(merged["country"].isin(non_t2).sum())
        logger.warning(f"  Dropping {n_drop:,} rows for {len(non_t2)} non-T2 "
                       f"countries: {', '.join(non_t2)}")
        merged = merged[merged["country"].isin(T2_COUNTRIES)]

    return merged


def create_variable_catalog(panel: pd.DataFrame) -> pd.DataFrame:
    """Create metadata catalog for each variable."""
    if panel.empty:
        return pd.DataFrame()

    numeric = panel[pd.to_numeric(panel["value"], errors="coerce").notna()].copy()
    numeric["value"] = pd.to_numeric(numeric["value"])

    rows = []
    for var in sorted(panel["variable"].unique()):
        sub = panel[panel["variable"] == var]
        nsub = numeric[numeric["variable"] == var]
        rows.append({
            "variable": var,
            "source": "bloomberg",
            "n_countries": sub["country"].nunique(),
            "n_observations": len(sub),
            "date_min": sub["date"].min().strftime("%Y-%m-%d") if not sub.empty else None,
            "date_max": sub["date"].max().strftime("%Y-%m-%d") if not sub.empty else None,
            "mean": nsub["value"].mean() if not nsub.empty else None,
            "std": nsub["value"].std() if not nsub.empty else None,
            "pct_missing": 1 - len(nsub) / len(sub) if len(sub) > 0 else None,
        })

    return pd.DataFrame(rows)


def record_run(status: Dict, panel: pd.DataFrame, elapsed: float):
    """Append run metadata to history file."""
    entry = {
        "timestamp": datetime.now().isoformat(),
        "elapsed_seconds": round(elapsed, 1),
        "total_rows": len(panel),
        "n_variables": int(panel["variable"].nunique()),
        "n_countries": int(panel["country"].nunique()),
        "status": status,
    }

    history = []
    if HISTORY_JSON.exists():
        try:
            with open(HISTORY_JSON) as f:
                history = json.load(f)
        except json.JSONDecodeError:
            pass

    history.append(entry)
    with open(HISTORY_JSON, "w") as f:
        json.dump(history, f, indent=2)


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="ASADO Bloomberg Data Collector"
    )
    parser.add_argument("--force", action="store_true",
                        help="Bypass 24h download cache, pull fresh data")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview changes without saving files")
    args = parser.parse_args()

    t0 = time.time()

    logger.info("=" * 60)
    logger.info("ASADO Bloomberg Data Collector")
    logger.info(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    # ── Step 0: blueprint guard (before any Bloomberg contact) ────────
    try:
        allowed = load_blueprint_securities()
    except Exception as e:
        logger.error(f"  Blueprint unavailable ({WORKER_BLUEPRINT_JSON}): {e}")
        logger.error("  Refusing to run without the blueprint guard.")
        sys.exit(1)
    logger.info(f"Blueprint guard: {len(allowed)} securities permitted "
                f"(config/monthly_worker.json bloomberg_requests + ping)")

    # ── Step 1: Bloomberg connection setup ────────────────────────────
    logger.info("\nSetting up Bloomberg connection ...")
    try:
        bloomberg_setup(verbose=False)
        logger.info("  Bloomberg connection OK")
    except Exception as e:
        logger.error(f"  Bloomberg connection FAILED: {e}")
        logger.error("  Is Bloomberg Terminal open on Parallels?")
        sys.exit(1)

    # ── Step 2: Load existing panel ───────────────────────────────────
    existing_panel = load_existing_panel()

    # ── Step 3: Collect from Bloomberg ────────────────────────────────
    logger.info("\n" + "-" * 60)
    logger.info("COLLECTING DATA FROM BLOOMBERG")
    logger.info("-" * 60 + "\n")

    fresh_frames: Dict[str, pd.DataFrame] = {}
    status: Dict[str, str] = {}

    with BBG() as raw_bbg:
        bbg = BlueprintGuardedBBG(raw_bbg, allowed)
        # Test connection first
        if not bbg.ping():
            logger.error("Bloomberg ping failed — cannot proceed")
            sys.exit(1)
        logger.info("  Ping OK — Bloomberg is responsive\n")

        collectors = [
            ("Bond Yields",    lambda: collect_bond_yields(bbg, args.force)),
            ("CDS Spreads",    lambda: collect_cds_spreads(bbg, args.force)),
            ("Breakevens",     lambda: collect_breakevens(bbg, args.force)),
            ("Credit Ratings", lambda: collect_credit_ratings(bbg, args.force)),
            ("OIS Rates",      lambda: collect_ois_swap_rates(bbg, args.force)),
            ("WIRP",           lambda: collect_wirp(bbg, args.force)),
            ("ECFC",           lambda: collect_ecfc(bbg, args.force)),
            ("DDIS",           lambda: collect_ddis(bbg, args.force)),
            ("ETF Passive",    lambda: collect_country_etf_passive_flows(bbg, args.force)),
            ("PMI",            lambda: collect_pmi(bbg, args.force)),
            ("M2",             lambda: collect_m2(bbg, args.force)),
        ]

        for name, fn in collectors:
            try:
                df = fn()
                if df is not None and not df.empty:
                    fresh_frames[name] = df
                    status[name] = "SUCCESS"
                else:
                    fresh_frames[name] = pd.DataFrame()
                    status[name] = "NO DATA"
                    logger.warning(f"  {name}: returned no data")
            except Exception as e:
                fresh_frames[name] = pd.DataFrame()
                status[name] = f"FAILED: {e}"
                logger.error(f"  {name}: FAILED — {e}")
            logger.info("")

    logger.info(f"Blueprint guard: {len(bbg.sent)} blueprint securities requested, "
                f"{len(bbg.skipped)} non-blueprint securities skipped (no request sent)")
    if bbg.skipped:
        logger.info("  Skipped: " + ", ".join(sorted(bbg.skipped)))
    status["Blueprint guard"] = (f"{len(bbg.skipped)} non-blueprint securities skipped; "
                                 f"{len(bbg.sent)} requested")

    # ── Step 4: Compute derived signals ──────────────────────────────
    bond_df = fresh_frames.get("Bond Yields", pd.DataFrame())
    if not bond_df.empty:
        slope_df = compute_yield_curve_slope(bond_df)
        if not slope_df.empty:
            fresh_frames["Yield Curve"] = slope_df
            status["Yield Curve"] = "SUCCESS"

    cds_df = fresh_frames.get("CDS Spreads", pd.DataFrame())
    if not cds_df.empty:
        mipd_df = compute_mipd(cds_df)
        if not mipd_df.empty:
            fresh_frames["MIPD"] = mipd_df
            status["MIPD"] = "SUCCESS"

    ois_df = fresh_frames.get("OIS Rates", pd.DataFrame())
    if not bond_df.empty and not ois_df.empty:
        zspread_df = compute_zspread_ois(bond_df, ois_df)
        if not zspread_df.empty:
            fresh_frames["Z-Spread OIS"] = zspread_df
            status["Z-Spread OIS"] = "SUCCESS"

    # ── Step 5: Merge and assemble panel ─────────────────────────────
    logger.info("-" * 60)
    logger.info("MERGING fresh data with existing panel ...")

    panel = merge_panels(existing_panel, fresh_frames, status)

    if panel.empty:
        logger.error("Panel is empty after merge — aborting.")
        return

    panel = panel.drop_duplicates(subset=["date", "country", "variable"])
    panel = panel.sort_values(["variable", "country", "date"]).reset_index(drop=True)

    catalog = create_variable_catalog(panel)

    # ── Step 6: Save ─────────────────────────────────────────────────
    if args.dry_run:
        logger.info("\n--dry-run: skipping file writes")
    else:
        backup_panel()
        panel.to_parquet(PANEL_PQ, index=False)
        panel.to_csv(PANEL_CSV, index=False)
        catalog.to_csv(CATALOG_CSV, index=False)
        logger.info(f"\nSaved: {PANEL_PQ}")
        logger.info(f"Saved: {PANEL_CSV}")
        logger.info(f"Saved: {CATALOG_CSV}")

    elapsed = time.time() - t0
    if not args.dry_run:
        record_run(status, panel, elapsed)

    # ── Step 7: Summary ──────────────────────────────────────────────
    if existing_panel is not None:
        old_rows = len(existing_panel)
        new_rows = len(panel)
        delta = new_rows - old_rows
        sign = "+" if delta >= 0 else ""
        logger.info(f"\nDelta vs. previous: {old_rows:,} → {new_rows:,} "
                     f"({sign}{delta:,} rows)")

    logger.info("\n" + "=" * 60)
    logger.info("BLOOMBERG COLLECTION SUMMARY")
    logger.info("=" * 60)

    for name, st in status.items():
        marker = "OK" if st == "SUCCESS" else "WARN"
        logger.info(f"  [{marker:4s}] {name:25s} {st}")

    n_ok = sum(1 for s in status.values() if s == "SUCCESS")
    n_vars = panel["variable"].nunique()
    n_ctry = panel["country"].nunique()
    n_rows = len(panel)

    logger.info(f"\nCategories OK : {n_ok}/{len(status)}")
    logger.info(f"Variables     : {n_vars}")
    logger.info(f"Countries     : {n_ctry}/34")
    logger.info(f"Total rows    : {n_rows:,}")

    numeric_panel = panel[pd.to_numeric(panel["value"], errors="coerce").notna()]
    if not numeric_panel.empty:
        logger.info(f"Date range    : {numeric_panel['date'].min().strftime('%Y-%m')} → "
                     f"{numeric_panel['date'].max().strftime('%Y-%m')}")

    logger.info(f"Elapsed       : {elapsed:.1f}s")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
