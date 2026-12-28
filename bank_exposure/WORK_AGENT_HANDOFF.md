# Work-agent handoff — Bank & Counterparty Exposure module

Paste the block below to the local Merck work agent.

```text
Please add the new Bank & Counterparty Exposure module from our public repo
cjende1/treasury-performance-dashboard to our local Streamlit app.

1. In our EXISTING local clone of the repo (same folder we always use), run:
       git pull
   Do NOT clone into a new folder and do NOT reset or discard local changes.
2. The update only ADDS new files under bank_exposure/ and APPENDS sections to DATA_CONTRACT.md
   (section 11) and README.md. It does not modify perf_dashboard_template.html,
   page_treasury_perf.py or perf_engine.py.
3. Do NOT touch our local edits to perf_dashboard_template.html (CP Tie-Out Bridge etc.).
   If git reports a conflict in those files, stop and tell me; do not overwrite them.
4. Take bank_exposure/bank_exposure_template.html VERBATIM. Verify it before use:
       sha256sum bank_exposure/bank_exposure_template.html
   Expected SHA-256:
       4200b0f8f24d5b5b6e7874e1815f37c58e22ae057e12c699beae82dea6d2fa0d
   If the hash differs, stop and tell me.
5. Make NO visual, CSS, layout or chart edits to bank_exposure_template.html. Only wire data:
   - today's money-market / LVNAV fund balances by account from our blotter loader
     (account 4ZT2 = Onshore, 4ZTI = Offshore; the blotter may print 4ZT1 for 4ZTI),
   - direct holdings from our Bloomberg Portfolio Manager export (preferred: it has Industry Group,
     Industry Subgroup, FullPCname and short-term ratings) or blotter CP trades,
   - the REAL cp_issuer_map (ticker / FullPCname parent -> bank / non-bank), maintained locally as
     a copy of bank_exposure/classify/cp_issuer_map.csv (the repo copy is synthetic),
   - optionally the Daily Master workbook path (daily_master=...) for the Tier 1 issuer cap.
6. Build the payload with bank_exposure.build_payload.build_bank_exposure_payload(...) and check
   bank_exposure.build_payload.validate_payload(payload) == []. Render with
   bank_exposure.page_bank_exposure.render_bank_exposure_section(payload) as a new section or tab
   on the Performance Analytics page.
7. Keep real data out of git: real balances, blotters, PM exports, Daily Master, the real
   cp_issuer_map and any .xlsx/.xlsm must stay local (do not commit or push them).
8. SSB DIR is confirmed (Dec 27, 2026) as the State Street USD Liquidity LVNAV Fund
   (IE00BBT33N09): keep bank_exposure/fund_map.json -> ssb_dir_treatment = "fund".
```
