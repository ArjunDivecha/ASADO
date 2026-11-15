"""
=============================================================================
SCRIPT NAME: collect_t2_bloomberg.py
=============================================================================

DESCRIPTION:
    Generates the T2 Bloomberg master workbook DIRECTLY from the live Bloomberg
    API (blpapi via OpusBloomberg), replacing the hand-maintained Excel dump
    "Country Bloomberg Data Master T.xlsx". Every data sheet in that dump is a
    uniform BDH pull (=BDH(ticker, field, "1999-12-31", "", FX=USD, Per=M)),
    and the 3 weight sheets are pure calculations — so ASADO can reproduce the
    whole workbook with no human and no janky spreadsheet in the middle.

    Recipe is frozen in scripts/config/t2_bbg_manifest.json (extracted once from
    the dump): per-sheet (ticker, field) lists + the MCAP split factors.

    Reproduction, validated to the decimal vs the dump (e.g. MXAU Index PX_LAST
    USD 2026-05-29 = 1232.97289 both live and dump):
      - 38 direct sheets: bbg.hist(ticker, field, start, today, MONTHLY,
        currency="USD"), forward-filled (Fill=P), assembled date x ticker.
      - MCAP Adj   = MCAP * split_factor   (splits US into 3, China into 2)
      - Mcap Weights = MCAP Adj / rowsum(MCAP Adj)
      - Master     = static ETF->index map + split factors (sheet 1; build_t2_master skips it)

    NON-BLOOMBERG SERIES (2026-11-14). Tickers listed in
    scripts/config/t2_nonbloomberg_series.json are NOT requested from Bloomberg:
      - frozen dead series: Debt to GDP (31 HPDD*, last value 2015-12), the old
        Bloom Country Risk score (31 RSSC*OR, last value 2025-09) and Philippines
        Budget Def (EHBBPHY, last value 2021), served from the Global Data Mart's
        stored Bloomberg history;
      - REER (30 BISB??R): BIS's broad real effective exchange rates, served from
        BIS's own release through the mart (bis.eer_monthly, refreshed from the BIS
        API when > 12h old); identical to Bloomberg on every stored value.
    They come back as Bloomberg-shaped rows (gdm/t2_nonbloomberg.py) and go through
    the same rows_to_monthly / rows_to_daily, so the workbook is unchanged cell for
    cell. They are filled BEFORE any Bloomberg call; if one cannot be served the run
    raises and nothing is spent or written. --dry-run prints the request plan.

INPUT FILES:
    - /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/config/t2_bbg_manifest.json   (the frozen recipe)
    - /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/config/t2_bbg_manifest_daily.json  (--daily)
    - /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/config/t2_nonbloomberg_series.json  (tickers never sent to Bloomberg)
    - /Users/arjundivecha/Dropbox/AAA Backup/A Working/Global Data Mart/sources/t2/data/bbg_obs_monthly.parquet  (frozen series, via gdm)
    - /Users/arjundivecha/Dropbox/AAA Backup/A Working/Global Data Mart/sources/t2/data/bbg_obs_daily.parquet    (frozen series, --daily, via gdm)
    - /Users/arjundivecha/Dropbox/AAA Backup/A Working/Global Data Mart/sources/bis/data/eer_monthly.parquet     (REER, via gdm; the mart refreshes it from stats.bis.org)
    - Bloomberg live API (OpusBloomberg) — Terminal must be up on Parallels

OUTPUT FILES:
    - --out  (default: /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/work/t2/T2 Bloomberg Master.xlsx,
              --daily: .../Data/work/t2/T2 Bloomberg Master Daily.xlsx)
      Same sheet structure as the legacy dump; build_t2_master reads this.
    - .../Data/work/t2/backups/<stem>.<YYYYMMDD_HHMMSS>.xlsx  (previous workbook, last 7 kept)
    - may refresh the mart's bis.eer_monthly (see gdm/t2_nonbloomberg.py)

VERSION: 1.2
LAST UPDATED: 2026-11-14 (1.2: frozen + BIS-sourced series filled without Bloomberg; --dry-run)
AUTHOR: Arjun Divecha (built by Claude Code)

DEPENDENCIES:
    - OpusBloomberg (bbg.BBG, bloomberg_setup) — run in the OpusBloomberg conda env
    - pandas, numpy, openpyxl, pyarrow
    - Global Data Mart package gdm (gdm.t2_nonbloomberg) for the non-Bloomberg series

USAGE (per bloomberg-skill — OpusBloomberg conda env, NOT the ASADO venv):
    conda run -p "/Users/arjundivecha/Dropbox/AAA Backup/A Working/OpusBloomberg/.venv" \
      python "/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/collect_t2_bloomberg.py"
    # options:
    #   --sheets "PX_LAST,MCAP"   build only some sheets (testing)
    #   --out PATH                output workbook path
    #   --start YYYYMMDD          history start (default from manifest, 19991231)

NOTES:
    - ~1,292 BDH series pulls (deduped); each full-history series = 1 cap hit.
    - Follows the bloomberg-skill flow: bloomberg_setup() (retry once), with BBG().
=============================================================================
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, '/Users/arjundivecha/Dropbox/AAA Backup/A Working/OpusBloomberg')
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
MANIFEST = BASE_DIR / "scripts" / "config" / "t2_bbg_manifest.json"
MANIFEST_DAILY = BASE_DIR / "scripts" / "config" / "t2_bbg_manifest_daily.json"
# T2 series filled WITHOUT a Bloomberg request (2026-11-14): frozen dead series and BIS REER.
NONBBG_CONFIG = BASE_DIR / "scripts" / "config" / "t2_nonbloomberg_series.json"
GDM_ROOT = Path("/Users/arjundivecha/Dropbox/AAA Backup/A Working/Global Data Mart")
DEFAULT_OUT = BASE_DIR / "Data" / "work" / "t2" / "T2 Bloomberg Master.xlsx"
DEFAULT_OUT_DAILY = BASE_DIR / "Data" / "work" / "t2" / "T2 Bloomberg Master Daily.xlsx"
CALC_SHEETS = ["MCAP Adj", "Mcap Weights"]   # computed; Master is written as sheet 1


def _setup_with_retry():
    from bbg import bloomberg_setup
    # Shared setup owns its bounded connectivity retry. Never retry quota or
    # budget refusals here, or multiply the shared setup's retry count.
    bloomberg_setup()


def rows_to_monthly(rows, field):
    """BDH rows -> pd.Series indexed by monthly PERIOD (one obs per calendar
    month — collapses per-ticker month-end day variation, e.g. 05-29 vs 05-31)."""
    if not rows:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([r["date"] for r in rows])
    vals = pd.to_numeric([r.get(field) for r in rows], errors="coerce")
    s = pd.Series(vals, index=idx).sort_index()
    s.index = s.index.to_period("M")
    return s[~s.index.duplicated(keep="last")]   # one value per month


def rows_to_daily(rows, field):
    """BDH rows -> pd.Series indexed by DAILY date (one obs per trading day).
    Daily analog of rows_to_monthly: NO period collapse — every trading day kept."""
    if not rows:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([r["date"] for r in rows])
    vals = pd.to_numeric([r.get(field) for r in rows], errors="coerce")
    s = pd.Series(vals, index=idx).sort_index()
    return s[~s.index.duplicated(keep="last")]   # one value per day


def load_nonbloomberg(config_path=NONBBG_CONFIG):
    """(gdm.t2_nonbloomberg module, spec) for the T2 series never sent to Bloomberg.

    2026-11-14 (Arjun: "get rid of the unused garbage, pull what we can from other
    sources"): the dead Debt to GDP (HPDD*), old country-risk score (RSSC*OR) and
    Philippines budget (EHBBPHY) series are served from the Global Data Mart's stored
    Bloomberg history, and REER (BISB??R) from BIS's own WS_EER release via the mart
    (bis.eer_monthly; identical values). nb.rows_for() returns rows shaped exactly like
    bbg.hist_batch output for the same request window, so they go through the same
    rows_to_monthly / rows_to_daily below and the sheet is what a live pull would give."""
    if str(GDM_ROOT) not in sys.path:
        sys.path.insert(0, str(GDM_ROOT))
    from gdm import t2_nonbloomberg as nb
    return nb, nb.load_spec(config_path)


def minimum_history_rows(is_daily: bool, previous_rows: int = 0) -> int:
    """Keep daily outage protection and require prior monthly coverage.

    Existing sparse monthly macro sheets have as few as 17 observations.
    A daily 1,000-row threshold incorrectly rejects every monthly refresh.
    """
    return 1000 if is_daily else max(12, previous_rows)


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the T2 Bloomberg master workbook from live blpapi.")
    ap.add_argument("--out", default="", help="Output workbook path (default depends on --daily).")
    ap.add_argument("--daily", action="store_true",
                    help="Daily mode: use the daily manifest, pull DAILY periodicity, keep every trading day.")
    ap.add_argument("--manifest", default="", help="Explicit manifest JSON path (overrides --daily selection).")
    ap.add_argument("--sheets", default="", help="Comma-separated subset of direct sheets (testing).")
    ap.add_argument("--start", default="", help="Override history start (YYYYMMDD).")
    ap.add_argument("--end", default="", help="Override history end (YYYYMMDD); default today.")
    ap.add_argument("--dry-run", action="store_true",
                    help="Print the Bloomberg request plan and the non-Bloomberg fill plan as JSON; "
                         "no Bloomberg import, no data read, nothing written.")
    args = ap.parse_args()

    manifest_path = Path(args.manifest) if args.manifest else (MANIFEST_DAILY if args.daily else MANIFEST)
    manifest = json.loads(manifest_path.read_text())
    bp = manifest["bdh_params"]
    freq = bp.get("periodicity", "MONTHLY").upper()
    is_daily = freq == "DAILY"
    out_path = Path(args.out) if args.out else (DEFAULT_OUT_DAILY if is_daily else DEFAULT_OUT)
    start = args.start or bp["start"]
    end = args.end or date.today().strftime("%Y%m%d")
    currency = bp["currency"]
    only = {s.strip() for s in args.sheets.split(",") if s.strip()}

    sheets = manifest["sheets"]
    if only:
        sheets = [s for s in sheets if s["sheet"] in only]

    # group unique tickers BY FIELD -> one batched HistoricalDataRequest per field
    # (BLPAPI accepts many securities per request and splits internally; this turns
    #  ~1,292 single-security round-trips into ~30, the way Excel's BDH batches).
    from collections import defaultdict
    import time as _time
    # Sheets whose values must be pulled in LOCAL terms (no USD currency
    # override — Bloomberg's BDH FX-conversion divides yield-type series by
    # the spot rate, which is never the right thing for a bond yield).
    # Shiller PE added 2026-10-18 (Arjun, 2026-10-16: "make local the default
    # everywhere"): the USD override distorted LONG_TERM_PRICE_EARNINGS_RATIO
    # (Denmark/South Africa/Turkey 0.2-0.3x, Germany/Italy/Netherlands ~1.18x)
    # and returned nothing for seven markets. Matches the Global Data Mart's
    # t2_store.DEFAULT_LOCAL_SHEETS.
    NO_OVERRIDE_SHEETS = {"10Yr Bond", "Shiller PE"}

    # Tickers in scripts/config/t2_nonbloomberg_series.json are never requested (2026-11-14).
    nb, nb_spec = load_nonbloomberg()
    skip = nb.nonbloomberg_tickers(nb_spec)
    by_field = defaultdict(set)
    by_field_local = defaultdict(set)
    nonbbg = defaultdict(set)     # (field, local terms?) -> tickers filled without Bloomberg
    for s in sheets:
        local = s["sheet"] in NO_OVERRIDE_SHEETS
        for c in s["columns"]:
            if c["ticker"] in skip:
                nonbbg[(c["field"], local)].add(c["ticker"])
            elif local:
                by_field_local[c["field"]].add(c["ticker"])
            else:
                by_field[c["field"]].add(c["ticker"])
    npairs = sum(len(v) for v in by_field.values())
    print(f"== {npairs} ticker-field series in {len(by_field)} batched requests (by field), "
          f"{start}->{end}, {currency}, {freq} ==", flush=True)
    collapse = rows_to_daily if is_daily else rows_to_monthly
    if args.dry_run:
        plan = {"manifest": str(manifest_path), "start": start, "end": end, "periodicity": freq,
                "requests": [{"field": f, "currency": currency, "securities": sorted(t)}
                             for f, t in sorted(by_field.items())]
                            + [{"field": f, "currency": None, "securities": sorted(t)}
                               for f, t in sorted(by_field_local.items())],
                "nonbloomberg": {f"{f}{' LOCAL' if loc else ''}": {
                    "frozen": sorted(t for t in tks if nb.source_of(nb_spec, t) == "frozen"),
                    "bis": sorted(t for t in tks if nb.source_of(nb_spec, t) == "bis")}
                    for (f, loc), tks in sorted(nonbbg.items())}}
        plan["bloomberg_securities"] = sorted({s for r in plan["requests"] for s in r["securities"]})
        print(json.dumps(plan, indent=1))
        return 0

    # Fill the non-Bloomberg series BEFORE any Bloomberg call: a frozen series missing from the
    # mart's store or an unreachable/stale BIS table raises here, so nothing is spent or written.
    series = {}
    freq_name = "daily" if is_daily else "monthly"
    for (fld, local), tks in sorted(nonbbg.items()):
        rows = nb.rows_for(nb_spec, tks, fld, freq_name, start, end, terms="LOCAL" if local else "USD")
        for tk in sorted(tks):
            series[(tk, fld, "_LOCAL") if local else (tk, fld)] = collapse(rows[tk], fld)
        print(f"    non-Bloomberg {fld}{' LOCAL' if local else ''}: {len(tks)} tickers "
              f"({sum(nb.source_of(nb_spec, t) == 'frozen' for t in tks)} frozen, "
              f"{sum(nb.source_of(nb_spec, t) == 'bis' for t in tks)} BIS)", flush=True)

    from bbg import BBG, BloombergQuotaError
    from budget_gate import BloombergBudgetRefused
    from quota_guard import BloombergHardStop
    _setup_with_retry()
    t0 = _time.time()
    with BBG() as bbg:
        print("  probe:", bbg.ref("AAPL US Equity", "PX_LAST"), flush=True)
        for fi, (fld, tickers) in enumerate(sorted(by_field.items()), 1):
            tickers = sorted(tickers)
            try:
                batch = bbg.hist_batch(tickers, fld, start, end, periodicity=freq,
                                       currency=currency, calendar_fill=is_daily)
            except (BloombergQuotaError, BloombergBudgetRefused, BloombergHardStop):
                raise  # Stop immediately; never continue batches or publish partial data.
            except Exception as e:
                print(f"  WARN batch failed field={fld}: {e}", flush=True)
                batch = {}
            for tk in tickers:
                series[(tk, fld)] = collapse(batch.get(tk, []), fld)
            print(f"    [{fi}/{len(by_field)}] {fld}: {len(tickers)} tickers ({_time.time()-t0:.1f}s)", flush=True)
    print(f"  all pulls done in {_time.time()-t0:.1f}s", flush=True)

    # Pull yield-style sheets in LOCAL terms (no currency=USD override).
    # Bloomberg's BDH currency override FX-divides yield series for some
    # securities — e.g. GTBRL10YR Corp 14.46 → 2.81 via USDBRL divide,
    # GGVB10YR Index 4.35 → 0.0002 via USDVND divide. Pulling without the
    # override keeps yields in their natural local-currency units.
    # (by_field_local is built above, without the non-Bloomberg tickers.)
    if by_field_local:
        nlocal = sum(len(v) for v in by_field_local.values())
        print(f"== {nlocal} no-override series pulling in LOCAL terms ==", flush=True)
        t_local = _time.time()
        with BBG() as bbg:
            for fi, (fld, tickers) in enumerate(sorted(by_field_local.items()), 1):
                tickers = sorted(tickers)
                try:
                    batch = bbg.hist_batch(tickers, fld, start, end, periodicity=freq,
                                           calendar_fill=is_daily)
                except (BloombergQuotaError, BloombergBudgetRefused, BloombergHardStop):
                    raise  # Preserve terminal-wide quota/budget stop semantics.
                except Exception as e:
                    print(f"  WARN local batch failed field={fld}: {e}", flush=True)
                    batch = {}
                for tk in tickers:
                    series[(tk, fld, "_LOCAL")] = collapse(batch.get(tk, []), fld)
                print(f"    [{fi}/{len(by_field_local)}] local {fld}: {len(tickers)} tickers "
                      f"({_time.time()-t_local:.1f}s)", flush=True)
        print(f"  local-terms pulls done in {_time.time()-t_local:.1f}s", flush=True)

    # assemble each direct sheet: date index = union of its columns' dates
    sheet_frames = {}
    for s in sheets:
        cols = s["columns"]
        is_no_override = s["sheet"] in NO_OVERRIDE_SHEETS
        all_idx = pd.DatetimeIndex([]) if is_daily else pd.PeriodIndex([], freq="M")
        for c in cols:
            idx_key = (c["ticker"], c["field"], "_LOCAL") if is_no_override else (c["ticker"], c["field"])
            sr = series.get(idx_key, pd.Series(dtype=float))
            all_idx = all_idx.union(sr.index)
        all_idx = all_idx.sort_values()
        frame = pd.DataFrame(index=all_idx)
        meta = {}  # col -> (ticker, field)
        for c in cols:
            key = (c["ticker"], c["field"], "_LOCAL") if is_no_override else (c["ticker"], c["field"])
            frame[c["col"]] = series.get(key, pd.Series(dtype=float)).reindex(all_idx).ffill()  # Fill=P
            meta[c["col"]] = (c["ticker"], c["field"])
        if is_daily:
            # keep every complete trading day up to and including the last available
            frame = frame[frame.index <= pd.Timestamp(date.today())]
            frame.index = frame.index.normalize()
        else:
            # drop the current (incomplete) month — dump ends at last COMPLETE month.
            frame = frame[frame.index < pd.Period(date.today(), freq="M")]
            # month-period -> month-end timestamp for output
            frame.index = frame.index.to_timestamp(how="end").normalize()
        sheet_frames[s["sheet"]] = (frame, meta)

    # calc sheets (only if MCAP present)
    if "MCAP" in sheet_frames and not only:
        mcap_frame, mcap_meta = sheet_frames["MCAP"]
        factors = manifest["calc"]["mcap_split_factors"]   # 34, aligned to MCAP columns (col2..col35)
        cols_sorted = sorted(mcap_frame.columns)
        adj = mcap_frame.copy()
        for j, col in enumerate(cols_sorted):
            adj[col] = mcap_frame[col] * float(factors[j])
        sheet_frames["MCAP Adj"] = (adj, mcap_meta)
        wts = adj.div(adj.sum(axis=1), axis=0)
        sheet_frames["Mcap Weights"] = (wts, mcap_meta)

    # write workbook in manifest sheet order, Master first as a static placeholder
    out = out_path
    out.parent.mkdir(parents=True, exist_ok=True)
    order = ["Master"] + [s["sheet"] for s in sheets] + (CALC_SHEETS if not only else [])
    # de-dup order preserving first occurrence
    seen = set(); order = [x for x in order if not (x in seen or seen.add(x))]

    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    # Master placeholder (build_t2_master skips sheet 0)
    ws0 = wb.create_sheet("Master")
    ws0["A1"] = "ETF"
    for r, etf in enumerate(manifest["calc"]["etf_order"], start=2):
        ws0.cell(r, 1, etf)
    for c, fac in enumerate(manifest["calc"]["mcap_split_factors"], start=2):
        ws0.cell(39, c, fac)

    for name in order:
        if name == "Master":
            continue
        if name not in sheet_frames:
            continue
        frame, meta = sheet_frames[name]
        ws = wb.create_sheet(name)
        cols_sorted = sorted(frame.columns)
        ws.cell(1, 1, None); ws.cell(2, 1, "Dates")
        for k, col in enumerate(cols_sorted, start=2):
            tk, fld = meta.get(col, (None, None))
            ws.cell(1, k, tk)
            ws.cell(2, k, fld if fld else "PX_LAST")
        for r, (dt, row) in enumerate(frame.iterrows(), start=3):
            ws.cell(r, 1, pd.Timestamp(dt).to_pydatetime())
            for k, col in enumerate(cols_sorted, start=2):
                v = row[col]
                ws.cell(r, k, None if pd.isna(v) else float(v))

    # ------------------------------------------------------------------
    # WRITE GUARD (2026-09-02). Twice now (2026-08-26 and 2026-09-02) this
    # script overwrote the master with near-empty sheets — Bloomberg answered
    # nothing during an outage, and the workbook was written anyway with 2-row
    # sheets, exit 0. Downstream, build_t2_master propagated the empties and
    # t2_normalize crashed; the 09-02 copy had to be recovered from Dropbox
    # revision history. Bloomberg data is precious and slow to re-pull:
    #   1) refuse to save if any data sheet is suspiciously short — a real
    #      daily history carries ~9,700 rows, while monthly sheets must
    #      instead preserve their existing monthly coverage;
    #   2) back up the existing master to a timestamped sibling before
    #      overwriting, keeping the last 7, so even a failure mode this guard
    #      doesn't anticipate is a file-copy away from recovery.
    previous_rows = {}
    previous_dates = {}
    baseline = out if out.exists() else DEFAULT_OUT
    if not is_daily and baseline.exists():
        from openpyxl import load_workbook
        prior = load_workbook(baseline, read_only=True)
        try:
            previous_rows = {sheet.title: max(0, sheet.max_row - 2)
                             for sheet in prior if sheet.title != "Master"}
            previous_dates = {
                sheet.title: {pd.Timestamp(row[0]).normalize()
                              for row in sheet.iter_rows(min_row=3, values_only=True)
                              if row[0] is not None}
                for sheet in prior if sheet.title != "Master"
            }
        finally:
            prior.close()
    lost_dates = {
        name: sorted(dates - {pd.Timestamp(row[0]).normalize()
                             for row in wb[name].iter_rows(min_row=3, values_only=True)
                             if row[0] is not None})
        for name, dates in previous_dates.items() if name in wb.sheetnames
    }
    lost_dates = {name: dates for name, dates in lost_dates.items() if dates}
    if lost_dates:
        print(f"FATAL: monthly refresh loses prior observation dates: {lost_dates}", flush=True)
        return 1
    short = {name: wb[name].max_row - 2
             for name in wb.sheetnames if name != "Master"
             and wb[name].max_row - 2 < minimum_history_rows(
                 is_daily, previous_rows.get(name, 0))}
    if short:
        print(f"\nFATAL: refusing to write {out} — {len(short)} sheet(s) are "
              f"below the frequency-aware history floor: "
              f"{dict(list(short.items())[:6])} ... Bloomberg likely returned "
              f"nothing (Terminal logged out / outage). The existing master is "
              f"left untouched.", flush=True)
        return 1

    if out.exists():
        import shutil
        from datetime import datetime as _dt
        bdir = out.parent / "backups"
        bdir.mkdir(exist_ok=True)
        bak = bdir / f"{out.stem}.{_dt.now():%Y%m%d_%H%M%S}{out.suffix}"
        shutil.copy2(out, bak)
        olds = sorted(bdir.glob(f"{out.stem}.*{out.suffix}"))
        for f in olds[:-7]:
            f.unlink()
        print(f"== backed up existing master -> {bak} ==", flush=True)

    wb.save(out)
    print(f"\n== wrote {out} ({len(wb.sheetnames)} sheets) ==", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
