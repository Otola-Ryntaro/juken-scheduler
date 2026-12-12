#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
juken-scheduler 単一HTML Webアプリケーション ビルドスクリプト (Visual-First Editorial v8)
使い方:
  python3 scripts/build.py                       # index.html と app/index.html を再生成
  python3 scripts/build.py --check               # マスタJSONとHTML生成の整合性検証（CI用）
  python3 scripts/build.py --dist _site          # GitHub Pages 公開用静的バンドルを生成
"""

import argparse
import json
import shutil
from datetime import date, datetime, time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = REPO_ROOT / "data" / "all_schools.json"
OUT_REPO_ROOT = REPO_ROOT / "index.html"
OUT_REPO_APP = REPO_ROOT / "app" / "index.html"

master = json.loads(DATA_PATH.read_text(encoding="utf-8"))
schools_list = master.get("schools", [])
exam_total = sum(len(s.get("exams", [])) for s in schools_list)
def validate_master():
    school_ids = set()
    for school in schools_list:
        sid = school["school_id"]
        if not sid or sid in school_ids:
            raise ValueError(f"Duplicate or empty school ID: {sid}")
        school_ids.add(sid)
        exam_ids = set()
        for exam in school["exams"]:
            eid = exam["exam_id"]
            if not eid or eid in exam_ids:
                raise ValueError(f"{sid}: duplicate or empty exam ID {eid}")
            exam_ids.add(eid)
            if exam["slot"] not in {"AM", "PM"}:
                raise ValueError(f"{sid}:{eid}: invalid slot")
            fee = exam.get("fee_jpy")
            unknown_fee = fee is None and (
                "fee_jpy" in exam.get("research_verification", {}).get("unconfirmed_fields", [])
                or any("fee_jpy" in variant.get("values", {}) for variant in exam.get("variants", []))
            )
            if not unknown_fee and (isinstance(fee, bool) or not isinstance(fee, int) or fee < 0):
                raise ValueError(f"{sid}:{eid}: missing or invalid exam fee")
            exam_day = date.fromisoformat(exam["date"])
            def optional_date(field):
                return date.fromisoformat(exam[field]) if exam.get(field) else None
            deadline = optional_date("application_deadline")
            result = optional_date("result_date")
            enrollment = optional_date("enrollment_deadline")
            if (deadline and deadline > exam_day) or (result and result < exam_day) or (result and enrollment and enrollment < result):
                raise ValueError(f"{sid}:{eid}: out-of-order dates")
            if exam.get("result_datetime"):
                dt = datetime.fromisoformat(exam["result_datetime"])
                if result and result != dt.date():
                    raise ValueError(f"{sid}:{eid}: inconsistent result date")
            for field in ("application_deadline_time", "enrollment_deadline_time"):
                if exam.get(field):
                    time.fromisoformat(exam[field])
    counts = master["meta"]["counts"]
    if not school_ids or not exam_total or (len(school_ids), exam_total) != (counts["total_schools"], counts["total_exams"]):
        raise ValueError("Master metadata counts do not match the school and exam records")


validate_master()
master_json = json.dumps(master, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>併願設計室 __ADMISSION_YEAR__ — 首都圏中学受験スケジュール</title>
  <!-- UI asset licenses
__UI_LICENSES__
  -->
  <style>__UTILITIES_CSS__</style>
  <style>
    :root {
      --paper: #F3F5F8;
      --paper-subtle: #E6EAF0;
      --paper-hover: #EDF0F5;
      --surface: #FFFFFF;
      --surface-pm: #F8FAFC;
      --ink: #111318;
      --ink-2: #3E4552;
      --ink-3: #5E6675;
      --rule: #D5DCE6;
      --rule-strong: #111318;
      --navy: #0B3B70;
      --navy-hover: #082B54;
      --navy-tint: #E8F0FA;
      --vermilion: #C93322;
      --vermilion-tint: #FCEEEB;
      --pine: #136844;
      --pine-tint: #E8F5EE;
      --ochre: #8E5606;
      --ochre-tint: #FBF3E4;
      --font-sans: "Zen Kaku Gothic New", "BIZ UDPGothic", "Hiragino Kaku Gothic ProN", "Hiragino Sans", "Yu Gothic", Meiryo, sans-serif;
    }

    * { box-sizing: border-box; }
    ::selection { background: var(--navy); color: #FFFFFF; }

    body {
      font-family: var(--font-sans);
      font-size: 14px;
      line-height: 1.5;
      background-color: var(--paper);
      color: var(--ink);
      caret-color: var(--navy);
      -webkit-font-smoothing: antialiased;
      margin: 0;
    }

    h1 { font-size: 20px; line-height: 1.25; font-weight: 700; margin: 0; }
    h2 { font-size: 15px; line-height: 1.35; font-weight: 700; margin: 0; }
    h3 { font-size: 13.5px; line-height: 1.4; font-weight: 700; margin: 0; }
    h4 { font-size: 12.5px; line-height: 1.4; font-weight: 700; margin: 0; }

    .num {
      font-variant-numeric: tabular-nums;
      font-feature-settings: "tnum" 1;
    }

    :focus-visible {
      outline: 2px solid var(--navy);
      outline-offset: 1px;
    }

    .thin-scroll::-webkit-scrollbar { width: 6px; height: 6px; }
    .thin-scroll::-webkit-scrollbar-track { background: transparent; }
    .thin-scroll::-webkit-scrollbar-thumb { background: #C2CBD8; border-radius: 3px; }
    .thin-scroll::-webkit-scrollbar-thumb:hover { background: #94A0B2; }

    .sheet {
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: 6px;
      padding: 14px 16px;
    }

    .btn-primary {
      background: var(--navy);
      color: #FFFFFF;
      border: 1px solid var(--navy);
      border-radius: 5px;
      font-weight: 700;
      transition: background-color 140ms ease;
    }
    .btn-primary:hover { background: var(--navy-hover); border-color: var(--navy-hover); }

    .btn-outline {
      background: var(--surface);
      color: var(--ink);
      border: 1px solid var(--rule);
      border-radius: 5px;
      font-weight: 500;
      transition: all 140ms ease;
    }
    .btn-outline:hover { background: var(--paper-hover); border-color: #B4BECB; }

    .seg-group {
      display: inline-flex;
      background: #DCE2EC;
      padding: 2px;
      border-radius: 5px;
      gap: 2px;
    }
    .seg-btn {
      padding: 4px 10px;
      border-radius: 4px;
      font-size: 12px;
      font-weight: 700;
      color: var(--ink-2);
      transition: all 130ms ease;
      white-space: nowrap;
    }
    .seg-btn:hover { color: var(--ink); }
    .seg-btn.is-active {
      background: var(--surface);
      color: var(--ink);
      box-shadow: 0 1px 2px rgba(17, 19, 24, 0.08);
    }

    .main-tab {
      position: relative;
      padding: 11px 12px;
      font-size: 13px;
      font-weight: 700;
      color: var(--ink-3);
      border-bottom: 2px solid transparent;
      transition: color 140ms ease, border-color 140ms ease;
      white-space: nowrap;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .main-tab:hover { color: var(--ink); }
    .main-tab.is-active {
      color: var(--ink);
      border-bottom-color: var(--vermilion);
    }

    .filter-chip {
      padding: 3px 8px;
      border-radius: 4px;
      font-size: 11.5px;
      font-weight: 500;
      background: var(--paper);
      color: var(--ink-2);
      transition: all 130ms ease;
      white-space: nowrap;
    }
    .filter-chip:hover { background: #E2E7F0; color: var(--ink); }
    .filter-chip.is-active {
      background: var(--ink);
      color: #FFFFFF;
      font-weight: 700;
    }

    .dot {
      display: inline-block;
      width: 7px;
      height: 7px;
      border-radius: 9999px;
      flex-shrink: 0;
    }
    .dot-safe { background-color: var(--pine); }
    .dot-fit  { background-color: var(--navy); }
    .dot-chal { background-color: var(--ochre); }
    .dot-hard { background-color: var(--vermilion); }
    .dot-unknown, .bar-unknown { background-color: var(--ink-3); }
    .tag-unknown { color: var(--ink-3); background: var(--paper); }
    .legacy-panel { margin-bottom: 16px; border: 1px solid #D8BC83; background: #FFFBF2; }
    .legacy-panel h2 { margin-bottom: 8px; }
    .legacy-item { padding: 12px 0; border-top: 1px solid #E8DAC1; }
    .legacy-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 8px; }
    .legacy-controls select { max-width: 100%; flex: 1 1 260px; padding: 7px; border: 1px solid #BFC5CE; background: white; }
    .legacy-meta { color: #5E6675; font-size: 12px; line-height: 1.6; margin: 4px 0; }
    .legacy-history { margin-top: 10px; font-size: 12px; }
    @media print { .legacy-panel { display: none; } }

    .bar-safe { background-color: var(--pine); }
    .bar-fit  { background-color: var(--navy); }
    .bar-chal { background-color: var(--ochre); }
    .bar-hard { background-color: var(--vermilion); }

    .tag-safe { color: var(--pine); background: var(--pine-tint); }
    .tag-fit  { color: var(--navy); background: var(--navy-tint); }
    .tag-chal { color: var(--ochre); background: var(--ochre-tint); }
    .tag-hard { color: var(--vermilion); background: var(--vermilion-tint); }

    .timetable-grid {
      width: 100%;
      border-collapse: collapse;
      table-layout: fixed;
    }
    .timetable-grid th, .timetable-grid td {
      border: 1px solid #E2E7EF;
      vertical-align: top;
    }
    .slot-target-active {
      background-color: #EBF2FC !important;
      box-shadow: inset 0 0 0 2px var(--navy);
    }

    /* Priority Seal Circle */
    .prio-pill {
      appearance: none;
      -webkit-appearance: none;
      border: none;
      border-radius: 4px;
      padding: 1px 6px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      text-align: center;
    }

    input[type="range"].editorial-range {
      -webkit-appearance: none;
      appearance: none;
      height: 4px;
      background: #C5CEDB;
      border-radius: 2px;
    }
    input[type="range"].editorial-range::-webkit-slider-thumb {
      -webkit-appearance: none;
      appearance: none;
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: var(--navy);
      cursor: pointer;
      border: 2px solid #FFFFFF;
      box-shadow: 0 1px 3px rgba(0,0,0,0.25);
    }

    .grab-scroll { cursor: grab; }
    .grab-scroll:active { cursor: grabbing; }

    .schedule-toolbar, .calendar-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; }
    .schedule-toolbar { justify-content: space-between; margin-bottom: 10px; }
    .schedule-toolbar label, .calendar-controls label { font-size: 12px; color: var(--ink-2); }
    .schedule-toolbar select, .calendar-controls select { min-height: 36px; padding: 5px 8px; background: var(--surface); border: 1px solid var(--rule); border-radius: 4px; }
    .schedule-grid-wide { min-width: 720px; }
    .schedule-grid-single { min-width: 0; }
    .schedule-grid-single td:first-child, .schedule-grid-single th:first-child { width: 44px; }
    .schedule-window { font-size: 12px; color: var(--ink-3); }
    .schedule-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; font-size: 11px; color: var(--ink-3); }
    .calendar-controls { margin: 12px 0 6px; }
    .calendar-controls button { min-height: 40px; padding: 8px 12px; font-size: 12px; }
    .calendar-controls button:disabled { opacity: .5; cursor: not-allowed; }
    .calendar-note, .calendar-counts { margin: 6px 0; font-size: 12px; line-height: 1.6; color: var(--ink-3); }
    .calendar-counts { color: var(--ink-2); font-weight: 700; }
    .agenda-list { margin: 10px 0 0; padding: 0; list-style: none; }
    .agenda-item { display: grid; grid-template-columns: 76px minmax(0,1fr) auto; gap: 10px; align-items: start; padding: 10px 0; border-top: 1px solid var(--rule); font-size: 12px; }
    .agenda-date { color: var(--navy); font-weight: 700; font-variant-numeric: tabular-nums; }
    .agenda-title { color: var(--ink); font-weight: 700; overflow-wrap: anywhere; }
    .agenda-detail { margin-top: 3px; color: var(--ink-3); line-height: 1.6; }
    .agenda-item button { min-height: 36px; padding: 5px 8px; font-size: 12px; }
    .calendar-review summary { cursor: pointer; padding: 10px 0 4px; font-size: 12px; color: var(--ink-2); }
    .calendar-review ul { margin: 6px 0 0; padding-left: 18px; font-size: 12px; line-height: 1.7; color: var(--ink-3); }
    .exam-facts { display: grid; grid-template-columns: 76px minmax(0,1fr); gap: 5px 10px; margin: 10px 0; font-size: 12px; }
    .exam-facts dt { color: var(--ink-3); }
    .exam-facts dd { margin: 0; color: var(--ink-2); overflow-wrap: anywhere; }
    .field-state { margin-left: 7px; color: var(--ink-3); font-size: 11px; }
    .field-state-unconfirmed { color: var(--ochre); }
    .exam-card-detail { font-size: 11px; line-height: 1.5; color: var(--ink-3); overflow-wrap: anywhere; }
    .family-save-state { margin: 0; font-size: 11px; color: var(--ink-3); }
    .card-remove { opacity: 1 !important; min-width: 24px; min-height: 24px; }
    @media (max-width: 767px) {
      .schedule-toolbar { align-items: flex-start; }
      .schedule-toolbar label { width: 100%; }
      .schedule-toolbar select { width: 100%; margin-top: 4px; min-height: 42px; }
      .calendar-controls { align-items: stretch; }
      .calendar-controls label { flex: 1; }
      .calendar-controls select { min-height: 42px; }
      .calendar-controls button { width: 100%; min-height: 44px; }
      .agenda-item { grid-template-columns: 65px minmax(0,1fr) auto; gap: 8px; }
      .agenda-item button { min-height: 40px; }
    }

    #printSheet { display: none; }
    @media print {
      @page { size: A4 landscape; margin: 8mm; }
      body { background: #FFFFFF !important; color: #000000 !important; font-size: 9.5pt; }
      #appRoot, #toastContainer, #schoolDrawer, #presetModal, #guideModal, #jsonModal, #confirmModal {
        display: none !important;
      }
      #printSheet { display: block !important; }
      .print-table { width: 100%; border-collapse: collapse; }
      .print-table th, .print-table td {
        border: 1px solid #666666;
        padding: 4px 6px;
        font-size: 8.5pt;
        vertical-align: top;
      }
      .print-table th {
        background: #F0F2F5 !important;
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
      }
    }
  </style>
</head>
<body class="min-h-screen flex flex-col">

  <!-- ======================= APP ROOT ======================= -->
  <div id="appRoot" class="flex-1 flex flex-col pb-16 md:pb-6">

    <!-- 1. MINIMALIST MASTHEAD -->
    <header class="bg-[#FFFFFF] border-b border-[#D5DCE6] sticky top-0 z-30">
      <div class="max-w-[1640px] mx-auto px-3 sm:px-5 flex flex-wrap xl:flex-nowrap items-center justify-between gap-2">
        <div class="flex items-center gap-2.5 py-2 shrink-0">
          <span class="w-1 h-5 bg-[#C93322] rounded-sm shrink-0" aria-hidden="true"></span>
          <h1 class="tracking-tight text-[#111318] whitespace-nowrap">併願設計室</h1>
          <span class="text-xs font-bold text-[#5E6675] num">__ADMISSION_YEAR__</span>
        </div>

        <!-- 4 Visual Mode Tabs -->
        <nav class="hidden md:flex items-center gap-1 -mb-px shrink-0" aria-label="ビュー切替">
          <button type="button" data-view="board" class="main-tab is-active">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2v4" />  <path d="M16 2v4" />  <rect width="18" height="18" x="3" y="4" rx="2" />  <path d="M3 10h18" /></svg>
            <span>スケジュール</span>
            <span id="navRiskPip" class="px-1.5 py-0.5 rounded-[3px] text-[11px] num"></span>
          </button>
          <button type="button" data-view="matrix" class="main-tab">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="18" height="18" x="3" y="3" rx="2" />  <path d="M3 9h18" />  <path d="M3 15h18" />  <path d="M9 3v18" />  <path d="M15 3v18" /></svg>
            <span>偏差値マップ</span>
          </button>
          <button type="button" data-view="branch" class="main-tab">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="6" x2="6" y1="3" y2="15" />  <circle cx="18" cy="6" r="3" />  <circle cx="6" cy="18" r="3" />  <path d="M18 9a9 9 0 0 1-9 9" /></svg>
            <span>合否・手続ガント</span>
          </button>
          <button type="button" data-view="cost" class="main-tab">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v16a2 2 0 0 0 2 2h16" />  <path d="M7 16h8" />  <path d="M7 11h12" />  <path d="M7 6h3" /></svg>
            <span>費用・3案比較</span>
          </button>
        </nav>

        <!-- Clean Icon+Short-Label Actions -->
        <div class="flex items-center gap-1.5 py-1.5 shrink-0">
          <button type="button" id="btnUndo" class="hidden btn-outline px-2 py-1.5 text-xs items-center gap-1 text-[#0B3B70] font-bold" title="元に戻す">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 14 4 9l5-5" />  <path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11" /></svg>
          </button>
          <button type="button" id="btnOpenPreset" class="btn-outline px-2.5 py-1.5 text-xs inline-flex items-center gap-1.5" title="代表的な併願サンプル">
            <svg aria-hidden="true" class="w-3.5 h-3.5 text-[#3E4552]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z" />  <path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65" />  <path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65" /></svg>
            <span>サンプル</span>
          </button>
          <button type="button" id="btnShareUrl" class="btn-outline px-2.5 py-1.5 text-xs inline-flex items-center gap-1" title="URL共有">
            <svg aria-hidden="true" class="w-3.5 h-3.5 text-[#3E4552]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="18" cy="5" r="3" />  <circle cx="6" cy="12" r="3" />  <circle cx="18" cy="19" r="3" />  <line x1="8.59" x2="15.42" y1="13.51" y2="17.49" />  <line x1="15.41" x2="8.59" y1="6.51" y2="10.49" /></svg>
          </button>
          <button type="button" id="btnOpenJson" class="btn-outline px-2.5 py-1.5 text-xs inline-flex items-center gap-1" title="JSON保存・復元">
            <svg aria-hidden="true" class="w-3.5 h-3.5 text-[#3E4552]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v8" />  <path d="m16 6-4 4-4-4" />  <rect width="20" height="8" x="2" y="14" rx="2" />  <path d="M6 18h.01" />  <path d="M10 18h.01" /></svg>
          </button>
          <button type="button" id="btnOpenGuide" class="btn-outline w-7 h-7 inline-flex items-center justify-center text-xs font-bold text-[#3E4552]" title="凡例・データ基準">
            <span>?</span>
          </button>
          <button type="button" id="btnPrint" class="btn-primary px-3 py-1.5 text-xs inline-flex items-center gap-1.5">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2" />  <path d="M6 9V3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v6" />  <rect x="6" y="14" width="12" height="8" rx="1" /></svg>
            <span>A4印刷</span>
          </button>
        </div>
      </div>
    </header>

    <!-- 2. COMPACT CONTROL & VISUAL METER BAR -->
    <section class="bg-[#FFFFFF] border-b border-[#D5DCE6]">
      <div class="max-w-[1640px] mx-auto px-3 sm:px-5 py-2 flex flex-wrap items-center justify-between gap-2.5">
        <!-- Left: Gender + Mock + Deviation Slider -->
        <div class="flex flex-wrap items-center gap-2">
          <div class="seg-group" role="group" aria-label="区分">
            <button type="button" data-gender="girls" class="gender-btn seg-btn">女子</button>
            <button type="button" data-gender="boys" class="gender-btn seg-btn">男子</button>
            <button type="button" data-gender="all" class="gender-btn seg-btn">全校</button>
          </div>

          <div class="seg-group" role="group" aria-label="基準模試">
            <button type="button" data-moshi="yotsuya" class="moshi-btn seg-btn">四谷</button>
            <button type="button" data-moshi="nichinoken" class="moshi-btn seg-btn">日能研換算</button>
            <button type="button" data-moshi="sapix" class="moshi-btn seg-btn">SAPIX換算</button>
            <button type="button" data-moshi="shutoken" class="moshi-btn seg-btn">首都模試換算</button>
          </div>

          <div class="inline-flex items-center gap-1 bg-[#F3F5F8] px-2 py-0.5 rounded-[5px]" id="devControlBox">
            <button type="button" id="btnDevMinus" class="w-5 h-5 rounded hover:bg-[#DCE2EC] text-[#111318] font-bold text-xs flex items-center justify-center" aria-label="0.5下げる">−</button>
            <input type="number" id="inputMyDev" min="25" max="82" step="0.5" value="64" aria-label="偏差値" class="w-11 text-center font-bold text-sm text-[#0B3B70] bg-transparent py-0.5 num focus:outline-none">
            <button type="button" id="btnDevPlus" class="w-5 h-5 rounded hover:bg-[#DCE2EC] text-[#111318] font-bold text-xs flex items-center justify-center" aria-label="0.5上げる">＋</button>
            <input type="range" id="sliderMyDev" min="30" max="78" step="0.5" value="64" aria-label="偏差値スライダー" class="editorial-range w-20 cursor-pointer">
          </div>
        </div>

        <!-- Center: Visual Gauge Strip (Zero Sentence Clutter!) -->
        <div id="visualMeterStrip" class="hidden xl:flex items-center gap-5 text-xs"></div>

        <!-- Right: Pattern A / B / C Pills + Icon Controls -->
        <div class="flex items-center gap-1.5 ml-auto">
          <div id="patternTabs" class="seg-group" role="tablist"></div>
          <button type="button" id="btnRenamePattern" class="btn-outline w-7 h-7 inline-flex items-center justify-center text-[#3E4552]" title="プラン名・メモを編集">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9" />  <path d="M16.376 3.622a1 1 0 0 1 3.002 3.002L7.368 18.635a2 2 0 0 1-.855.506l-2.872.838a.5.5 0 0 1-.62-.62l.838-2.872a2 2 0 0 1 .506-.854z" /></svg>
          </button>
          <button type="button" id="btnDuplicatePattern" class="btn-outline w-7 h-7 inline-flex items-center justify-center text-[#3E4552]" title="別案へ複製">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2" ry="2" />  <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" /></svg>
          </button>
          <button type="button" id="btnClearPattern" class="btn-outline w-7 h-7 inline-flex items-center justify-center text-[#C93322]" title="白紙にする">
            <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />  <path d="M3 3v5h5" /></svg>
          </button>
        </div>
      </div>

      <!-- Optional Inline Name/Memo Drawer (Hidden unless pencil clicked) -->
      <div id="renamePatternRow" class="hidden border-t border-[#E6EAF0] bg-[#F8FAFC]">
        <div class="max-w-[1640px] mx-auto px-3 sm:px-5 py-2 flex flex-wrap items-center gap-2">
          <input type="text" id="inputPatternName" maxlength="32" placeholder="プラン名" class="text-xs bg-white border border-[#D5DCE6] rounded px-2.5 py-1.5 w-52">
          <input type="text" id="inputPatternMemo" maxlength="100" placeholder="メモ（A4印刷用）" class="flex-1 min-w-[200px] text-xs bg-white border border-[#D5DCE6] rounded px-2.5 py-1.5">
          <button type="button" id="btnSavePatternName" class="btn-primary px-3 py-1.5 text-xs">保存</button>
          <button type="button" id="btnCancelPatternName" class="btn-outline px-2.5 py-1.5 text-xs">閉じる</button>
        </div>
      </div>
    </section>

    <!-- ======================= MAIN WORKSPACE ======================= -->
    <main class="max-w-[1640px] w-full mx-auto px-3 sm:px-5 pt-3 flex-1">

      <!-- ================= VIEW 1: SCHEDULE DIAGRAM + VISUAL PICKER ================= -->
      <section id="legacyPlanPanel" class="sheet legacy-panel hidden" aria-labelledby="legacyPlanHeading">
        <h2 id="legacyPlanHeading">入試を選び直す</h2>
        <p class="legacy-meta">以前の候補と公式の入試枠の対応を確認できませんでした。元の優先度・合否・メモは保存しています。以下の旧候補は日程・費用の計算とカレンダー書き出しに含めません。</p>
        <p class="legacy-meta">以前取り込んだカレンダーの予定は自動取消されません。選び直した後に、取り込み先でも旧予定を確認してください。</p>
        <div id="legacyPlanList"></div>
      </section>
      <div id="viewBoard" class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">

        <!-- Left 8 Cols: Visual Timetable + Diagrammatic Signals -->
        <section id="boardMainCol" class="lg:col-span-8 space-y-3">

          <!-- 1A. January Strip (Compact Visual Tickets) -->
          <div class="sheet">
            <div class="flex items-center justify-between mb-2">
              <div class="flex items-center gap-2">
                <h2>1月までの入試</h2>
                <span id="janCountLabel" class="text-xs text-[#5E6675] num"></span>
              </div>
              <button type="button" id="btnTargetJan" class="px-2 py-0.5 rounded text-xs font-bold text-[#0B3B70] hover:bg-[#E8F0FA] transition">＋ 1月まで</button>
            </div>
            <div id="janBoardGrid" class="grid grid-cols-1 sm:grid-cols-3 gap-2"></div>
          </div>

          <!-- 1B. February 1-5+ Visual Timetable -->
          <div class="sheet">
            <div class="schedule-toolbar">
              <div><h2>日程ボード</h2><span class="schedule-window">1/15〜2/28・午前と午後で予定を組む</span></div>
              <label for="boardDate">表示する日 <select id="boardDate" aria-label="日程ボードの日付"></select></label>
            </div>
            <div class="flex items-center justify-between mb-2 flex-wrap gap-2">
              <span id="boardDateLabel" class="text-xs font-bold text-[#3E4552] num"></span>
              <!-- Compact Visual Legend (Replaces Instructional Sentences!) -->
              <div class="schedule-legend">
                <span class="inline-flex items-center gap-1"><span class="dot dot-safe"></span>安全 ＋3以上</span>
                <span class="inline-flex items-center gap-1"><span class="dot dot-fit"></span>適正 0〜＋3未満</span>
                <span class="inline-flex items-center gap-1"><span class="dot dot-chal"></span>挑戦 −3〜0未満</span>
                <span class="inline-flex items-center gap-1"><span class="dot dot-hard"></span>高挑戦</span>
              </div>
            </div>
            <div class="overflow-x-auto thin-scroll">
              <table id="scheduleTable" class="timetable-grid schedule-grid-wide" aria-label="選択中の案の午前・午後の予定">
                <thead id="febBoardThead"></thead>
                <tbody id="febBoardTbody"></tbody>
              </table>
            </div>
            <p class="calendar-note">色分けは四谷基準の偏差値差です。合格確率を表すものではありません。</p>
            <div id="laterBoardWrap" class="hidden"><h3 class="mt-3 mb-2">2/6以降の予定</h3><div id="laterBoardGrid" class="grid grid-cols-1 sm:grid-cols-3 gap-2"></div></div>
          </div>

          <section id="calendarPanel" class="sheet" aria-labelledby="calendarHeading">
            <div class="flex items-center justify-between flex-wrap gap-2"><h2 id="calendarHeading">受験と締切</h2><span id="calendarPlanName" class="text-xs text-[#5E6675]"></span></div>
            <p id="familySaveState" class="family-save-state" role="status">このブラウザに3案を保存します。</p>
            <div class="calendar-controls">
              <label for="calendarReminder">通知の目安 <select id="calendarReminder"><option value="1440">1日前</option><option value="120">2時間前</option><option value="60">1時間前</option><option value="0">予定時刻</option><option value="none">通知なし</option></select></label>
              <button type="button" id="btnExportCalendar" class="btn-primary">スマホのカレンダーへ</button>
            </div>
            <p id="calendarCounts" class="calendar-counts num" aria-live="polite"></p>
            <p class="calendar-note">選択中の案をカレンダーファイル（.ics）で保存します。日時を公式確認できた予定に通知設定を付けます。通知の表示・音は取り込み先のカレンダー設定に依存します。実機での通知確認は未実施です。</p>
            <p class="calendar-note">登録済みの予定は自動更新されません。変更後は以前の予定を確認してから取り込み直してください。</p>
            <ol id="upcomingAgenda" class="agenda-list" aria-label="直近の受験と締切"></ol>
            <details id="calendarReview" class="calendar-review"><summary id="calendarReviewSummary">要項の確認が必要な予定</summary><ul id="calendarReviewList"></ul></details>
          </section>

          <!-- 1C. Diagrammatic Signal Strip (Flow Visuals Instead of Prose Paragraphs!) -->
          <div id="diagnosisAnchor" class="sheet">
            <div class="flex items-center justify-between mb-2">
              <h2>スケジュール自動検証</h2>
              <span id="diagSummaryTag" class="text-xs font-bold num"></span>
            </div>
            <div id="diagnosisList" class="grid grid-cols-1 md:grid-cols-2 gap-2"></div>
          </div>
        </section>

        <!-- Right 4 Cols: Sticky Visual Candidate Finder -->
        <aside id="boardFinderCol" class="lg:col-span-4 sheet lg:sticky lg:top-[58px] flex flex-col max-h-[calc(100vh-74px)]">
          <div class="pb-2.5 mb-2 border-b border-[#E6EAF0] space-y-2">
            <!-- Active Slot Pill OR Title -->
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <h2 id="finderTitle" class="truncate">学校検索</h2>
                <span id="finderCountBadge" class="text-xs text-[#5E6675] num shrink-0"></span>
              </div>
              <div class="flex items-center gap-1.5 shrink-0">
                <button type="button" id="btnClearSlotTarget" class="hidden px-2 py-0.5 rounded bg-[#0B3B70] text-white text-[11px] font-bold">全日程 ×</button>
                <select id="selectListSort" aria-label="並び順" class="text-xs bg-[#F3F5F8] rounded px-2 py-1 text-[#111318] font-medium focus:outline-none">
                  <option value="fit">適正順</option>
                  <option value="dev_desc">偏差値順</option>
                  <option value="date_asc">日程順</option>
                  <option value="cost_asc">学費順</option>
                </select>
              </div>
            </div>

            <!-- Search Bar -->
            <div class="relative">
              <svg aria-hidden="true" class="w-3.5 h-3.5 text-[#5E6675] absolute left-2.5 top-1/2 -translate-y-1/2" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8" />  <path d="m21 21-4.3-4.3" /></svg>
              <input type="text" id="inputSearch" placeholder="学校名・駅名（ / ）" class="w-full pl-8 pr-16 py-1.5 text-xs bg-[#F3F5F8] rounded-[5px] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0B3B70]">
              <div class="absolute right-1.5 top-1/2 -translate-y-1/2 flex items-center gap-1">
                <button type="button" id="btnClearSearch" class="hidden text-[#5E6675] hover:text-[#111318] p-0.5" aria-label="クリア">
                  <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18" />  <path d="m6 6 12 12" /></svg>
                </button>
                <button type="button" id="btnResetFilters" class="text-[11px] text-[#5E6675] hover:text-[#111318] px-1.5 py-0.5 rounded hover:bg-[#E6EAF0]">初期化</button>
              </div>
            </div>

            <!-- Compact Visual Filter Pills -->
            <div class="flex flex-wrap items-center gap-1">
              <button type="button" data-pref="東京" class="pref-pill filter-chip">東京</button>
              <button type="button" data-pref="神奈川" class="pref-pill filter-chip">神奈川</button>
              <button type="button" data-pref="埼玉" class="pref-pill filter-chip">埼玉</button>
              <button type="button" data-pref="千葉" class="pref-pill filter-chip">千葉</button>
              <span class="text-[#D5DCE6]">|</span>
              <button type="button" data-slotf="AM" class="slot-pill filter-chip">AM</button>
              <button type="button" data-slotf="PM" class="slot-pill filter-chip">PM</button>
              <span class="text-[#D5DCE6]">|</span>
              <button type="button" data-zonef="safe" class="zone-pill filter-chip"><span class="dot dot-safe mr-1"></span>安全</button>
              <button type="button" data-zonef="fit" class="zone-pill filter-chip"><span class="dot dot-fit mr-1"></span>適正</button>
              <button type="button" data-zonef="chal" class="zone-pill filter-chip"><span class="dot dot-chal mr-1"></span>挑戦</button>
            </div>
            <div class="flex flex-wrap items-center gap-1">
              <button type="button" data-tagf="sansu" class="tag-pill filter-chip">算数1科</button>
              <button type="button" data-tagf="2ka" class="tag-pill filter-chip">2科/1科</button>
              <button type="button" data-tagf="tekisei" class="tag-pill filter-chip">国公立・適性</button>
              <button type="button" data-tagf="eiken" class="tag-pill filter-chip">英語</button>
              <button type="button" data-tagf="defer" class="tag-pill filter-chip">延納</button>
              <button type="button" data-tagf="lateapp" class="tag-pill filter-chip">直前締切</button>
            </div>
          </div>

          <!-- Candidate Rows -->
          <div id="finderList" class="flex-1 overflow-y-auto thin-scroll divide-y divide-[#EDF0F5]"></div>
        </aside>
      </div>

      <!-- ================= VIEW 2: FULL-WIDTH DEVIATION MATRIX ================= -->
      <section id="viewMatrix" class="hidden">
        <div class="sheet">
          <div class="pb-3 mb-3 border-b border-[#E6EAF0] flex flex-wrap items-center justify-between gap-3">
            <div class="flex items-center gap-3">
              <h2>日程×偏差値マップ</h2>
              <span id="matrixCountBadge" class="text-xs text-[#5E6675] num"></span>
            </div>
            <div class="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs whitespace-nowrap">
              <span class="inline-flex items-center gap-1"><span class="dot dot-safe"></span>安全</span>
              <span class="inline-flex items-center gap-1"><span class="dot dot-fit"></span>適正</span>
              <span class="inline-flex items-center gap-1"><span class="dot dot-chal"></span>挑戦</span>
              <span class="inline-flex items-center gap-1"><span class="dot dot-hard"></span>高挑戦</span>
              <button type="button" id="btnBackToBoard" class="btn-primary px-3 py-1 text-xs ml-2">スケジュールへ戻る</button>
            </div>
          </div>

          <div class="mb-3 flex flex-wrap items-center gap-3 text-xs">
            <label class="flex items-center gap-1.5">入試日
              <select id="matrixDate" class="btn-outline bg-white px-2 py-1.5"></select>
            </label>
            <label class="flex items-center gap-1.5">偏差値の範囲
              <select id="matrixDeviationRange" class="btn-outline bg-white px-2 py-1.5">
                <option value="">すべて</option>
                <option value="3">本人の偏差値 ±3</option>
                <option value="5">本人の偏差値 ±5</option>
                <option value="10">本人の偏差値 ±10</option>
              </select>
            </label>
            <button type="button" id="matrixClearFinderFilters" class="hidden btn-outline px-2 py-1.5"></button>
          </div>
          <div id="matrixScrollWrap" class="overflow-x-auto thin-scroll grab-scroll">
            <table id="matrixTable" class="w-full border-collapse text-xs min-w-[1220px]">
              <thead id="matrixThead" class="bg-[#E6EAF0] text-[#111318]"></thead>
              <tbody id="matrixTbody"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- ================= VIEW 3: VISUAL GANTT TIMELINE & PASS/FAIL SIMULATOR ================= -->
      <section id="viewBranch" class="hidden space-y-4">
        <!-- Visual Swimlane Gantt Chart (出願 ── 試験 ── 発表 ── 手続期限 vs 第1志望発表ライン!) -->
        <div class="sheet space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b border-[#E6EAF0]">
            <div class="flex items-center gap-4 flex-wrap">
              <h2>出願・試験・発表・手続 ガントチャート</h2>
              <div class="flex items-center gap-3 text-[11px] text-[#3E4552]">
                <span class="inline-flex items-center gap-1"><span class="w-2 h-2 rounded-full bg-[#5E6675]"></span>出願締切</span>
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[#0B3B70]"></span>試験</span>
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-full bg-[#8E5606]"></span>発表</span>
                <span class="inline-flex items-center gap-1"><span class="w-3 h-1.5 rounded-sm bg-[#136844]"></span>手続猶予</span>
                <span class="inline-flex items-center gap-1 text-[#C93322] font-bold"><span class="w-0.5 h-3 bg-[#C93322] inline-block"></span>第1志望発表</span>
              </div>
            </div>
            <div class="flex flex-wrap gap-1">
              <button type="button" data-scen="reset" class="scen-btn btn-outline px-2.5 py-1 text-xs">登録した合否</button>
              <button type="button" data-scen="win_main" class="scen-btn btn-outline px-2.5 py-1 text-xs">順当合格</button>
              <button type="button" data-scen="retry_feb2" class="scen-btn btn-outline px-2.5 py-1 text-xs">2/1惜敗→後半</button>
              <button type="button" data-scen="safe_mode" class="scen-btn btn-outline px-2.5 py-1 text-xs">1月苦戦</button>
            </div>
          </div>

          <div id="scenarioStatus" role="status" class="text-xs font-bold text-[#0B3B70]"></div>
          <div id="branchSummaryBanner" class="px-3 py-2 rounded-[5px] text-xs"></div>
          <div id="ganttContainer" class="overflow-x-auto thin-scroll"></div>
        </div>

        <!-- Compact Chronological Checklist -->
        <div class="sheet">
          <h2 class="pb-2.5 mb-2 border-b border-[#E6EAF0]">時系列チェックリスト</h2>
          <div id="actionTimeline" class="grid grid-cols-1 md:grid-cols-2 gap-x-6 divide-y md:divide-y-0"></div>
        </div>
      </section>

      <!-- ================= VIEW 4: VISUAL COST WATERFALL & 3-PATTERN MATRIX ================= -->
      <section id="viewCost" class="hidden space-y-4">
        <div class="sheet space-y-4">
          <h2 class="pb-2.5 border-b border-[#E6EAF0]">費用・延納キャッシュフロー</h2>
          <div id="costVisualHeader"></div>
          <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start pt-2">
            <div id="costExamBreakdown" class="lg:col-span-5"></div>
            <div id="costTuitionTable" class="lg:col-span-7 overflow-x-auto thin-scroll"></div>
          </div>
        </div>

        <div class="sheet space-y-3">
          <h2 class="pb-2.5 border-b border-[#E6EAF0]">3案 比較ボード</h2>
          <div id="compareContainer"></div>
        </div>
      </section>

    </main>

    <!-- MOBILE BOTTOM BAR -->
    <nav class="md:hidden fixed bottom-0 inset-x-0 z-30 bg-[#FFFFFF] border-t border-[#D5DCE6] grid grid-cols-5 text-[11px]">
      <button type="button" data-mnav="board" class="mnav-btn py-2 flex flex-col items-center justify-center gap-0.5 font-bold">
        <svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2v4" />  <path d="M16 2v4" />  <rect width="18" height="18" x="3" y="4" rx="2" />  <path d="M3 10h18" /></svg>
        <span>併願表</span>
      </button>
      <button type="button" data-mnav="finder" class="mnav-btn py-2 flex flex-col items-center justify-center gap-0.5 font-bold">
        <svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8" />  <path d="m21 21-4.3-4.3" /></svg>
        <span>検索</span>
      </button>
      <button type="button" data-mnav="matrix" class="mnav-btn py-2 flex flex-col items-center justify-center gap-0.5 font-bold">
        <svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="18" height="18" x="3" y="3" rx="2" />  <path d="M3 9h18" />  <path d="M3 15h18" />  <path d="M9 3v18" />  <path d="M15 3v18" /></svg>
        <span>マップ</span>
      </button>
      <button type="button" data-mnav="branch" class="mnav-btn py-2 flex flex-col items-center justify-center gap-0.5 font-bold">
        <svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="6" x2="6" y1="3" y2="15" />  <circle cx="18" cy="6" r="3" />  <circle cx="6" cy="18" r="3" />  <path d="M18 9a9 9 0 0 1-9 9" /></svg>
        <span>ガント</span>
      </button>
      <button type="button" data-mnav="cost" class="mnav-btn py-2 flex flex-col items-center justify-center gap-0.5 font-bold">
        <svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v16a2 2 0 0 0 2 2h16" />  <path d="M7 16h8" />  <path d="M7 11h12" />  <path d="M7 6h3" /></svg>
        <span>費用・比較</span>
      </button>
    </nav>
  </div>

  <!-- ======================= SLIDE-OVER SCHOOL SHEET ======================= -->
  <div id="schoolDrawer" class="hidden fixed inset-0 z-40 bg-[#111318]/30 flex justify-end">
    <div class="bg-[#FFFFFF] w-full max-w-lg h-full border-l border-[#D5DCE6] shadow-2xl flex flex-col overflow-hidden">
      <div id="schoolDrawerHeader" class="px-5 py-3.5 bg-[#F8FAFC] border-b border-[#E6EAF0] flex items-start justify-between gap-3"></div>
      <div id="schoolDrawerBody" class="p-5 overflow-y-auto thin-scroll flex-1 space-y-4"></div>
    </div>
  </div>

  <!-- ======================= COMPACT DIALOGS ======================= -->
  <div id="presetModal" class="hidden fixed inset-0 z-40 bg-[#111318]/35 flex items-center justify-center p-4">
    <div class="bg-[#FFFFFF] w-full max-w-md rounded-[6px] border border-[#111318] shadow-xl p-4 space-y-3">
      <div class="flex items-center justify-between pb-2 border-b border-[#E6EAF0]">
        <h3>併願サンプルを展開</h3>
        <button type="button" id="btnClosePreset" class="text-[#5E6675] hover:text-[#111318]" aria-label="閉じる"><svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18" />  <path d="m6 6 12 12" /></svg></button>
      </div>
      <div class="space-y-2 text-xs">
        <button type="button" data-preset="girls_top" class="preset-choice w-full text-left p-3 rounded-[5px] bg-[#F8FAFC] hover:bg-[#E8F0FA] transition flex items-center justify-between gap-2">
          <div>
            <div class="font-bold text-sm text-[#111318]">女子・難関バランス</div>
            <div class="text-[#5E6675] mt-0.5">栄東・明の星 → 2/1吉祥＋広尾PM → 2/2豊島岡 → 2/3鷗友</div>
          </div>
          <span class="px-2 py-1 rounded bg-white font-bold text-[#0B3B70] num shrink-0">四谷 64</span>
        </button>
        <button type="button" data-preset="boys_top" class="preset-choice w-full text-left p-3 rounded-[5px] bg-[#F8FAFC] hover:bg-[#E8F0FA] transition flex items-center justify-between gap-2">
          <div>
            <div class="font-bold text-sm text-[#111318]">男子・難関＆午後算数</div>
            <div class="text-[#5E6675] mt-0.5">栄東・渋幕 → 2/1駒東＋都市大PM → 2/2聖光 → 2/3浅野</div>
          </div>
          <span class="px-2 py-1 rounded bg-white font-bold text-[#0B3B70] num shrink-0">四谷 66</span>
        </button>
        <button type="button" data-preset="coed_mid" class="preset-choice w-full text-left p-3 rounded-[5px] bg-[#F8FAFC] hover:bg-[#E8F0FA] transition flex items-center justify-between gap-2">
          <div>
            <div class="font-bold text-sm text-[#111318]">共学・大学付属バランス</div>
            <div class="text-[#5E6675] mt-0.5">大宮開成・専松 → 2/1農大一＋青稜PM → 2/2法政二 → 2/3三田国際</div>
          </div>
          <span class="px-2 py-1 rounded bg-white font-bold text-[#0B3B70] num shrink-0">四谷 56</span>
        </button>
        <button type="button" data-preset="public_combo" class="preset-choice w-full text-left p-3 rounded-[5px] bg-[#F8FAFC] hover:bg-[#E8F0FA] transition flex items-center justify-between gap-2">
          <div>
            <div class="font-bold text-sm text-[#111318]">都立一貫＋私立併願</div>
            <div class="text-[#5E6675] mt-0.5">栄東・市川 → 2/1広尾小石川＋農大一PM → 2/3都立小石川</div>
          </div>
          <span class="px-2 py-1 rounded bg-white font-bold text-[#0B3B70] num shrink-0">四谷 61</span>
        </button>
      </div>
    </div>
  </div>

  <div id="jsonModal" class="hidden fixed inset-0 z-40 bg-[#111318]/35 flex items-center justify-center p-4">
    <div class="bg-[#FFFFFF] w-full max-w-sm rounded-[6px] border border-[#111318] shadow-xl p-4 space-y-3 text-xs">
      <div class="flex items-center justify-between pb-2 border-b border-[#E6EAF0]">
        <h3>データ保存・復元</h3>
        <button type="button" id="btnCloseJson" class="text-[#5E6675] hover:text-[#111318]" aria-label="閉じる"><svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18" />  <path d="m6 6 12 12" /></svg></button>
      </div>
      <div class="grid grid-cols-2 gap-2 pt-1">
        <button type="button" id="btnDownloadJson" class="btn-primary py-2.5 px-3 inline-flex items-center justify-center gap-1.5">
          <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />  <polyline points="7 10 12 15 17 10" />  <line x1="12" x2="12" y1="15" y2="3" /></svg>
          <span>JSON保存</span>
        </button>
        <label class="btn-outline py-2.5 px-3 inline-flex items-center justify-center gap-1.5 cursor-pointer font-bold">
          <svg aria-hidden="true" class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />  <polyline points="17 8 12 3 7 8" />  <line x1="12" x2="12" y1="3" y2="15" /></svg>
          <span>JSON読込</span>
          <input type="file" id="inputJsonFile" accept=".json,application/json" class="hidden">
        </label>
      </div>
    </div>
  </div>

  <div id="guideModal" class="hidden fixed inset-0 z-40 bg-[#111318]/35 flex items-center justify-center p-4">
    <div class="bg-[#FFFFFF] w-full max-w-lg rounded-[6px] border border-[#111318] shadow-xl p-5 space-y-4 text-xs">
      <div class="flex items-center justify-between pb-2 border-b border-[#E6EAF0]">
        <h3>アイコン凡例・模試換算表</h3>
        <button type="button" id="btnCloseGuide" class="text-[#5E6675] hover:text-[#111318]" aria-label="閉じる"><svg aria-hidden="true" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18" />  <path d="m6 6 12 12" /></svg></button>
      </div>
      <!-- Visual Conversion Table Instead of Prose Paragraphs! -->
      <div>
        <h4 class="mb-1.5">模試の偏差値換算</h4>
        <p class="mb-2">四谷大塚Aラインの収録値を基に、他模試は共通の対応表で概算します。各模試が公表する学校別・男女別の値と差が生じます。</p>
        <table class="w-full border-collapse text-center num border border-[#E6EAF0]">
          <thead class="bg-[#F3F5F8] font-bold">
            <tr><th class="p-1.5 border">四谷A80</th><th class="p-1.5 border">日能研R4</th><th class="p-1.5 border">SAPIX 80%</th><th class="p-1.5 border">首都模試80%</th></tr>
          </thead>
          <tbody>
            <tr><td class="p-1.5 border font-bold">70</td><td class="p-1.5 border">69.5</td><td class="p-1.5 border">63.0</td><td class="p-1.5 border">77.5</td></tr>
            <tr><td class="p-1.5 border font-bold">65</td><td class="p-1.5 border">64.5</td><td class="p-1.5 border">57.5</td><td class="p-1.5 border">74.0</td></tr>
            <tr><td class="p-1.5 border font-bold">60</td><td class="p-1.5 border">59.5</td><td class="p-1.5 border">51.5</td><td class="p-1.5 border">70.5</td></tr>
            <tr><td class="p-1.5 border font-bold">55</td><td class="p-1.5 border">55.0</td><td class="p-1.5 border">45.0</td><td class="p-1.5 border">66.5</td></tr>
            <tr><td class="p-1.5 border font-bold">50</td><td class="p-1.5 border">50.0</td><td class="p-1.5 border">40.0</td><td class="p-1.5 border">61.5</td></tr>
          </tbody>
        </table>
      </div>
      <div class="grid grid-cols-2 gap-2">
        <div class="p-2.5 rounded bg-[#E8F5EE] text-[#136844]"><b>後出しOK</b>：先行校の発表後90分以上出願猶予あり</div>
        <div class="p-2.5 rounded bg-[#FBF3E4] text-[#8E5606]"><b>延納</b>：一時金または無償で2月本命発表まで待機可</div>
        <div class="p-2.5 rounded bg-[#FCEEEB] text-[#C93322]"><b>移動不可</b>：午前校の面接・終了時刻と午後集合が衝突</div>
        <div class="p-2.5 rounded bg-[#F3F5F8] text-[#3E4552]"><b>要項確認</b>　収録値がない項目です。学校の最新要項をご確認ください。</div>
      </div>
      <p id="dataCoverage" class="text-xs text-[#5E6675]"></p>
    </div>
  </div>

  <div id="confirmModal" class="hidden fixed inset-0 z-50 bg-[#111318]/35 flex items-center justify-center p-4">
    <div class="bg-[#FFFFFF] w-full max-w-xs rounded-[6px] border border-[#111318] shadow-xl p-4 space-y-3 text-xs">
      <h3 id="confirmTitle">確認</h3>
      <p id="confirmMessage" class="text-[#3E4552] m-0"></p>
      <div class="flex justify-end gap-2 pt-1">
        <button type="button" id="btnConfirmCancel" class="btn-outline px-3 py-1.5">キャンセル</button>
        <button type="button" id="btnConfirmOk" class="px-3 py-1.5 rounded-[5px] font-bold bg-[#C93322] text-white">白紙にする</button>
      </div>
    </div>
  </div>

  <div id="toastContainer" class="fixed bottom-16 md:bottom-5 right-4 z-50 space-y-2 pointer-events-none"></div>
  <div id="printSheet"></div>

  <script>
    const MASTER_DATA = __MASTER_JSON__;
  </script>

  <script>
__CALENDAR_JS__
  </script>

  <script>
    (function () {
      "use strict";

      const ADMISSION_YEAR = Number(MASTER_DATA.meta.year);
      const scheduleDate = function (monthDay) { return ADMISSION_YEAR + "-" + monthDay; };
      const SCHEDULE_START = scheduleDate("01-15");
      const SCHEDULE_END = scheduleDate("02-28");
      const STORAGE_KEY = "juken_scheduler_2027_v8_state";
      const LEGACY_KEYS = ["juken_scheduler_2027_v7_state", "juken_scheduler_2027_v6_state"];

      const SCHOOLS = MASTER_DATA.schools || [];
      const SCHOOL_BY_ID = {};
      const EXAM_BY_KEY = {};
      SCHOOLS.forEach(function (s) {
        SCHOOL_BY_ID[s.school_id] = s;
        (s.exams || []).forEach(function (e) {
          const key = s.school_id + ":" + e.exam_id;
          EXAM_BY_KEY[key] = { school: s, exam: e, key: key };
        });
      });

      function isLegacyExam(exam) { return Boolean(exam && exam.lifecycle_status === "legacy_unresolved"); }
      function activeEntries(entries) {
        return (entries || []).filter(function (entry) {
          const rec = EXAM_BY_KEY[entry.key];
          return rec && !isLegacyExam(rec.exam);
        });
      }
      const allExamRecords = Object.values(EXAM_BY_KEY).filter(function (rec) { return !isLegacyExam(rec.exam); });
      const provisionalCount = allExamRecords.filter(function (r) { return r.exam.provisional; }).length;
      document.getElementById("dataCoverage").textContent =
        SCHOOLS.length + "校・" + allExamRecords.length + "回を収録。暫定データは" + provisionalCount +
        "回です。学校詳細の「募集要項」で、個別の出典・照合項目を確認できます。";

      const MOSHI_ANCHORS = [
        [74, 73.5, 67.5, 80.0],
        [70, 69.5, 63.0, 77.5],
        [65, 64.5, 57.5, 74.0],
        [60, 59.5, 51.5, 70.5],
        [55, 55.0, 45.0, 66.5],
        [50, 50.0, 40.0, 61.5],
        [45, 44.5, 35.0, 56.0],
        [35, 34.5, 27.0, 45.0],
        [28, 28.0, 22.0, 38.0]
      ];
      const MOSHI_IDX = { yotsuya: 0, nichinoken: 1, sapix: 2, shutoken: 3 };
      const MOSHI_META = {
        yotsuya:    { label: "四谷A80", full: "四谷大塚 A80 / 早稲アカ" },
        nichinoken: { label: "日能研換算", full: "日能研換算（参考値）" },
        sapix:      { label: "SAPIX換算", full: "SAPIX換算（参考値）" },
        shutoken:   { label: "首都模試換算", full: "首都圏模試換算（参考値）" }
      };

      function interp1D(val, fromCol, toCol) {
        if (fromCol === toCol) return val;
        const pts = MOSHI_ANCHORS.slice().sort(function (a, b) { return a[fromCol] - b[fromCol]; });
        if (val <= pts[0][fromCol]) return Math.round((pts[0][toCol] + (val - pts[0][fromCol])) * 2) / 2;
        const last = pts[pts.length - 1];
        if (val >= last[fromCol]) return Math.round((last[toCol] + (val - last[fromCol])) * 2) / 2;
        for (let i = 0; i < pts.length - 1; i++) {
          const x0 = pts[i][fromCol], x1 = pts[i + 1][fromCol];
          if (val >= x0 && val <= x1) {
            const t = (x1 === x0) ? 0 : (val - x0) / (x1 - x0);
            return Math.round((pts[i][toCol] + t * (pts[i + 1][toCol] - pts[i][toCol])) * 2) / 2;
          }
        }
        return val;
      }

      function toYotsuya(val, moshi) { return interp1D(Number(val) || 55, MOSHI_IDX[moshi] || 0, 0); }
      function scoreValue(value) {
        if (value === null || value === undefined || value === "") return null;
        const number = Number(value);
        return Number.isFinite(number) && number > 0 && number <= 100 ? number : null;
      }
      function fromYotsuya(yVal, moshi) {
        const score = scoreValue(yVal);
        return score === null ? null : moshi === "yotsuya" ? score : interp1D(score, 0, MOSHI_IDX[moshi] || 0);
      }
      function scoreText(value) { return value === null ? "未確認" : String(value); }

      function scoreDifference(zone) {
        if (zone.diff === null) return "偏差値未確認";
        return "四谷基準差 " + (zone.diff > 0 ? "+" : "") + zone.diff;
      }

      function getZoneInfo(myYotsuya, examYotsuya) {
        const score = scoreValue(examYotsuya);
        if (score === null) return { code: "unknown", short: "未確認", dotCls: "dot-unknown", barCls: "bar-unknown", tagCls: "tag-unknown", diff: null };
        const diff = myYotsuya - score;
        if (diff >= 3) return { code: "safe", short: "安全", dotCls: "dot-safe", barCls: "bar-safe", tagCls: "tag-safe", diff: diff };
        if (diff >= 0) return { code: "fit",  short: "適正", dotCls: "dot-fit",  barCls: "bar-fit",  tagCls: "tag-fit",  diff: diff };
        if (diff >= -3) return { code: "chal", short: "挑戦", dotCls: "dot-chal", barCls: "bar-chal", tagCls: "tag-chal", diff: diff };
        return { code: "hard", short: "高挑戦", dotCls: "dot-hard", barCls: "bar-hard", tagCls: "tag-hard", diff: diff };
      }

      const PRESETS = {
        girls_top: {
          gender: "girls", moshi: "yotsuya", myDev: 64,
          patternName: "A案：女子難関バランス",
          memo: "1月明の星 → 2/1吉祥＋広尾PM → 2/2豊島岡 → 2/3鷗友",
          entries: [
            { key: "c29:c29-1", priority: 5, role: "前受け", branchRule: "always", result: "pending" },
            { key: "s21:21-1",  priority: 4, role: "お守り", branchRule: "always", result: "pending" },
            { key: "s05:05-1",  priority: 2, role: "本命",   branchRule: "always", result: "pending" },
            { key: "c03:c03-2", priority: 3, role: "挑戦",   branchRule: "always", result: "pending" },
            { key: "s04:04-1",  priority: 1, role: "挑戦",   branchRule: "always", result: "pending" },
            { key: "s06:06-2",  priority: 3, role: "相応",   branchRule: "if_prev_fail", result: "pending" }
          ]
        },
        boys_top: {
          gender: "boys", moshi: "yotsuya", myDev: 66,
          patternName: "A案：男子難関＆午後算数",
          memo: "渋幕5万円延納＋2/1都市大PMで初日合格確保",
          entries: [
            { key: "c29:c29-3", priority: 5, role: "前受け", branchRule: "always", result: "pending" },
            { key: "c02:c02-1", priority: 3, role: "挑戦",   branchRule: "always", result: "pending" },
            { key: "b07:b07-1", priority: 2, role: "本命",   branchRule: "always", result: "pending" },
            { key: "b13:b13-2", priority: 4, role: "お守り", branchRule: "always", result: "pending" },
            { key: "b03:b03-1", priority: 1, role: "挑戦",   branchRule: "always", result: "pending" },
            { key: "b20:b20-1", priority: 3, role: "相応",   branchRule: "skip_if_top_pass", result: "pending" }
          ]
        },
        coed_mid: {
          gender: "all", moshi: "yotsuya", myDev: 56,
          patternName: "A案：共学・付属バランス",
          memo: "専松延納＋青稜PMから2/2法政第二本命",
          entries: [
            { key: "c78:c78-1", priority: 5, role: "前受け", branchRule: "always", result: "pending" },
            { key: "c71:c71-1", priority: 4, role: "お守り", branchRule: "always", result: "pending" },
            { key: "c11:c11-1", priority: 2, role: "本命",   branchRule: "always", result: "pending" },
            { key: "c39:c39-1b",priority: 4, role: "お守り", branchRule: "always", result: "pending" },
            { key: "c56:c56-1m",priority: 1, role: "本命",   branchRule: "always", result: "pending" },
            { key: "c13:c13-m", priority: 3, role: "挑戦",   branchRule: "if_prev_fail", result: "pending" }
          ]
        },
        public_combo: {
          gender: "all", moshi: "yotsuya", myDev: 61,
          patternName: "A案：都立一貫＋私立併願",
          memo: "2/3都立小石川の受検と、私立各校の入学手続期限を比較",
          entries: [
            { key: "c29:c29-1", priority: 5, role: "前受け", branchRule: "always", result: "pending" },
            { key: "c24:c24-1", priority: 3, role: "相応",   branchRule: "always", result: "pending" },
            { key: "c09:c09-1", priority: 2, role: "本命",   branchRule: "always", result: "pending" },
            { key: "c11:c11-2", priority: 4, role: "お守り", branchRule: "always", result: "pending" },
            { key: "c90:c90-1", priority: 1, role: "本命",   branchRule: "always", result: "pending" }
          ]
        }
      };

      function filterValidEntries(entries) {
        return activeEntries(entries);
      }

      function createDefaultState() {
        return {
          gender: "girls",
          moshi: "yotsuya",
          myDev: 64,
          activeView: "board",
          mobileSub: "board",
          activePatternId: "A",
          listSort: "fit",
          boardDate: window.innerWidth < 768 ? scheduleDate("02-01") : "",
          calendarReminder: 1440,
          checkedTodos: {},
          filters: {
            q: "",
            prefs: ["東京", "神奈川", "埼玉", "千葉"],
            slots: ["AM", "PM"],
            zones: [],
            tags: [],
            exactDate: null,
            exactSlot: null
          },
          patterns: [
            {
              id: "A",
              name: PRESETS.girls_top.patternName,
              memo: PRESETS.girls_top.memo,
              entries: filterValidEntries(JSON.parse(JSON.stringify(PRESETS.girls_top.entries)))
            },
            {
              id: "B",
              name: "B案：強気チャレンジ",
              memo: "2/1女子学院の午後拘束と大妻午後の重複を確認する例",
              entries: filterValidEntries([
                { key: "c29:c29-3", priority: 5, role: "前受け", branchRule: "always", result: "pending" },
                { key: "s21:21-1",  priority: 4, role: "お守り", branchRule: "always", result: "pending" },
                { key: "s02:02-1",  priority: 1, role: "挑戦",   branchRule: "always", result: "pending" },
                { key: "s12:12-p",  priority: 5, role: "お守り", branchRule: "always", result: "pending" },
                { key: "s04:04-1",  priority: 2, role: "挑戦",   branchRule: "always", result: "pending" },
                { key: "s06:06-2",  priority: 3, role: "本命",   branchRule: "always", result: "pending" }
              ])
            },
            {
              id: "C",
              name: "C案：堅実プラン",
              memo: "連戦を抑えて確実に第1・第2志望を取り切る",
              entries: filterValidEntries([
                { key: "s22:22-1",  priority: 4, role: "前受け", branchRule: "always", result: "pending" },
                { key: "s21:21-1",  priority: 3, role: "相応",   branchRule: "always", result: "pending" },
                { key: "s06:06-1",  priority: 1, role: "本命",   branchRule: "always", result: "pending" },
                { key: "s12:12-p",  priority: 4, role: "お守り", branchRule: "always", result: "pending" },
                { key: "s05:05-2",  priority: 2, role: "本命",   branchRule: "skip_if_top_pass", result: "pending" }
              ])
            }
          ]
        };
      }

      let state = createDefaultState();
      let undoStack = [];
      let previewScenario = null;
      let openedSharedPlan = false;
      let saveStatus = "このブラウザに3案を保存します。家族への引継ぎは共有URL・保存ファイルをご利用ください。";

      function pushUndo(label) {
        undoStack.push({ label: label, state: JSON.parse(JSON.stringify(state)) });
        if (undoStack.length > 15) undoStack.shift();
      }

      window.performUndo = function () {
        if (undoStack.length === 0) return;
        const snap = undoStack.pop();
        state = snap.state;
        previewScenario = null;
        saveState();
        renderAll();
        showToast("元に戻しました");
      };

      function saveState() {
        try {
          localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
          saveStatus = "このブラウザに保存済み。家族への引継ぎは共有URL・保存ファイルをご利用ください。";
          if (openedSharedPlan) {
            window.history.replaceState(null, "", window.location.href.split("#")[0]);
            openedSharedPlan = false;
          }
        } catch (e) {
          saveStatus = "このブラウザに保存できません。画面を閉じる前に保存ファイルを書き出してください。";
        }
      }

      function normalizeSavedState(saved, strictKeys) {
        if (!saved || !Array.isArray(saved.patterns) || saved.patterns.length !== 3) throw new Error("3案のデータが必要です");
        const result = createDefaultState();
        const ids = ["A", "B", "C"];
        const seen = new Set();
        result.patterns = saved.patterns.map(function (pattern, i) {
          if (!pattern || !Array.isArray(pattern.entries)) throw new Error("候補一覧の形式を確認してください");
          const id = pattern.id == null ? ids[i] : pattern.id;
          if (!ids.includes(id) || seen.has(id)) throw new Error("プランIDが重複または不正です");
          seen.add(id);
          const keys = new Set();
          const entries = [];
          for (const item of pattern.entries) {
            if (!item || typeof item.key !== "string") throw new Error("入試回の形式を確認してください");
            if (!Object.hasOwn(EXAM_BY_KEY, item.key)) {
              if (strictKeys) throw new Error("この年度の一覧にない入試回が含まれています");
              continue;
            }
            if (keys.has(item.key)) continue;
            keys.add(item.key);
            const priority = Number(item.priority);
            entries.push({
              key: item.key, priority: Number.isInteger(priority) && priority >= 1 && priority <= 8 ? priority : 3,
              role: typeof item.role === "string" ? item.role : "相応",
              branchRule: typeof item.branchRule === "string" ? item.branchRule : "always",
              result: ["pending", "pass", "fail", "skip"].includes(item.result) ? item.result : "pending",
              ...(typeof item.memo === "string" ? { memo: item.memo } : {}),
              ...(isLegacyExam(EXAM_BY_KEY[item.key].exam) && typeof item.replacement_key === "string" &&
                Object.hasOwn(EXAM_BY_KEY, item.replacement_key) && !isLegacyExam(EXAM_BY_KEY[item.replacement_key].exam) &&
                EXAM_BY_KEY[item.key].school.school_id === EXAM_BY_KEY[item.replacement_key].school.school_id
                  ? { replacement_key: item.replacement_key } : {})
            });
          }
          return { id, name: typeof pattern.name === "string" && pattern.name ? pattern.name : id + "案",
            memo: typeof pattern.memo === "string" ? pattern.memo : "", entries };
        });
        const allowed = {
          gender: ["girls", "boys", "all"], moshi: Object.keys(MOSHI_META), activePatternId: ids,
          activeView: ["board", "matrix", "branch", "cost"], mobileSub: ["board", "finder", "matrix", "branch", "cost"],
          listSort: ["fit", "dev_desc", "date_asc", "cost_asc"]
        };
        for (const [field, choices] of Object.entries(allowed)) {
          if (choices.includes(saved[field])) result[field] = saved[field];
        }
        const score = Number(saved.myDev);
        if (Number.isFinite(score) && score > 0 && score <= 100) result.myDev = score;
        if (saved.boardDate === "" || validScheduleDate(saved.boardDate)) result.boardDate = saved.boardDate;
        if (saved.calendarReminder === null || [0, 60, 120, 1440].includes(saved.calendarReminder)) result.calendarReminder = saved.calendarReminder;
        const filters = saved.filters || {};
        for (const field of ["prefs", "slots", "zones", "tags"]) {
          if (Array.isArray(filters[field]) && filters[field].every(x => typeof x === "string")) {
            result.filters[field] = filters[field].slice();
          }
        }
        if (typeof filters.q === "string") result.filters.q = filters.q;
        if (typeof filters.exactDate === "string") result.filters.exactDate = filters.exactDate;
        if (["AM", "PM"].includes(filters.exactSlot)) result.filters.exactSlot = filters.exactSlot;
        if (saved.checkedTodos && typeof saved.checkedTodos === "object" && !Array.isArray(saved.checkedTodos)) {
          result.checkedTodos = Object.fromEntries(Object.entries(saved.checkedTodos).filter(([, checked]) => checked === true));
        }
        return result;
      }

      function loadState() {
        const storageKeys = [STORAGE_KEY].concat(LEGACY_KEYS);
        if (window.location.hash.startsWith("#plan=")) {
          try {
            const shared = JSON.parse(decodeURIComponent(escape(atob(window.location.hash.slice(6)))));
            const incoming = normalizeSavedState({
              gender: shared.g, moshi: shared.m, myDev: shared.d, activePatternId: shared.a,
              patterns: shared.p.map(function (pt) {
                return { id: pt.id, name: pt.n, memo: pt.memo, entries: pt.e.map(function (entry) {
                  return { key: entry[0], priority: entry[1], role: entry[2], branchRule: entry[3], result: entry[4], ...(entry[5] && typeof entry[5] === "object" ? { memo: entry[5].memo, replacement_key: entry[5].replacement_key } : {}) };
                }) };
              })
            }, true);
            let hasLocalPlan = false;
            try { hasLocalPlan = storageKeys.some(key => Boolean(localStorage.getItem(key))); } catch (e) {}
            if (!hasLocalPlan || window.confirm("この端末には保存済みのプランがあります。共有された3案を取り込み、保存済みの3案を置き換えますか？ キャンセルすると現在のプランを開きます。")) {
              state = incoming;
              openedSharedPlan = true;
              if (hasLocalPlan) saveState();
              return;
            }
            window.history.replaceState(null, "", window.location.href.split("#")[0]);
          } catch (e) {
            showToast("共有データを読み込めません。端末のプランを開きます。", "err");
          }
        }
        for (const key of storageKeys) {
          try {
            const raw = localStorage.getItem(key);
            if (raw) {
              state = normalizeSavedState(JSON.parse(raw), false);
              saveStatus = "このブラウザに保存済み。家族への引継ぎは共有URL・保存ファイルをご利用ください。";
              return;
            }
          } catch (e) {}
        }
      }

      function showToast(msg, tone, withUndo) {
        const wrap = document.getElementById("toastContainer");
        if (!wrap) return;
        const div = document.createElement("div");
        div.className = "pointer-events-auto px-3 py-2 rounded-[5px] shadow-lg bg-[#111318] text-white text-xs font-medium flex items-center gap-2.5 transition-opacity";
        const span = document.createElement("span");
        span.textContent = msg;
        div.appendChild(span);
        if (withUndo && undoStack.length > 0) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "px-2 py-0.5 rounded bg-white text-[#111318] font-bold";
          btn.textContent = "戻す";
          btn.addEventListener("click", function () {
            if (div.parentNode) div.parentNode.removeChild(div);
            window.performUndo();
          });
          div.appendChild(btn);
        }
        wrap.appendChild(div);
        setTimeout(function () {
          div.style.opacity = "0";
          setTimeout(function () { if (div.parentNode) div.parentNode.removeChild(div); }, 220);
        }, withUndo ? 4000 : 2200);
      }

      let pendingConfirmFn = null;
      function openConfirm(title, message, onOk) {
        document.getElementById("confirmTitle").textContent = title;
        document.getElementById("confirmMessage").textContent = message;
        pendingConfirmFn = onOk;
        document.getElementById("confirmModal").classList.remove("hidden");
      }

      function getActivePattern() {
        return state.patterns.find(function (p) { return p.id === state.activePatternId; }) || state.patterns[0];
      }

      // ================= COMPACT FORMATTING HELPERS =================
      const WEEKDAYS = ["日", "月", "火", "水", "木", "金", "土"];
      function fmtMD(isoDate) {
        if (!isoDate) return "—";
        const p = isoDate.split("-");
        return p.length === 3 ? (Number(p[1]) + "/" + Number(p[2])) : isoDate;
      }

      function fmtShortDate(isoDate) {
        if (!isoDate) return "未定";
        const p = isoDate.split("-");
        if (p.length !== 3) return isoDate;
        const dt = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
        return Number(p[1]) + "/" + Number(p[2]) + "(" + WEEKDAYS[dt.getDay()] + ")";
      }

      function fmtCompactDT(isoDate, timeStr, fullIsoDt) {
        if (fullIsoDt && fullIsoDt.indexOf("T") !== -1) {
          const p = fullIsoDt.split("T");
          return fmtMD(p[0]) + " " + p[1].slice(0, 5);
        }
        if (!isoDate) return "要項確認";
        return fmtMD(isoDate) + (timeStr ? " " + timeStr.slice(0, 5) : "");
      }

      function fmtDateTime(isoDate, timeStr, fullIsoDt) {
        if (fullIsoDt && fullIsoDt.indexOf("T") !== -1) {
          const p = fullIsoDt.split("T");
          return fmtShortDate(p[0]) + " " + p[1].slice(0, 5);
        }
        if (!isoDate) return "要項確認";
        return fmtShortDate(isoDate) + (timeStr ? " " + timeStr : "");
      }

      function toEpochMinutes(isoDate, timeStr, fullIsoDt, fallbackEndOfDay) {
        let dStr = isoDate, tStr = timeStr;
        if (fullIsoDt && fullIsoDt.indexOf("T") !== -1) {
          const p = fullIsoDt.split("T");
          dStr = p[0];
          tStr = p[1].slice(0, 5);
        }
        if (!dStr) return null;
        const dp = dStr.split("-");
        if (dp.length !== 3) return null;
        let hh = fallbackEndOfDay ? 23 : 12, mm = fallbackEndOfDay ? 59 : 0;
        if (tStr && /^\d{1,2}:\d{2}/.test(tStr)) {
          const tp = tStr.split(":");
          hh = Number(tp[0]);
          mm = Number(tp[1]);
        } else if ((tStr === null || tStr === undefined) && !fullIsoDt && fallbackEndOfDay === null) {
          return null;
        }
        return Math.floor(Date.UTC(Number(dp[0]), Number(dp[1]) - 1, Number(dp[2]), hh - 9, mm, 0) / 60000);
      }

      function fmtYen(n) {
        if (n === null || n === undefined || Number.isNaN(Number(n))) return "要項確認";
        return "¥" + Math.round(Number(n)).toLocaleString("ja-JP");
      }

      function feeTotalText(fees, compact) {
        const amount = compact ? fmtManYen(fees.totalDiscounted) : fmtYen(fees.totalDiscounted);
        if (fees.unknownFeeCount && fees.totalDiscounted === 0) return "金額未確認 " + fees.unknownFeeCount + "枠";
        return fees.unknownFeeCount ? "判明分 " + amount + " ＋ 未確認 " + fees.unknownFeeCount + "枠" : amount;
      }

      function fmtManYen(n) {
        if (n == null || !Number.isFinite(Number(n))) return "要項確認";
        if (n === 0) return "¥0";
        const man = Math.round(Number(n) / 1000) / 10;
        return "¥" + man + "万";
      }

      function esc(str) {
        if (str === null || str === undefined) return "";
        return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
      }

      function shortSchoolName(name) {
        return name
          .replace("渋谷教育学園幕張", "渋幕")
          .replace("渋谷教育学園渋谷", "渋渋")
          .replace("慶應義塾湘南藤沢", "慶應SFC")
          .replace("慶應義塾普通部", "慶應普通部")
          .replace("慶應義塾中等部", "慶應中等部")
          .replace("早稲田大学高等学院", "早大学院")
          .replace("豊島岡女子学園", "豊島岡女子")
          .replace("鷗友学園女子", "鷗友学園")
          .replace("浦和明の星女子", "浦和明の星")
          .replace("フェリス女学院", "フェリス")
          .replace("東京農業大学第一", "農大第一")
          .replace("東京都市大学付属", "都市大付属")
          .replace("東邦大学付属東邦", "東邦大東邦")
          .replace("三田国際科学学園", "三田国際")
          .replace("広尾学園小石川", "広尾小石川")
          .replace("東京都立", "都立")
          .replace("神奈川県立", "県立")
          .replace("千葉県立", "県立")
          .replace("埼玉県立", "県立")
          .replace("高等学校附属", "附")
          .replace("中等教育", "")
          .replace("教育学部附属", "附")
          .replace("大学附属", "大附")
          .replace("大学付属", "大付")
          .replace("女子学園", "女子")
          .replace("中等科", "")
          .replace("中学部", "")
          .replace("（旧：藤村女子）", "");
      }

      function shortRoundLabel(lbl) {
        return (lbl || "")
          .replace(/（.*?）/g, "")
          .replace(/^第(\d+)回/, "$1回")
          .replace(/^第(\d+)次/, "$1次")
          .replace("一般入試", "一般")
          .replace("帰国生入試", "帰国")
          .trim() || lbl;
      }

      function validScheduleDate(value) {
        if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value < SCHEDULE_START || value > SCHEDULE_END) return false;
        const date = new Date(value + "T00:00:00Z");
        return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
      }

      function verifiedExamField(exam, field) {
        if (isLegacyExam(exam)) return false;
        const evidence = exam.research_verification;
        if (!evidence || exam.provisional === true || Number(evidence.admission_year) !== ADMISSION_YEAR || !/^https?:\/\/[^\s]+$/.test(evidence.source_url || "")) return false;
        const checkedParts = /^(\d{4}-\d{2}-\d{2})(?:T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,9})?)?(Z|[+-](?:0\d|1[0-4]):[0-5]\d))?$/.exec(evidence.checked_at || "");
        if (!checkedParts || (checkedParts[2] && /^[+-]14:/.test(checkedParts[2]) && checkedParts[2].slice(-2) !== "00")) return false;
        const checkedDay = new Date(checkedParts[1] + "T00:00:00Z");
        const checked = new Date(checkedParts[2] ? evidence.checked_at : evidence.checked_at + "T00:00:00+09:00");
        if (!Number.isFinite(checkedDay.getTime()) || checkedDay.toISOString().slice(0, 10) !== checkedParts[1] || !Number.isFinite(checked.getTime()) || checked.getTime() > Date.now()) return false;
        return Array.isArray(evidence.fields) && evidence.fields.includes(field) && !(Array.isArray(evidence.unconfirmed_fields) ? evidence.unconfirmed_fields : []).some(function (unconfirmed) {
          if (typeof unconfirmed !== "string") return false;
          return unconfirmed === field || unconfirmed.startsWith(field + ".") || field.startsWith(unconfirmed + ".");
        });
      }

      function examFieldHtml(exam, field, value) {
        if (value === null || value === undefined || value === "") return '<span class="field-state-unconfirmed">' + (hasVariantField(exam, field) ? '方式による（下の条件を確認）' : '未確認') + '</span>';
        const confirmed = verifiedExamField(exam, field);
        return esc(value) + '<span class="field-state' + (confirmed ? '' : ' field-state-unconfirmed') + '">' + (confirmed ? '公式確認' : '要項照合前') + '</span>';
      }

      function examDateTimeHtml(exam, dateField, timeField, fullField) {
        const full = fullField && exam[fullField];
        if (full && full.includes("T")) return examFieldHtml(exam, fullField, fmtDateTime(null, null, full));
        return examFieldHtml(exam, dateField, exam[dateField] ? fmtShortDate(exam[dateField]) : null) + ' ／ ' +
          (timeField && exam[timeField] ? examFieldHtml(exam, timeField, exam[timeField]) : '<span class="field-state-unconfirmed">時刻未確認</span>');
      }

      function examFactsHtml(exam) {
        const assemblyField = exam.assembly_time || hasVariantField(exam, "assembly_time") ? "assembly_time" : "pm_assembly_time";
        const rows = [
          ["試験日", examFieldHtml(exam, "date", exam.date ? fmtShortDate(exam.date) : null)],
          ["集合", examFieldHtml(exam, assemblyField, exam[assemblyField])],
          ["受付締切", examFieldHtml(exam, "reception_closes", exam.reception_closes)],
          ["開始", examFieldHtml(exam, "start_time", exam.start_time)],
          ["終了", examFieldHtml(exam, "end_time", exam.end_time)],
          ["会場", examFieldHtml(exam, "venue_note", exam.venue_note)],
          ["出願締切", examDateTimeHtml(exam, "application_deadline", "application_deadline_time")],
          ["合格発表", examDateTimeHtml(exam, "result_date", null, "result_datetime")],
          ["手続締切", examDateTimeHtml(exam, "enrollment_deadline", "enrollment_deadline_time")],
          ["受験料", examFieldHtml(exam, "fee_jpy", exam.fee_jpy == null ? null : fmtYen(exam.fee_jpy))]
        ];
        const evidence = exam.research_verification;
        const source = evidence && /^https?:\/\/[^\s]+$/.test(evidence.source_url || "") ? '<p class="calendar-note"><a href="' + esc(evidence.source_url) + '" target="_blank" rel="noopener noreferrer" class="text-[#0B3B70] underline">' + esc(evidence.admission_year) + '年度 公式要項</a>・' + esc(evidence.checked_at) + '照合</p>' : '';
        return '<dl class="exam-facts">' + rows.map(function (row) { return '<dt>' + row[0] + '</dt><dd>' + row[1] + '</dd>'; }).join("") + '</dl>' + source + variantFactsHtml(exam);
      }

      function hasVariantField(exam, field) {
        return (exam.variants || []).some(function (variant) { return variant.values && Object.hasOwn(variant.values, field); });
      }

      function variantFactsHtml(exam) {
        const labels = { assembly_time: "集合", start_time: "開始", end_time: "終了", fee_jpy: "受験料" };
        const items = (exam.variants || []).map(function (variant) {
          const values = variant.values || {}, unconfirmed = variant.unconfirmed_fields || [];
          const facts = Object.keys(labels).filter(function (field) { return Object.hasOwn(values, field); }).map(function (field) {
            const value = values[field];
            const text = value == null || value === "" ? "未確認" : field === "fee_jpy" ? fmtYen(value) : value;
            return labels[field] + " " + esc(text) + (value != null && unconfirmed.includes(field) ? "（要確認）" : "");
          });
          if (!facts.length) return "";
          return '<li><b>' + esc(variant.condition || "条件を確認") + '</b>：' + facts.join("・") + '</li>';
        }).filter(Boolean);
        return items.length ? '<details class="calendar-review"><summary>科目・方式別の時間と受験料</summary><p class="calendar-note">選ぶ方式によって異なります。方式別の値は通知時刻へ自動転用しません。</p><ul>' + items.join("") + '</ul></details>' : "";
      }

      function examTimingText(exam) {
        const assemblyField = exam.assembly_time || hasVariantField(exam, "assembly_time") ? "assembly_time" : "pm_assembly_time";
        function timeText(label, field) {
          return label + " " + (exam[field] ? exam[field] + (verifiedExamField(exam, field) ? "" : "（要項照合前）") : hasVariantField(exam, field) ? "方式による" : "未確認");
        }
        return timeText("集合", assemblyField) + "・" + timeText("終了", "end_time");
      }

      function getCalendarSnapshot(now) {
        return window.JukenCalendar.buildCalendar({ entries: getActivePattern().entries, examByKey: EXAM_BY_KEY,
          admissionYear: ADMISSION_YEAR, reminderMinutes: state.calendarReminder, now: now || new Date() });
      }

      function calendarLocalDate(event) {
        return event.allDay ? event.start : new Date(new Date(event.start).getTime() + 9 * 3600000).toISOString().slice(0, 10);
      }

      function renderCalendarPanel() {
        const snapshot = getCalendarSnapshot();
        const pat = getActivePattern();
        const included = snapshot.events;
        const reference = included.filter(function (event) { return event.allDay || !event.verified; });
        const excluded = snapshot.excluded.filter(function (item) { return item.code !== "skipped"; });
        const alarms = included.filter(function (event) { return event.alarmMinutes !== null; });
        const reviewCount = reference.length + excluded.length;
        document.getElementById("calendarPlanName").textContent = pat.name;
        document.getElementById("familySaveState").textContent = saveStatus;
        document.getElementById("calendarReminder").value = state.calendarReminder === null ? "none" : String(state.calendarReminder);
        document.getElementById("calendarCounts").textContent = "書き出し " + included.length + "件・通知設定 " + alarms.length + "件・日時要確認 " + reviewCount + "件";
        document.getElementById("btnExportCalendar").disabled = included.length === 0;
        const today = new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
        const upcoming = included.filter(function (event) { return calendarLocalDate(event) >= today; }).sort(function (a, b) { return a.start.localeCompare(b.start); });
        document.getElementById("upcomingAgenda").innerHTML = upcoming.slice(0, 6).map(function (event) {
          const rec = EXAM_BY_KEY[event.key];
          const clock = event.allDay ? "終日の参考予定" : new Date(new Date(event.start).getTime() + 9 * 3600000).toISOString().slice(11, 16);
          const note = event.kind === "exam" && rec ? examTimingText(rec.exam) + "・会場 " + (rec.exam.venue_note ? rec.exam.venue_note + (verifiedExamField(rec.exam, "venue_note") ? "" : "（要項照合前）") : "未確認") : (event.allDay ? "時刻未確認・通知設定なし" : event.alarmMinutes !== null ? "通知設定あり" : event.alarmReason || "通知設定なし");
          return '<li class="agenda-item" data-calendar-kind="' + esc(event.kind) + '"><div class="agenda-date">' + esc(fmtShortDate(calendarLocalDate(event))) + '<div class="agenda-detail">' + esc(clock) + '</div></div><div><div class="agenda-title">' + esc(event.summary) + '</div><div class="agenda-detail">' + esc(note) + '</div></div>' +
            (rec ? '<button type="button" class="btn-outline" aria-label="' + esc(rec.school.name + ' ' + rec.exam.label + ' の詳細') + '" onclick="openSchoolDetail(\'' + rec.school.school_id + '\', \'' + rec.exam.exam_id + '\')">詳細</button>' : '') + '</li>';
        }).join("") || '<li class="calendar-note">' + (pat.entries.some(function (en) { return en.result !== "skip"; }) ? 'この案に今後の書き出し対象の予定はありません。未確認の締切は下の一覧から要項をご確認ください。' : '候補を追加すると、この案の受験日と締切が表示されます。') + '</li>';
        if (upcoming.length > 6) document.getElementById("upcomingAgenda").innerHTML += '<li class="calendar-note">直近6件を表示しています。書き出すファイルには対象の' + included.length + '件が入ります。</li>';
        document.getElementById("calendarReviewSummary").textContent = "日時の確認が必要 " + reviewCount + "件（終日の参考予定 " + reference.length + "・書き出し対象外 " + excluded.length + "）";
        document.getElementById("calendarReviewList").innerHTML = reference.map(function (event) {
          return '<li>' + esc(event.summary) + ' — ' + esc(event.alarmReason || "時刻未確認のため通知設定なし") + '</li>';
        }).concat(excluded.map(function (item) {
          const rec = EXAM_BY_KEY[item.key];
          return '<li>' + esc(rec ? rec.school.name + ' ' + rec.exam.label + ' — ' : '') + esc(item.reason) + '</li>';
        })).join("") || '<li>書き出しに必要な日時の未確認項目はありません。通知の動作は取り込み先でご確認ください。</li>';
      }

      function exportActiveCalendar() {
        const snapshot = getCalendarSnapshot();
        if (!snapshot.events.length) { showToast("書き出せる予定がありません。日時をご確認ください。", "err"); return; }
        const blob = new Blob([snapshot.ics], { type: "text/calendar;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = "juken-" + ADMISSION_YEAR + "-" + getActivePattern().id + ".ics";
        document.body.appendChild(link); link.click(); document.body.removeChild(link);
        setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
        showToast("カレンダーファイルを保存しました。取り込み先で通知設定をご確認ください。");
      }

      // ================= FILTERING & COMPATIBILITY =================
      function isExamEligibleForGender(school, exam, gender) {
        if (gender === "all") return true;
        const st = school.type || "", df = exam.deviation_for || "共通";
        if (gender === "girls") return st !== "男子校" && df !== "男子";
        if (gender === "boys") return st !== "女子校" && df !== "女子";
        return true;
      }

      function usableCosts(exam) {
        const c = Object.assign({}, exam.costs || {});
        for (const field of ["defer_available", "defer_until", "facility_defer_until", "defer_deposit_jpy", "first_year_total_jpy"]) {
          if (!verifiedExamField(exam, "costs." + field)) c[field] = null;
        }
        if (c.defer_available !== true) {
          c.defer_until = null;
          c.facility_defer_until = null;
          c.defer_deposit_jpy = null;
        }
        return c;
      }

      function hasDeferOrLongGrace(exam) {
        const c = usableCosts(exam);
        if (c.defer_available === true) return true;
        return Boolean(verifiedExamField(exam, "enrollment_deadline") && exam.enrollment_deadline >= scheduleDate("02-05"));
      }

      function isLateAppPossible(exam) {
        if (exam.mail_required || exam.provisional || !exam.application_deadline_time || !exam.application_deadline || !exam.date) return false;
        const dDiff = (new Date(exam.date) - new Date(exam.application_deadline)) / 86400000;
        return dDiff === 0 || (dDiff === 1 && exam.application_deadline_time >= "15:00");
      }

      function getFilteredExamRecords(ignoreExactSlot) {
        const f = state.filters;
        const myY = toYotsuya(state.myDev, state.moshi);
        const q = (f.q || "").trim().toLowerCase();
        const out = [];

        SCHOOLS.forEach(function (s) {
          if (f.prefs.indexOf(s.prefecture) === -1) return;
          const schoolText = [s.name, s.station || "", s.municipality || "", s.features || "", s.funding || ""].join(" ").toLowerCase();
          (s.exams || []).forEach(function (e) {
            if (isLegacyExam(e)) return;
            if (!isExamEligibleForGender(s, e, state.gender)) return;
            if (!ignoreExactSlot && f.exactDate) {
              if (f.exactDate === "JAN") {
                if (e.date >= scheduleDate("02-01")) return;
              } else if (f.exactDate === scheduleDate("02-05+")) {
                if (e.date < scheduleDate("02-05")) return;
              } else if (e.date !== f.exactDate) {
                return;
              }
              if (f.exactSlot && e.slot !== f.exactSlot) return;
            } else if (f.slots.indexOf(e.slot) === -1) {
              return;
            }

            if (f.zones && f.zones.length > 0) {
              const z = getZoneInfo(myY, e.hensachi_yotsuya80);
              if (f.zones.indexOf(z.code) === -1) return;
            }

            const subj = (e.subjects || "") + " " + (e.label || "");
            if (f.tags.indexOf("2ka") !== -1 && !/2科|1科|算数|国語|英語/.test(subj)) return;
            if (f.tags.indexOf("sansu") !== -1 && !/算数1科|算数選抜|算数午後|算数特/.test(subj)) return;
            if (f.tags.indexOf("tekisei") !== -1 && !(s.funding === "公立" || s.funding === "国立" || /適性/.test(subj))) return;
            if (f.tags.indexOf("eiken") !== -1 && !(e.eiken || /英語|英検|英資|グローバル/.test(subj))) return;
            if (f.tags.indexOf("defer") !== -1 && !hasDeferOrLongGrace(e)) return;
            if (f.tags.indexOf("lateapp") !== -1 && !isLateAppPossible(e)) return;

            if (q && (schoolText + " " + e.label + " " + (e.subjects || "")).toLowerCase().indexOf(q) === -1) return;
            out.push({ school: s, exam: e, key: s.school_id + ":" + e.exam_id });
          });
        });
        return out;
      }

      function transferNotice(am, pm) {
        if (am.am_restricts_pm === "impossible") return { tone: "err", text: "午後受験不可" };
        if (am.full_day_constraint || am.am_restricts_pm === "tight_1400") {
          return { tone: "err", text: "午前校の終了・午後集合を要確認" };
        }
        const assemblyField = pm.assembly_time ? "assembly_time" : "pm_assembly_time";
        const assembly = pm[assemblyField] && verifiedExamField(pm, assemblyField) ? "（集合 " + pm[assemblyField] + "）" : "（集合時刻未確認）";
        return { tone: "warn", text: "移動時間を要確認" + assembly };
      }

      // Stage notes may also mention result dates. Only extract explicitly dated exams.
      function otherStageDates(exam) {
        const dates = [];
        const pattern = /([12]次)(?:試験|検査|選抜)(?:\([^)]*\)|（[^）]*）)?(\d{4}-\d{2}-\d{2})/g;
        for (const match of (exam.two_stage_note || "").matchAll(pattern)) {
          if (match[2] !== exam.date) dates.push({ label: match[1], date: match[2] });
        }
        return dates;
      }

      // Compact visual badges for candidate rows (max 2-4 words per badge!)
      function evalCandidateBadges(school, exam, entries) {
        entries = activeEntries(entries);
        const badges = [];
        if (exam.provisional) badges.push({ tone: "warn", text: "暫定" });
        entries.forEach(function (en) {
          if (en.result === "skip") return;
          const rec = EXAM_BY_KEY[en.key];
          if (!rec || rec.exam === exam || rec.exam.date !== exam.date) return;
          const notice = rec.exam.slot === exam.slot
            ? { tone: "warn", text: "同じ時間帯に別候補" }
            : (exam.slot === "PM" ? transferNotice(rec.exam, exam) : transferNotice(exam, rec.exam));
          if (!badges.some(function (b) { return b.text === notice.text; })) badges.push(notice);
        });

        const pst = evalPostApplicationStatus({ key: school.school_id + ":" + exam.exam_id, priority: 4 }, entries);
        if (pst.code === "ok") badges.push({ tone: "good", text: "後出しOK" });
        else if (pst.code === "tight") badges.push({ tone: "warn", text: "直前出願" });

        const c = usableCosts(exam);
        if (c.defer_available === true) {
          badges.push({ tone: "good", text: c.defer_deposit_jpy === null ? "延納可・金額未確認" : c.defer_deposit_jpy === 0 ? "延納0円" : ("延納" + Math.round(c.defer_deposit_jpy / 10000) + "万") });
        }
        return badges;
      }

      // ================= FEE & POST-APPLICATION ENGINE =================
      function calcPatternFees(entries) {
        entries = activeEntries(entries);
        const bySchool = {};
        entries.forEach(function (en) {
          const rec = EXAM_BY_KEY[en.key];
          if (!rec || en.result === "skip") return;
          const sid = rec.school.school_id;
          if (!bySchool[sid]) bySchool[sid] = [];
          bySchool[sid].push({ entry: en, school: rec.school, exam: rec.exam });
        });

        let totalDiscounted = 0, totalRaw = 0, postSavable = 0, kaichiBilled = false, unknownFeeCount = 0;
        const schoolBreakdowns = [];

        Object.keys(bySchool).forEach(function (sid) {
          const items = bySchool[sid];
          const s = items[0].school, name = s.name, n = items.length;
          const unknown = items.filter(function (it) { return typeof it.exam.fee_jpy !== "number" || !Number.isFinite(it.exam.fee_jpy); });
          unknownFeeCount += unknown.length;
          const rawSum = items.reduce(function (acc, it) {
            return acc + (typeof it.exam.fee_jpy === "number" && Number.isFinite(it.exam.fee_jpy) ? it.exam.fee_jpy : 0);
          }, 0);
          totalRaw += rawSum;
          if (unknown.length) {
            totalDiscounted += rawSum;
            schoolBreakdowns.push({ school: s, items: items, rawSum, discSum: rawSum, savedByBundle: 0, appliedRule: null, unknownFeeCount: unknown.length });
            return;
          }

          let discSum = rawSum, appliedRule = null;
          if (/^開智/.test(name)) {
            if (!kaichiBilled) { discSum = 20000; kaichiBilled = true; appliedRule = "開智グループ定額 2万"; }
            else { discSum = 0; appliedRule = "グループ定額内"; }
          } else if (name.indexOf("栄東") !== -1) {
            discSum = n <= 2 ? 25000 : 35000;
            if (n >= 2) appliedRule = "複数回割引";
          } else if (name.indexOf("渋谷教育学園渋谷") !== -1) {
            discSum = [0, 23000, 38000, 53000][Math.min(n, 3)] + Math.max(0, n - 3) * 23000;
            if (n >= 2) appliedRule = "同時出願割引";
          } else if (name.indexOf("広尾学園") !== -1 && name.indexOf("小石川") === -1) {
            discSum = [0, 25000, 25000, 30000, 35000, 40000][Math.min(n, 5)];
            if (n >= 2) appliedRule = "2回まで2.5万";
          } else if (name.indexOf("三田国際") !== -1) {
            discSum = Math.ceil(n / 3) * 25000;
            if (n >= 2) appliedRule = "3回まで2.5万";
          } else if (name.indexOf("東京農業大学第一") !== -1 || name.indexOf("専修大学松戸") !== -1 || name.indexOf("跡見学園") !== -1 || name.indexOf("桐朋女子") !== -1) {
            discSum = n === 1 ? 25000 : 35000;
            if (n >= 2) appliedRule = "複数回3.5万";
          } else if (name === "東京都市大学付属" || name.indexOf("昭和女子大学") !== -1 || name.indexOf("佼成学園") !== -1) {
            discSum = 25000;
            if (n >= 2) appliedRule = "定額2.5万";
          } else if (name.indexOf("京華女子") !== -1) {
            discSum = 23000;
            if (n >= 2) appliedRule = "定額2.3万";
          } else if (name.indexOf("鷗友学園") !== -1 || name.indexOf("東洋英和") !== -1 || name.indexOf("暁星") !== -1 || name.indexOf("山手学院") !== -1) {
            discSum = n === 1 ? 25000 : 40000;
            if (n >= 2) appliedRule = "2回4万";
          } else if (name === "桐朋") {
            discSum = n === 1 ? 25000 : 38000;
            if (n >= 2) appliedRule = "2回3.8万";
          } else if (name.indexOf("山脇学園") !== -1 || name.indexOf("恵泉女学園") !== -1 || name.indexOf("晃華学園") !== -1) {
            discSum = [0, 25000, 40000, 50000][Math.min(n, 3)] + Math.max(0, n - 3) * 25000;
            if (n >= 2) appliedRule = "同時出願割引";
          } else if (name.indexOf("三輪田学園") !== -1) {
            discSum = [0, 23000, 40000, 50000, 55000][Math.min(n, 4)];
            if (n >= 2) appliedRule = "同時出願割引";
          } else if (name.indexOf("大宮開成") !== -1 || name.indexOf("埼玉栄") !== -1 || name.indexOf("芝国際") !== -1 || name.indexOf("東京女学館") !== -1 || name.indexOf("吉祥寺湧水") !== -1) {
            discSum = 25000 + (n - 1) * 5000;
            if (n >= 2) appliedRule = "2回目〜+5千円";
          } else if (name.indexOf("淑徳与野") !== -1 || name.indexOf("桐蔭学園") !== -1) {
            discSum = 25000 + (n - 1) * 10000;
            if (n >= 2) appliedRule = "2回目〜+1万";
          } else if (name.indexOf("実践女子") !== -1) {
            discSum = 22000 + (n - 1) * 10000;
            if (n >= 2) appliedRule = "2回目〜+1万";
          } else if (name.indexOf("神奈川学園") !== -1 || name.indexOf("聖園女学院") !== -1) {
            discSum = 20000 + (n - 1) * 10000;
            if (n >= 2) appliedRule = "2回目〜+1万";
          } else if (name.indexOf("麗澤") !== -1) {
            discSum = 22000 + (n - 1) * 11000;
            if (n >= 2) appliedRule = "2回目〜+1.1万";
          } else if (name.indexOf("芝浦工業大学柏") !== -1) {
            discSum = n === 1 ? 26000 : 45000;
            if (n >= 2) appliedRule = "複数回4.5万";
          } else if (name.indexOf("芝浦工業大学附属") !== -1) {
            discSum = [0, 30000, 50000, 60000][Math.min(n, 3)];
            if (n >= 2) appliedRule = "同時出願割引";
          } else if (name.indexOf("世田谷学園") !== -1) {
            let mainCnt = 0, sansuCnt = 0;
            items.forEach(function (it) { if (it.exam.fee_jpy <= 12000) sansuCnt++; else mainCnt++; });
            discSum = (mainCnt > 0 ? [0, 24000, 36000, 48000][Math.min(mainCnt, 3)] : 0) + sansuCnt * 10000;
            if (mainCnt >= 2) appliedRule = "同時出願割引";
          }

          // A single application is billed at the amount recorded for this round.
          if (n === 1 && appliedRule !== "グループ定額内") discSum = rawSum;
          totalDiscounted += discSum;
          items.forEach(function (it) {
            const pst = evalPostApplicationStatus(it.entry, entries);
            if ((pst.code === "ok" || pst.code === "tight") && n === 1) postSavable += discSum;
          });

          schoolBreakdowns.push({ school: s, items: items, rawSum: rawSum, discSum: discSum, savedByBundle: rawSum - discSum, appliedRule: appliedRule });
        });

        return {
          totalRaw: totalRaw,
          unknownFeeCount: unknownFeeCount,
          totalDiscounted: totalDiscounted,
          bundleSavings: totalRaw - totalDiscounted,
          postSavable: postSavable,
          preCommitted: Math.max(0, totalDiscounted - postSavable),
          schoolBreakdowns: schoolBreakdowns
        };
      }

      function evalPostApplicationStatus(targetEntry, allEntries) {
        allEntries = activeEntries(allEntries);
        const rec = EXAM_BY_KEY[targetEntry.key];
        if (!rec || isLegacyExam(rec.exam)) return { code: "unknown", label: "入試を選び直す", fromLabel: "" };
        const e = rec.exam, s = rec.school;
        if (s.funding === "国立" || s.funding === "公立") return { code: "pre", label: "事前出願", fromLabel: "" };
        if (e.mail_required) return { code: "pre", label: "郵送条件を確認", fromLabel: "" };
        if (e.provisional || !e.application_deadline_time || !e.application_deadline) return { code: "unknown", label: "要項確認", fromLabel: "" };

        const appMin = toEpochMinutes(e.application_deadline, e.application_deadline_time, null, null);
        let missingResult = false;

        const earlierResults = [];
        allEntries.forEach(function (other) {
          if (other.key === targetEntry.key || other.result === "skip") return;
          const oRec = EXAM_BY_KEY[other.key];
          if (!oRec) return;
          const oe = oRec.exam;
          if (oe.date > e.date) return;
          if (oe.date === e.date && !(oe.slot === "AM" && e.slot === "PM")) return;
          const resMin = oe.provisional ? null : toEpochMinutes(oe.result_date, null, oe.result_datetime, null);
          const myPrio = targetEntry.priority || 4;
          const otherPrio = other.priority || 3;
          const meaningfulPreceding = otherPrio <= myPrio;
          if (resMin === null && meaningfulPreceding) missingResult = true;
          if (resMin !== null && meaningfulPreceding) {
            earlierResults.push({ school: oRec.school, exam: oe, resMin: resMin, priority: otherPrio });
          }
        });

        earlierResults.sort(function (a, b) { return a.priority - b.priority || b.resMin - a.resMin; });

        let bestOk = null, bestTight = null;
        earlierResults.forEach(function (r) {
          const margin = appMin - r.resMin;
          const tag = shortSchoolName(r.school.name) + " " + fmtCompactDT(r.exam.result_date, null, r.exam.result_datetime) + "発";
          if (margin >= 90 && !bestOk) bestOk = { tag: tag, margin: margin };
          else if (margin >= 30 && margin < 90 && !bestTight) bestTight = { tag: tag, margin: margin };
        });

        if (bestOk) return { code: "ok", label: "後出しOK", fromLabel: bestOk.tag, margin: bestOk.margin };
        if (bestTight) return { code: "tight", label: "直前" + bestTight.margin + "分", fromLabel: bestTight.tag, margin: bestTight.margin };
        if (missingResult) return { code: "unknown", label: "発表時刻を確認", fromLabel: "" };
        return { code: "pre", label: "事前出願", fromLabel: "" };
      }

      // ================= VISUAL SIGNAL DIAGNOSTICS (DIAGRAM FLOWS, ZERO PROSE!) =================
      function runVisualSignals(pattern) {
        const entries = activeEntries(pattern.entries);
        const myY = toYotsuya(state.myDev, state.moshi);
        const signals = []; // { level: 'high'|'warn'|'good'|'info', badge: str, leftNode: str, arrow: str, rightNode: str, verdict: str, actionFn?: str, actionText?: str }

        if (entries.length === 0) return signals;

        const byDate = {};
        entries.forEach(function (en) {
          if (en.result === "skip") return;
          const rec = EXAM_BY_KEY[en.key];
          if (!rec) return;
          const d = rec.exam.date;
          if (!byDate[d]) byDate[d] = { AM: [], PM: [] };
          byDate[d][rec.exam.slot].push({ entry: en, school: rec.school, exam: rec.exam });
        });

        // 1. AM -> PM Mobility Signals
        Object.keys(byDate).sort().forEach(function (d) {
          const day = byDate[d];
          ["AM", "PM"].forEach(function (slot) {
            const candidates = day[slot];
            if (candidates.length < 2) return;
            signals.push({
              level: "warn", badge: fmtMD(d) + " " + slot + " 枠重複",
              leftNode: candidates.map(function (r) { return shortSchoolName(r.school.name) + " " + shortRoundLabel(r.exam.label); }).join("・"),
              arrow: "→", rightNode: "同じ時間帯の候補", verdict: "受験する回を選択"
            });
          });
          day.AM.forEach(function (am) {
            day.PM.forEach(function (pm) {
              const notice = transferNotice(am.exam, pm.exam);
              signals.push({
                level: notice.tone === "err" ? "high" : "warn", badge: fmtMD(d) + " 午後移動",
                leftNode: shortSchoolName(am.school.name) + " AM", arrow: "→",
                rightNode: shortSchoolName(pm.school.name) + " PM", verdict: notice.text,
                actionDate: d, actionSlot: "PM", actionText: "PM比較"
              });
            });
          });
        });

        // 2. Stage-2 & Public School Collisions
        const pub203 = [];
        entries.forEach(function (en) {
          if (en.result === "skip") return;
          const rec = EXAM_BY_KEY[en.key];
          if (!rec) return;
          if (rec.school.funding === "公立" && (rec.school.prefecture === "東京" || rec.school.prefecture === "神奈川") && rec.exam.date === scheduleDate("02-03")) {
            pub203.push(shortSchoolName(rec.school.name));
          }
          otherStageDates(rec.exam).forEach(function (stage) {
            const day = byDate[stage.date];
            if (!day) return;
            const others = day.AM.concat(day.PM).map(function (x) { return shortSchoolName(x.school.name); });
            signals.push({
              level: "warn", badge: fmtMD(stage.date) + " " + stage.label + "重複",
              leftNode: shortSchoolName(rec.school.name) + " " + stage.label, arrow: "⇄",
              rightNode: others.join("・"), verdict: "集合時刻・受験条件を確認"
            });
          });
        });
        if (pub203.length >= 2) {
          signals.push({
            level: "high",
            badge: "公立併願不可",
            leftNode: pub203[0],
            arrow: "✕",
            rightNode: pub203.slice(1).join("・"),
            verdict: "1校に絞る"
          });
        }

        // 3. Deposit / Sunk Fee Signals
        entries.forEach(function (en) {
          if (en.result === "skip") return;
          const rec = EXAM_BY_KEY[en.key];
          if (!rec || rec.school.funding === "国立" || rec.school.funding === "公立") return;
          const e = rec.exam, c = usableCosts(e);
          if (e.provisional) return;
          const higher = entries.filter(function (o) { return o.result !== "skip" && o.priority < en.priority && EXAM_BY_KEY[o.key] && EXAM_BY_KEY[o.key].school.school_id !== rec.school.school_id; });
          if (!higher.length) return;

          let maxHMin = null, maxHRec = null;
          higher.forEach(function (h) {
            const hr = EXAM_BY_KEY[h.key];
            const rm = hr.exam.provisional ? null : toEpochMinutes(hr.exam.result_date, null, hr.exam.result_datetime, null);
            if (rm !== null && (maxHMin === null || rm > maxHMin)) { maxHMin = rm; maxHRec = hr; }
          });
          if (maxHMin === null) return;

          let finalMin = toEpochMinutes(e.enrollment_deadline, e.enrollment_deadline_time, null, null);
          if (c.defer_until) {
            const dm = toEpochMinutes(null, null, c.defer_until, null);
            if (dm && (!finalMin || dm > finalMin)) finalMin = dm;
          }
          const initMin = toEpochMinutes(e.enrollment_deadline, e.enrollment_deadline_time, null, null);
          if (finalMin === null) return;

          if (finalMin < maxHMin + 60) {
            signals.push({
              level: "high",
              badge: "手続先払い",
              leftNode: shortSchoolName(rec.school.name) + " 締 " + fmtCompactDT(e.enrollment_deadline, e.enrollment_deadline_time, c.defer_until),
              arrow: "<",
              rightNode: shortSchoolName(maxHRec.school.name) + " 発 " + fmtCompactDT(maxHRec.exam.result_date, null, maxHRec.exam.result_datetime),
              verdict: fmtManYen(c.enrollment_payment_jpy ?? c.entrance_fee_jpy)
            });
          } else if (c.defer_available && initMin !== null && initMin < maxHMin + 60) {
            const dep = c.defer_deposit_jpy;
            signals.push({
              level: dep === 0 ? "good" : "warn",
              badge: "延納接続",
              leftNode: shortSchoolName(rec.school.name),
              arrow: "→",
              rightNode: shortSchoolName(maxHRec.school.name) + " 発表まで待機",
              verdict: dep === 0 ? "延納 0円" : "一時金 " + fmtManYen(dep)
            });
          }
        });

        // 4. Post-result application savings signals
        entries.forEach(function (en) {
          if (en.result === "skip") return;
          const st = evalPostApplicationStatus(en, entries);
          const rec = EXAM_BY_KEY[en.key];
          if (rec && (st.code === "ok" || st.code === "tight")) {
            signals.push({
              level: "good",
              badge: st.label,
              leftNode: st.fromLabel,
              arrow: "→",
              rightNode: shortSchoolName(rec.school.name) + " 締 " + fmtCompactDT(rec.exam.application_deadline, rec.exam.application_deadline_time, null),
              verdict: "温存可 " + fmtManYen(rec.exam.fee_jpy)
            });
          }
        });

        // 5. Stamina & Safety Net check
        const febDates = [scheduleDate("02-01"), scheduleDate("02-02"), scheduleDate("02-03"), scheduleDate("02-04"), scheduleDate("02-05")];
        let dh = 0, maxDh = 0;
        febDates.forEach(function (d) {
          if (byDate[d] && byDate[d].AM.length > 0 && byDate[d].PM.length > 0) { dh++; if (dh > maxDh) maxDh = dh; }
          else dh = 0;
        });
        if (maxDh >= 2) {
          signals.push({
            level: "warn",
            badge: "連戦負荷",
            leftNode: "AM＋PM 受験",
            arrow: "×",
            rightNode: maxDh + "日連続",
            verdict: "午後休養条件を設定"
          });
        }

        const hasSafe = entries.some(function (en) {
          const rec = EXAM_BY_KEY[en.key];
          return rec && en.result !== "skip" && getZoneInfo(myY, rec.exam.hensachi_yotsuya80).code === "safe";
        });
        const hasKnownScore = entries.some(function (en) {
          return en.result !== "skip" && scoreValue(EXAM_BY_KEY[en.key].exam.hensachi_yotsuya80) !== null;
        });
        const unknownScoreCount = entries.filter(function (en) {
          return en.result !== "skip" && scoreValue(EXAM_BY_KEY[en.key].exam.hensachi_yotsuya80) === null;
        }).length;
        if (hasKnownScore && !hasSafe) {
          signals.push({
            level: unknownScoreCount ? "warn" : "high",
            badge: unknownScoreCount ? "偏差値の確認待ち" : "安全圏なし",
            leftNode: unknownScoreCount ? "確認済みの枠" : "全枠",
            arrow: "!",
            rightNode: "偏差値差＋3以上の候補なし",
            verdict: unknownScoreCount ? "未確認 " + unknownScoreCount + "枠は判定保留" : "安全校を追加",
            actionZone: "safe", actionText: "安全圏を見る"
          });
        }

        return signals;
      }

      function calcPortfolioStats(pattern) {
        const active = activeEntries(pattern.entries).filter(function (en) { return en.result !== "skip" && EXAM_BY_KEY[en.key]; });
        return {
          totalEntries: active.length,
          uniqueSchools: new Set(active.map(function (en) { return EXAM_BY_KEY[en.key].school.school_id; })).size,
          topCount: active.filter(function (en) { return en.priority <= 2; }).length,
          examDays: new Set(active.map(function (en) { return EXAM_BY_KEY[en.key].exam.date; })).size
        };
      }

      function renderLegacyPanel() {
        const pat = getActivePattern();
        const legacy = pat.entries.filter(function (entry) { return EXAM_BY_KEY[entry.key] && isLegacyExam(EXAM_BY_KEY[entry.key].exam); });
        document.getElementById("legacyPlanPanel").classList.toggle("hidden", legacy.length === 0);
        const resultLabel = { pending: "未入力", pass: "合格", fail: "不合格", skip: "見送り" };
        const blocks = legacy.map(function (entry) {
          const rec = EXAM_BY_KEY[entry.key];
          const choices = (rec.exam.replacement_exam_ids || []).map(function (examId) { return EXAM_BY_KEY[rec.school.school_id + ":" + examId]; })
            .filter(function (candidate) { return candidate && !isLegacyExam(candidate.exam); });
          const chosen = entry.replacement_key && EXAM_BY_KEY[entry.replacement_key];
          const chosenIsInPlan = chosen && pat.entries.some(function (x) { return x.key === entry.replacement_key; });
          const stored = '<b>' + esc(rec.school.name + " / 旧登録 " + rec.exam.label) + '</b>' +
            '<p class="legacy-meta">以前の登録日 ' + esc(fmtShortDate(rec.exam.date) + " " + rec.exam.slot) + '・優先度 ' + entry.priority + '・' + esc(entry.role) + '・合否 ' + esc(resultLabel[entry.result] || entry.result) + '</p>' +
            (entry.memo ? '<p class="legacy-meta">メモ：' + esc(entry.memo) + '</p>' : '');
          if (chosen) return '<details class="legacy-history"><summary>' + esc(rec.school.name) + '：選び直し済みの元記録</summary><div class="legacy-item">' + stored +
            '<p class="legacy-meta">選び直した入試：' + esc(chosen.exam.label + " " + fmtShortDate(chosen.exam.date) + " " + chosen.exam.slot) +
            (chosenIsInPlan ? '' : '（現在の案からは外されています）') + '</p></div></details>';
          const selectId = "legacy-choice-" + entry.key;
          return '<div class="legacy-item">' + stored + '<p class="legacy-meta">' + esc(rec.exam.legacy_reason || "公式の入試枠を選び直してください。") + '</p>' +
            (choices.length ? '<div class="legacy-controls"><select id="' + esc(selectId) + '" aria-label="' + esc(rec.school.name + "の公式入試候補") + '"><option value="">公式の入試枠を選ぶ</option>' +
              choices.map(function (candidate) { return '<option value="' + esc(candidate.key) + '">' + esc(fmtShortDate(candidate.exam.date) + " " + candidate.exam.slot + " " + candidate.exam.label + " / " + (candidate.exam.subjects || "科目要確認")) + '</option>'; }).join("") +
              '</select><button type="button" class="btn-outline" onclick="replaceLegacyEntry(\'' + entry.key + '\', document.getElementById(\'' + selectId + '\').value)">この入試を追加</button></div>' +
              '<p class="legacy-meta">優先度・役割・メモを引き継ぎます。新しい入試の合否は未入力から始め、元の合否は履歴に残します。</p>'
              : '<p class="legacy-meta">この学校の公式枠はまだ確認中です。元記録を保持してお待ちください。</p>') + '</div>';
        });
        document.getElementById("legacyPlanList").innerHTML = blocks.join("");
      }

      window.replaceLegacyEntry = function (oldKey, newKey) {
        const pat = getActivePattern();
        const old = pat.entries.find(function (entry) { return entry.key === oldKey; });
        const source = EXAM_BY_KEY[oldKey], target = EXAM_BY_KEY[newKey];
        if (!old || !source || !isLegacyExam(source.exam) || old.replacement_key || !target || isLegacyExam(target.exam) ||
            source.school.school_id !== target.school.school_id || !(source.exam.replacement_exam_ids || []).includes(target.exam.exam_id)) {
          showToast("この学校の公式入試枠を選択してください。", "err"); return false;
        }
        if (pat.entries.some(function (entry) { return entry.key === newKey; })) {
          showToast("その入試は既にこの案にあります。保存済みの優先度・合否は変更していません。", "err"); return false;
        }
        pushUndo("入試の選び直し");
        pat.entries.push({ key: newKey, priority: old.priority, role: old.role, branchRule: old.branchRule, result: "pending",
          ...(typeof old.memo === "string" ? { memo: old.memo } : {}) });
        old.replacement_key = newKey;
        saveState(); renderAll();
        showToast("公式の入試を追加しました。元の記録は履歴に保存しています。", "info", true);
        return true;
      };

      // ================= INTERACTIVE HANDLERS =================
      window.toggleExamInPattern = function (key, defaultRole) {
        const pat = getActivePattern();
        const rec = EXAM_BY_KEY[key];
        if (!rec || isLegacyExam(rec.exam)) return;
        const idx = pat.entries.findIndex(function (e) { return e.key === key; });

        if (idx !== -1) {
          pushUndo("削除");
          pat.entries.splice(idx, 1);
          saveState();
          renderAll();
          showToast(shortSchoolName(rec.school.name) + " を外しました", "info", true);
        } else {
          pushUndo("追加");
          const myY = toYotsuya(state.myDev, state.moshi);
          const examScore = scoreValue(rec.exam.hensachi_yotsuya80);
          const diff = examScore === null ? null : myY - examScore;
          let role = defaultRole || (diff === null ? "未分類" : null) || (rec.exam.date < scheduleDate("02-01") ? (diff >= 2 ? "お守り" : "前受け") : diff <= -2 ? "挑戦" : diff >= 3 ? "お守り" : "本命");
          pat.entries.push({
            key: key,
            priority: Math.min(8, Math.max(1, activeEntries(pat.entries).length + 1)),
            role: role,
            branchRule: "always",
            result: "pending"
          });
          saveState();
          renderAll();
          showToast(shortSchoolName(rec.school.name) + " を追加", "info", true);
        }
      };

      window.targetSlot = function (dateCode, slotCode, zoneCode) {
        if (zoneCode) {
          state.filters.zones = [zoneCode];
          state.filters.exactDate = null;
          state.filters.exactSlot = null;
        } else {
          const same = state.filters.exactDate === dateCode && state.filters.exactSlot === slotCode;
          state.filters.exactDate = same ? null : dateCode;
          state.filters.exactSlot = same ? null : slotCode;
          if (!same) state.filters.slots = ["AM", "PM"];
          if (dateCode && /^\d{4}-\d{2}-\d{2}$/.test(dateCode) && dateCode >= SCHEDULE_START && dateCode <= SCHEDULE_END && (window.innerWidth < 768 || state.boardDate)) state.boardDate = dateCode;
        }
        state.activeView = "board";
        state.mobileSub = "finder";
        saveState();
        renderAll();
      };

      window.switchActivePattern = function (patId) {
        previewScenario = null;
        state.activePatternId = patId;
        saveState();
        renderAll();
      };

      window.switchMainView = function (viewCode) {
        previewScenario = null;
        state.activeView = viewCode;
        state.mobileSub = viewCode === "board" ? "board" : viewCode;
        saveState();
        renderAll();
      };

      window.updateEntryField = function (key, field, value) {
        const pat = getActivePattern();
        const target = pat.entries.find(function (e) { return e.key === key; });
        if (!target) return;
        target[field] = field === "priority" ? Number(value) : value;
        saveState();
        renderAll();
      };

      window.toggleTodoItem = function (todoId) {
        state.checkedTodos[todoId] = !state.checkedTodos[todoId];
        saveState();
        renderBranchView();
      };

      // Slide-Over School Sheet (Clean Visual Timeline & Cards, Minimal Words!)
      let currentOpenSchoolId = null;
      window.openSchoolDetail = function (schoolId, focusExamId) {
        const s = SCHOOL_BY_ID[schoolId];
        if (!s) return;
        currentOpenSchoolId = schoolId;
        const myY = toYotsuya(state.myDev, state.moshi);
        const pat = getActivePattern();
        const inPatMap = {};
        pat.entries.forEach(function (en) { inPatMap[en.key] = en; });
        const firstCostExam = s.exams.find(function (e) { return !isLegacyExam(e) && e.costs; });
        const firstCost = firstCostExam ? usableCosts(firstCostExam) : null;

        document.getElementById("schoolDrawerHeader").innerHTML =
          '<div class="min-w-0">' +
            '<div class="flex items-center gap-2 text-xs text-[#5E6675]">' +
              '<span class="font-bold text-[#0B3B70]">' + esc(s.prefecture) + '・' + esc(s.funding || "私立") + '・' + esc(s.type) + '</span>' +
              (s.station ? '<span>' + esc(s.station) + '</span>' : '') +
            '</div>' +
            '<h2 class="text-lg text-[#111318] mt-0.5">' + esc(s.name) + '</h2>' +
          '</div>' +
          '<button type="button" onclick="closeSchoolDetail()" class="btn-outline w-8 h-8 inline-flex items-center justify-center text-[#3E4552]" aria-label="閉じる">' +
            '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18M6 6l12 12"/></svg>' +
          '</button>';

        let html = '<div class="grid grid-cols-3 bg-[#F3F5F8] rounded-[5px] p-3 gap-2 text-xs">' +
          '<div><div class="text-[#5E6675] text-[11px]">受験料</div><div class="font-bold text-[#111318] mt-0.5 num">' + (s.fee_discount_note ? esc(s.fee_discount_note) : fmtYen((s.exams.find(function (e) { return !isLegacyExam(e); }) || {}).fee_jpy)) + '</div></div>' +
          '<div><div class="text-[#5E6675] text-[11px]">入学金</div><div class="font-bold text-[#111318] mt-0.5 num">' + (s.funding !== "私立" ? "¥0" : (firstCost && firstCost.entrance_fee_jpy != null ? fmtYen(firstCost.entrance_fee_jpy) : "要項確認")) + '</div></div>' +
          '<div><div class="text-[#5E6675] text-[11px]">初年度合計</div><div class="font-bold text-[#0B3B70] mt-0.5 num">' + (firstCost && firstCost.first_year_total_jpy > 0 ? fmtYen(firstCost.first_year_total_jpy) : "諸費用は要項確認") + '</div></div>' +
        '</div>';

        const source = s.admissions_source;
        if (source) {
          html += '<p class="text-xs text-[#3E4552]"><a href="' + esc(source.url) +
            '" target="_blank" rel="noopener noreferrer" class="font-bold text-[#0B3B70] underline">' +
            esc(source.year) + '年度 公式募集要項</a>　' + esc(source.checked_on) + ' 照合<br>' + esc(source.scope) + '</p>';
        } else {
          html += '<p class="text-xs text-[#5E6675]">募集要項の個別出典は未登録です。出願前に学校の最新情報をご確認ください。</p>';
        }

        if (firstCost && firstCost.defer_note) {
          html += '<div class="px-3 py-2 rounded-[5px] bg-[#F3F5F8] text-[#5E6675] text-xs font-medium">' + esc(firstCost.defer_note) + '</div>';
        }

        html += '<div class="divide-y divide-[#E6EAF0] border border-[#E6EAF0] rounded-[5px]">';
        s.exams.forEach(function (e) {
          if (isLegacyExam(e)) return;
          if (!isExamEligibleForGender(s, e, state.gender) && e.exam_id !== focusExamId && !inPatMap[s.school_id + ":" + e.exam_id]) return;
          const key = s.school_id + ":" + e.exam_id;
          const isFocus = focusExamId && e.exam_id === focusExamId;
          const convDev = scoreText(fromYotsuya(e.hensachi_yotsuya80, state.moshi));
          const z = getZoneInfo(myY, e.hensachi_yotsuya80);
          const added = Boolean(inPatMap[key]);
          const badges = evalCandidateBadges(s, e, pat.entries);

          html += '<div class="p-3.5 space-y-2 ' + (isFocus ? 'bg-[#E8F0FA]/40' : 'bg-white') + '">' +
            '<div class="flex items-center justify-between gap-2">' +
              '<div class="flex items-center gap-2 flex-wrap">' +
                '<span class="px-2 py-0.5 rounded text-xs font-bold num ' + (e.slot === "PM" ? 'bg-[#E6EAF0] text-[#111318]' : 'bg-[#111318] text-white') + '">' +
                  fmtShortDate(e.date) + ' ' + e.slot +
                '</span>' +
                '<span class="font-bold text-sm">' + esc(e.label) + '</span>' +
                '<span class="text-xs text-[#5E6675]">' + esc(e.subjects || "") + '</span>' +
              '</div>' +
              '<button type="button" onclick="toggleExamInPattern(\'' + key + '\'); openSchoolDetail(\'' + s.school_id + '\', \'' + e.exam_id + '\')" class="px-3 py-1.5 rounded-[5px] text-xs font-bold transition shrink-0 ' +
                (added ? 'bg-[#136844] text-white' : 'btn-primary') + '">' +
                (added ? '✓ 選択中' : '＋ 追加') +
              '</button>' +
            '</div>' +

            /* Visual Probability Bar */
            '<div class="flex items-center gap-2.5 text-xs">' +
              '<span class="font-bold num w-16 ' + z.tagCls + ' px-1.5 py-0.5 rounded text-center">' + convDev + '</span>' +
              '<span class="text-[#5E6675]">' + scoreDifference(z) + '</span>' +
            '</div>' +

            '<details class="calendar-review"' + (isFocus ? ' open' : '') + '><summary>日時・会場と確認状況</summary>' + examFactsHtml(e) + '</details>' +

            (badges.length > 0 ? '<div class="flex flex-wrap gap-1.5 text-[11px]">' +
              badges.map(function (b) {
                const cls = b.tone === "err" ? "bg-[#FCEEEB] text-[#C93322]" : b.tone === "warn" ? "bg-[#FBF3E4] text-[#8E5606]" : "bg-[#E8F5EE] text-[#136844]";
                return '<span class="px-2 py-0.5 rounded font-bold ' + cls + '">' + esc(b.text) + '</span>';
              }).join("") +
            '</div>' : '') +
          '</div>';
        });
        html += '</div>';

        if (s.features) {
          html += '<p class="text-xs text-[#5E6675] leading-relaxed m-0">' + esc(s.features) + '</p>';
        }

        document.getElementById("schoolDrawerBody").innerHTML = html;
        document.getElementById("schoolDrawer").classList.remove("hidden");
      };

      window.closeSchoolDetail = function () {
        currentOpenSchoolId = null;
        document.getElementById("schoolDrawer").classList.add("hidden");
      };

      // ================= RENDER SHELL & VISUAL METERS =================
      function renderShell() {
        const pat = getActivePattern();
        const stats = calcPortfolioStats(pat);
        const fees = calcPatternFees(pat.entries);
        const signals = runVisualSignals(pat);
        const highCnt = signals.filter(function (a) { return a.level === "high"; }).length;
        const warnCnt = signals.filter(function (a) { return a.level === "warn"; }).length;

        const undoBtn = document.getElementById("btnUndo");
        undoBtn.classList.toggle("hidden", undoStack.length === 0);
        undoBtn.classList.toggle("inline-flex", undoStack.length > 0);

        document.querySelectorAll(".main-tab").forEach(function (btn) {
          btn.classList.toggle("is-active", btn.getAttribute("data-view") === state.activeView);
        });

        const pip = document.getElementById("navRiskPip");
        if (highCnt > 0) {
          pip.textContent = "!" + highCnt;
          pip.className = "px-1.5 py-0.5 rounded-[3px] text-[11px] font-bold bg-[#C93322] text-white num";
        } else if (warnCnt > 0) {
          pip.textContent = warnCnt;
          pip.className = "px-1.5 py-0.5 rounded-[3px] text-[11px] font-bold bg-[#FBF3E4] text-[#8E5606] num";
        } else {
          pip.textContent = "OK";
          pip.className = "px-1.5 py-0.5 rounded-[3px] text-[11px] font-bold bg-[#E8F5EE] text-[#136844] num";
        }

        document.querySelectorAll(".gender-btn").forEach(function (btn) {
          btn.classList.toggle("is-active", btn.getAttribute("data-gender") === state.gender);
        });
        document.querySelectorAll(".moshi-btn").forEach(function (btn) {
          btn.classList.toggle("is-active", btn.getAttribute("data-moshi") === state.moshi);
        });

        document.getElementById("inputMyDev").value = state.myDev;
        document.getElementById("sliderMyDev").value = state.myDev;

        const yVal = toYotsuya(state.myDev, state.moshi);
        document.getElementById("devControlBox").title =
          "四谷 " + yVal.toFixed(1) + " ≒ 日能研 " + interp1D(yVal, 0, 1).toFixed(1) +
          " / SAPIX " + interp1D(yVal, 0, 2).toFixed(1) + " / 首都 " + interp1D(yVal, 0, 3).toFixed(1);

        // Visual Meter Strip (Graphical Bars Instead of Text Ledger!)
        document.getElementById("visualMeterStrip").innerHTML =
          '<span>第1・2志望 <b>' + stats.topCount + '回</b></span>' +
          '<span>受験日 <b>' + stats.examDays + '日</b></span>' +
          '<div class="px-2.5 py-1 rounded bg-[#F3F5F8] font-bold num text-[#111318]">' +
            stats.totalEntries + '回 <span class="text-[#5E6675] font-normal">/</span> ' + feeTotalText(fees, true) +
          '</div>';

        // Pattern A / B / C Pills
        document.getElementById("patternTabs").innerHTML = state.patterns.map(function (p) {
          const active = p.id === state.activePatternId;
          return '<button type="button" onclick="switchActivePattern(\'' + p.id + '\')" class="seg-btn ' + (active ? 'is-active' : '') + '" title="' + esc(p.name) + '">' +
            esc(p.id) + ' <span class="num opacity-65">' + activeEntries(p.entries).length + '</span>' +
          '</button>';
        }).join("");

        const isMobile = window.innerWidth < 768;
        document.getElementById("viewBoard").classList.toggle("hidden", state.activeView !== "board");
        document.getElementById("viewMatrix").classList.toggle("hidden", state.activeView !== "matrix");
        document.getElementById("viewBranch").classList.toggle("hidden", state.activeView !== "branch");
        document.getElementById("viewCost").classList.toggle("hidden", state.activeView !== "cost");

        if (state.activeView === "board" && isMobile) {
          document.getElementById("boardMainCol").classList.toggle("hidden", state.mobileSub === "finder");
          document.getElementById("boardFinderCol").classList.toggle("hidden", state.mobileSub !== "finder");
        } else {
          document.getElementById("boardMainCol").classList.remove("hidden");
          document.getElementById("boardFinderCol").classList.remove("hidden");
        }

        document.querySelectorAll(".mnav-btn").forEach(function (btn) {
          const code = btn.getAttribute("data-mnav");
          const active = (state.activeView === "board" && state.mobileSub === code) ||
                         (state.activeView !== "board" && state.activeView === code);
          btn.className = "mnav-btn py-2 flex flex-col items-center justify-center gap-0.5 font-bold " +
            (active ? "text-[#0B3B70] bg-[#F8FAFC]" : "text-[#5E6675]");
        });
      }

      // ================= RENDER VIEW 1: VISUAL TIMETABLE CARDS (MINIMAL TEXT, MAX CLARITY!) =================
      function buildVisualExamCard(en, allEntries, showDate) {
        const rec = EXAM_BY_KEY[en.key];
        if (!rec) return "";
        const s = rec.school, e = rec.exam;
        const myY = toYotsuya(state.myDev, state.moshi);
        const conv = scoreText(fromYotsuya(e.hensachi_yotsuya80, state.moshi));
        const z = getZoneInfo(myY, e.hensachi_yotsuya80);
        const postSt = evalPostApplicationStatus(en, allEntries);
        const isFirst = Number(en.priority) === 1;

        const prioOpts = [1, 2, 3, 4, 5, 6, 7, 8].map(function (n) {
          return '<option value="' + n + '"' + (Number(en.priority) === n ? ' selected' : '') + '>#' + n + '</option>';
        }).join("");

        const tooltip = [
          s.name + " " + e.label + " (" + (e.subjects || "4科") + ")",
          "出願締切: " + fmtDateTime(e.application_deadline, e.application_deadline_time, null),
          "合格発表: " + fmtDateTime(e.result_date, null, e.result_datetime),
          "手続締切: " + fmtDateTime(e.enrollment_deadline, e.enrollment_deadline_time, null)
        ].join("\n");

        return '<div data-exam-key="' + esc(en.key) + '" class="group relative bg-[#FFFFFF] border ' + (isFirst ? 'border-[#111318] shadow-sm' : 'border-[#DCE2EC]') + ' rounded-[5px] p-2 space-y-1.5 overflow-hidden min-w-0 hover:border-[#0B3B70] transition ' + (en.result === "skip" ? "opacity-40" : "") + '" title="' + esc(tooltip) + '" onclick="event.stopPropagation()">' +

          /* Row 1: Priority Pill (#1) + School Name + Hover Remove */
          '<div class="flex items-center gap-1.5 min-w-0 pr-4">' +
            '<select aria-label="志望順位" onchange="updateEntryField(\'' + en.key + '\', \'priority\', this.value)" class="prio-pill num shrink-0 ' + (isFirst ? 'bg-[#C93322] text-white' : 'bg-[#EDF0F5] text-[#111318]') + '">' + prioOpts + '</select>' +
            '<button type="button" onclick="openSchoolDetail(\'' + s.school_id + '\', \'' + e.exam_id + '\')" class="font-bold text-[13px] text-[#111318] hover:text-[#0B3B70] text-left truncate leading-tight flex-1">' +
              esc(shortSchoolName(s.name)) +
            '</button>' +
          '</div>' +
          '<button type="button" onclick="toggleExamInPattern(\'' + en.key + '\')" class="card-remove absolute top-1.5 right-1.5 text-[#94A0B2] hover:text-[#C93322] p-0.5 transition" aria-label="' + esc(s.name + ' ' + e.label + ' を外す') + '">' +
            '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18M6 6l12 12"/></svg>' +
          '</button>' +

          /* Row 2: Visual Probability Gauge Bar + Deviation Number */
          '<div class="flex items-center gap-1.5 text-[11px] num">' +
            '<span class="font-bold text-[#111318] w-6">' + conv + '</span>' +
            '<span class="text-[#5E6675]">' + scoreDifference(z) + '</span>' +
          '</div>' +

          /* Row 3: Minimal Visual Micro-Tags (Only high-signal badges, NO 3-line timestamp wall!) */
          '<div class="flex items-center justify-between gap-1 text-[10.5px] text-[#5E6675] num">' +
            '<span class="truncate">' + (showDate ? ('<b class="text-[#0B3B70] mr-1">' + fmtMD(e.date) + e.slot + '</b>') : '') + esc(shortRoundLabel(e.label)) + '</span>' +
            '<div class="flex items-center gap-1 shrink-0">' +
              (e.provisional ? '<b class="text-[#8E5606]">暫定</b>' : '') +
              (postSt.code === "ok" ? '<span class="px-1.5 py-0.2 rounded bg-[#E8F5EE] text-[#136844] font-bold">後出し</span>' : '') +
              (postSt.code === "tight" ? '<span class="px-1.5 py-0.2 rounded bg-[#FBF3E4] text-[#8E5606] font-bold">直前</span>' : '') +
              ((e.full_day_constraint || e.am_restricts_pm) ? '<span class="px-1 py-0.2 rounded bg-[#FCEEEB] text-[#C93322] font-bold">午後拘束注意</span>' : '') +
              (!postSt.code || postSt.code === "pre" ? (!e.pm_assembly_time && !e.am_restricts_pm ? '<span>発' + fmtMD(e.result_date || (e.result_datetime || "").split("T")[0]) + '</span>' : '') : '') +
            '</div>' +
          '</div>' +
          '<div class="exam-card-detail">' + esc(examTimingText(e)) + '</div>' +
        '</div>';
      }

      function renderBoardView() {
        const pat = getActivePattern();
        const entries = activeEntries(pat.entries);

        // 1A. January Compact Cards
        const janEntries = entries.filter(function (en) {
          const rec = EXAM_BY_KEY[en.key];
          return rec && rec.exam.date < scheduleDate("02-01");
        }).sort(function (a, b) {
          return EXAM_BY_KEY[a.key].exam.date.localeCompare(EXAM_BY_KEY[b.key].exam.date);
        });

        document.getElementById("janCountLabel").textContent = janEntries.length ? (janEntries.length + "回") : "";
        const isJanTargeted = state.filters.exactDate === "JAN";
        let janHtml = janEntries.map(function (en) {
          return buildVisualExamCard(en, entries, true);
        }).join("");

        janHtml += '<button type="button" onclick="targetSlot(\'JAN\', null)" class="min-h-[58px] rounded-[5px] border border-dashed ' +
          (isJanTargeted ? 'border-[#0B3B70] bg-[#E8F0FA] text-[#0B3B70]' : 'border-[#C5CEDB] hover:border-[#0B3B70] text-[#5E6675] hover:text-[#0B3B70]') +
          ' flex items-center justify-center gap-1.5 text-xs font-bold transition">' +
          '<span>＋ 1月まで</span>' +
        '</button>';
        document.getElementById("janBoardGrid").innerHTML = janHtml;

        // 1B. February 5-Day Visual Timetable
        const FEB_COLS = (state.boardDate ? [state.boardDate] : [1, 2, 3, 4, 5].map(function (day) { return scheduleDate("02-0" + day); })).map(function (day) {
          return { code: day, d: fmtMD(day), w: WEEKDAYS[new Date(day + "T00:00:00Z").getUTCDay()] };
        });
        document.getElementById("boardDate").value = state.boardDate;
        document.getElementById("boardDateLabel").textContent = state.boardDate ? fmtShortDate(state.boardDate) : "2/1〜2/5";
        document.getElementById("scheduleTable").classList.toggle("schedule-grid-wide", !state.boardDate);
        document.getElementById("scheduleTable").classList.toggle("schedule-grid-single", Boolean(state.boardDate));

        let thead = '<tr class="bg-[#F3F5F8]"><th class="p-2 w-11 text-center text-[11px] font-bold text-[#5E6675]"></th>';
        FEB_COLS.forEach(function (c) {
          thead += '<th class="py-2 px-2.5 text-left">' +
            '<span class="font-bold text-sm text-[#111318] num">' + c.d + '</span>' +
            '<span class="text-xs text-[#5E6675] ml-1">' + c.w + '</span>' +
          '</th>';
        });
        thead += '</tr>';
        document.getElementById("febBoardThead").innerHTML = thead;

        function getCellEntries(colCode, slotCode) {
          return entries.filter(function (en) {
            const rec = EXAM_BY_KEY[en.key];
            if (!rec || rec.exam.slot !== slotCode) return false;
            return rec.exam.date === colCode;
          });
        }

        let tbody = "";

        // AM Row
        tbody += '<tr class="bg-[#FFFFFF]"><td class="p-2 text-center font-bold text-xs text-[#3E4552] bg-[#F8FAFC] num">AM</td>';
        FEB_COLS.forEach(function (col) {
          const cellEntries = getCellEntries(col.code, "AM");
          const isTargeted = state.filters.exactDate === col.code && state.filters.exactSlot === "AM";
          tbody += '<td data-slot-date="' + col.code + '" data-slot-time="AM" onclick="targetSlot(\'' + col.code + '\', \'AM\')" class="p-2 space-y-1.5 cursor-pointer transition ' + (isTargeted ? 'slot-target-active' : 'hover:bg-[#F8FAFC]') + '">';
          cellEntries.forEach(function (en) { tbody += buildVisualExamCard(en, entries, false); });
          if (cellEntries.length === 0 || isTargeted) {
            tbody += '<button type="button" onclick="event.stopPropagation(); targetSlot(\'' + col.code + '\', \'AM\')" class="w-full h-11 rounded-[4px] border border-dashed ' +
              (isTargeted ? 'border-[#0B3B70] bg-white text-[#0B3B70] font-bold' : 'border-[#DCE2EC] hover:border-[#0B3B70] text-[#94A0B2] hover:text-[#0B3B70]') +
              ' flex items-center justify-center text-sm transition" aria-label="午前を追加">＋</button>';
          } else {
            tbody += '<button type="button" onclick="event.stopPropagation(); targetSlot(\'' + col.code + '\', \'AM\')" class="w-full text-center text-[11px] text-[#94A0B2] hover:text-[#0B3B70] leading-none py-0.5" title="同枠に分岐候補を追加">＋</button>';
          }
          tbody += '</td>';
        });
        tbody += '</tr>';

        // Visual Connector Row (ONLY shows visual arrows when AM & PM both exist — ZERO text noise on empty days!)
        const anyDouble = FEB_COLS.some(function (col) {
          return getCellEntries(col.code, "AM").length > 0 && getCellEntries(col.code, "PM").length > 0;
        });
        if (anyDouble) {
          tbody += '<tr class="bg-[#F8FAFC]"><td class="py-1 text-center text-[10px] text-[#94A0B2]">↓</td>';
          FEB_COLS.forEach(function (col) {
            const ams = getCellEntries(col.code, "AM").filter(function (x) { return x.result !== "skip"; });
            const pms = getCellEntries(col.code, "PM").filter(function (x) { return x.result !== "skip"; });
            let pill = "";
            if (ams.length > 0 && pms.length > 0) {
              const amRec = EXAM_BY_KEY[ams[0].key], pmRec = EXAM_BY_KEY[pms[0].key];
              if (amRec && pmRec && amRec.exam.date === pmRec.exam.date) {
                const notice = transferNotice(amRec.exam, pmRec.exam);
                const tone = notice.tone === "err" ? "bg-[#FCEEEB] text-[#C93322]" : "bg-[#FBF3E4] text-[#8E5606]";
                pill = '<span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold ' + tone + '">' + esc(notice.text) + '</span>';
              }
            }
            tbody += '<td class="py-1 px-2 text-center">' + pill + '</td>';
          });
          tbody += '</tr>';
        }

        // PM Row
        tbody += '<tr class="bg-[#FAFBFD]"><td class="p-2 text-center font-bold text-xs text-[#3E4552] bg-[#F8FAFC] num">PM</td>';
        FEB_COLS.forEach(function (col) {
          const cellEntries = getCellEntries(col.code, "PM");
          const isTargeted = state.filters.exactDate === col.code && state.filters.exactSlot === "PM";
          tbody += '<td data-slot-date="' + col.code + '" data-slot-time="PM" onclick="targetSlot(\'' + col.code + '\', \'PM\')" class="p-2 space-y-1.5 cursor-pointer transition ' + (isTargeted ? 'slot-target-active' : 'hover:bg-[#F1F4F9]') + '">';
          cellEntries.forEach(function (en) { tbody += buildVisualExamCard(en, entries, false); });
          if (cellEntries.length === 0 || isTargeted) {
            tbody += '<button type="button" onclick="event.stopPropagation(); targetSlot(\'' + col.code + '\', \'PM\')" class="w-full h-11 rounded-[4px] border border-dashed ' +
              (isTargeted ? 'border-[#0B3B70] bg-white text-[#0B3B70] font-bold' : 'border-[#DCE2EC] hover:border-[#0B3B70] text-[#94A0B2] hover:text-[#0B3B70]') +
              ' flex items-center justify-center text-sm transition" aria-label="午後を追加">＋</button>';
          } else {
            tbody += '<button type="button" onclick="event.stopPropagation(); targetSlot(\'' + col.code + '\', \'PM\')" class="w-full text-center text-[11px] text-[#94A0B2] hover:text-[#0B3B70] leading-none py-0.5" title="同枠に分岐候補を追加">＋</button>';
          }
          tbody += '</td>';
        });
        tbody += '</tr>';
        document.getElementById("febBoardTbody").innerHTML = tbody;
        const laterEntries = entries.filter(function (en) { return EXAM_BY_KEY[en.key] && EXAM_BY_KEY[en.key].exam.date >= scheduleDate("02-06"); }).sort(function (a, b) { return EXAM_BY_KEY[a.key].exam.date.localeCompare(EXAM_BY_KEY[b.key].exam.date); });
        document.getElementById("laterBoardWrap").classList.toggle("hidden", Boolean(state.boardDate) || laterEntries.length === 0);
        document.getElementById("laterBoardGrid").innerHTML = laterEntries.map(function (en) { return buildVisualExamCard(en, entries, true); }).join("");
        renderCalendarPanel();

        // 1C. Diagrammatic Flow Signals (Visual Node -> Arrow -> Node Chips, ZERO Sentences!)
        const signals = runVisualSignals(pat);
        const hiCnt = signals.filter(function (x) { return x.level === "high"; }).length;
        const summaryEl = document.getElementById("diagSummaryTag");
        if (hiCnt > 0) {
          summaryEl.textContent = "要調整 " + hiCnt + "件";
          summaryEl.className = "text-xs font-bold text-[#C93322] num";
        } else if (signals.some(function (signal) { return signal.level === "warn"; })) {
          summaryEl.textContent = "要確認あり";
          summaryEl.className = "text-xs font-bold text-[#8E5606]";
        } else {
          summaryEl.textContent = "検出した競合なし";
          summaryEl.className = "text-xs font-bold text-[#136844] num";
        }

        if (signals.length === 0) {
          document.getElementById("diagnosisList").innerHTML =
            '<div class="col-span-2 py-2 text-xs text-[#136844] font-bold flex items-center gap-2">' +
              '<span class="dot dot-safe"></span><span>登録情報から検出した競合なし</span>' +
            '</div>';
        } else {
          const stMap = {
            high: { bg: "bg-[#FCEEEB]", pill: "bg-[#C93322] text-white", text: "text-[#C93322]" },
            warn: { bg: "bg-[#FBF3E4]", pill: "bg-[#8E5606] text-white", text: "text-[#8E5606]" },
            good: { bg: "bg-[#E8F5EE]", pill: "bg-[#136844] text-white", text: "text-[#136844]" },
            info: { bg: "bg-[#F3F5F8]", pill: "bg-[#5E6675] text-white", text: "text-[#3E4552]" }
          };
          document.getElementById("diagnosisList").innerHTML = signals.map(function (sg) {
            const st = stMap[sg.level] || stMap.info;
            let act = "";
            if (sg.actionDate) {
              act = '<button type="button" onclick="targetSlot(\'' + sg.actionDate + '\', \'' + sg.actionSlot + '\')" class="px-2 py-0.5 rounded bg-white text-[#0B3B70] font-bold text-[11px] shrink-0">' + esc(sg.actionText) + '</button>';
            } else if (sg.actionZone) {
              act = '<button type="button" onclick="targetSlot(null, null, \'' + sg.actionZone + '\')" class="px-2 py-0.5 rounded bg-white text-[#0B3B70] font-bold text-[11px] shrink-0">' + esc(sg.actionText) + '</button>';
            }
            return '<div class="px-3 py-2 rounded-[5px] ' + st.bg + ' flex items-center justify-between gap-2 text-xs num">' +
              '<div class="flex items-center gap-1.5 flex-wrap min-w-0">' +
                '<span class="px-1.5 py-0.5 rounded text-[10.5px] font-bold ' + st.pill + '">' + esc(sg.badge) + '</span>' +
                '<span class="font-bold text-[#111318] truncate">' + esc(sg.leftNode) + '</span>' +
                '<span class="font-bold ' + st.text + '">' + esc(sg.arrow) + '</span>' +
                '<span class="font-bold text-[#111318] truncate">' + esc(sg.rightNode) + '</span>' +
              '</div>' +
              '<div class="flex items-center gap-1.5 shrink-0">' +
                '<span class="font-bold text-[11px] ' + st.text + '">' + esc(sg.verdict) + '</span>' +
                act +
              '</div>' +
            '</div>';
          }).join("");
        }
      }

      // ================= RENDER CANDIDATE FINDER (VISUAL BARS, NO SENTENCE CLUTTER) =================
      let finderLimit = 80;
      function renderCandidateFinder() {
        const records = getFilteredExamRecords(false);
        const uniq = new Set(records.map(function (r) { return r.school.school_id; })).size;
        document.getElementById("finderCountBadge").textContent = uniq + "校";

        document.querySelectorAll(".pref-pill").forEach(function (btn) {
          btn.classList.toggle("is-active", state.filters.prefs.indexOf(btn.getAttribute("data-pref")) !== -1);
        });
        document.querySelectorAll(".slot-pill").forEach(function (btn) {
          btn.classList.toggle("is-active", !state.filters.exactSlot && state.filters.slots.indexOf(btn.getAttribute("data-slotf")) !== -1);
        });
        document.querySelectorAll(".zone-pill").forEach(function (btn) {
          btn.classList.toggle("is-active", state.filters.zones.indexOf(btn.getAttribute("data-zonef")) !== -1);
        });
        document.querySelectorAll(".tag-pill").forEach(function (btn) {
          btn.classList.toggle("is-active", state.filters.tags.indexOf(btn.getAttribute("data-tagf")) !== -1);
        });
        document.getElementById("btnClearSearch").classList.toggle("hidden", !state.filters.q);

        const clearSlotBtn = document.getElementById("btnClearSlotTarget");
        if (state.filters.exactDate) {
          clearSlotBtn.classList.remove("hidden");
          const dLabel = state.filters.exactDate === "JAN" ? "1月までの入試" :
                         state.filters.exactDate === scheduleDate("02-05+") ? "2/5〜" : fmtShortDate(state.filters.exactDate);
          const sLabel = state.filters.exactSlot ? (" " + state.filters.exactSlot) : "";
          document.getElementById("finderTitle").textContent = dLabel + sLabel;
        } else {
          clearSlotBtn.classList.add("hidden");
          document.getElementById("finderTitle").textContent = "学校検索";
        }

        const myY = toYotsuya(state.myDev, state.moshi);
        const pat = getActivePattern();
        const inPat = new Set(pat.entries.map(function (e) { return e.key; }));

        const schoolGroups = {}, order = [];
        records.forEach(function (r) {
          const sid = r.school.school_id;
          if (!schoolGroups[sid]) {
            schoolGroups[sid] = { school: r.school, exams: [] };
            order.push(schoolGroups[sid]);
          }
          schoolGroups[sid].exams.push(r);
        });

        const sortMode = state.listSort || "fit";
        order.sort(function (a, b) {
          const ay = scoreValue(a.exams[0].exam.hensachi_yotsuya80), by = scoreValue(b.exams[0].exam.hensachi_yotsuya80);
          const unknownOrder = ay === null && by !== null ? 1 : by === null && ay !== null ? -1 : 0;
          if (sortMode === "dev_desc") return unknownOrder || by - ay;
          if (sortMode === "date_asc") return a.exams[0].exam.date.localeCompare(b.exams[0].exam.date) || unknownOrder || (by - ay);
          if (sortMode === "cost_asc") {
            const av = usableCosts(a.exams[0].exam).first_year_total_jpy, bv = usableCosts(b.exams[0].exam).first_year_total_jpy;
            const ac = typeof av === "number" && Number.isFinite(av) ? av : Infinity;
            const bc = typeof bv === "number" && Number.isFinite(bv) ? bv : Infinity;
            return ac === bc ? 0 : ac - bc;
          }
          return unknownOrder || Math.abs(myY - ay) - Math.abs(myY - by);
        });

        const shown = order.slice(0, finderLimit);
        let html = "";
        shown.forEach(function (grp) {
          const s = grp.school;
          const shortStation = (s.station || "").split("・")[0].replace(/徒歩.*/, "");
          html += '<div class="py-2.5 px-1 space-y-1.5">' +
            '<div class="flex items-center justify-between gap-2">' +
              '<button type="button" onclick="openSchoolDetail(\'' + s.school_id + '\')" class="font-bold text-sm text-[#111318] hover:text-[#0B3B70] text-left truncate">' + esc(s.name) + '</button>' +
              '<span class="text-[11px] text-[#5E6675] shrink-0">' + esc(s.prefecture) + (shortStation ? '・' + esc(shortStation) : '') + '</span>' +
            '</div>' +
            '<div class="space-y-1">';

          grp.exams.forEach(function (r) {
            const e = r.exam;
            const z = getZoneInfo(myY, e.hensachi_yotsuya80);
            const conv = scoreText(fromYotsuya(e.hensachi_yotsuya80, state.moshi));
            const added = inPat.has(r.key);
            const badges = evalCandidateBadges(s, e, pat.entries);

            html += '<div class="flex items-center justify-between gap-2 px-2 py-1.5 rounded-[4px] bg-[#F8FAFC] hover:bg-[#EDF2F8] transition text-xs">' +
              '<div class="flex items-center gap-1.5 min-w-0 flex-wrap">' +
                '<span class="font-bold num text-[#111318] whitespace-nowrap">' + fmtMD(e.date) + ' ' + e.slot + '</span>' +
                '<span class="text-[#5E6675] truncate max-w-[92px]">' + esc(shortRoundLabel(e.label)) + '</span>' +
                badges.map(function (b) {
                  const cls = b.tone === "err" ? "bg-[#FCEEEB] text-[#C93322]" : b.tone === "warn" ? "bg-[#FBF3E4] text-[#8E5606]" : "bg-[#E8F5EE] text-[#136844]";
                  return '<span class="px-1.5 py-0.2 rounded text-[10.5px] font-bold ' + cls + '">' + esc(b.text) + '</span>';
                }).join("") +
              '</div>' +
              '<div class="flex items-center gap-2 shrink-0">' +
                '<span class="font-bold num" title="' + scoreDifference(z) + '">' + conv + '</span>' +
                '<button type="button" onclick="toggleExamInPattern(\'' + r.key + '\')" class="w-7 h-6 rounded-[4px] text-xs font-bold flex items-center justify-center transition ' +
                  (added ? 'bg-[#136844] text-white' : 'btn-primary') + '" aria-label="追加・解除">' +
                  (added ? '✓' : '＋') +
                '</button>' +
              '</div>' +
            '</div>';
          });
          html += '</div></div>';
        });

        if (shown.length < order.length) {
          html += '<button type="button" data-show-more class="btn-outline mt-2 w-full py-2 text-xs font-bold">' +
            order.length + '校中' + shown.length + '校を表示・さらに' + Math.min(80, order.length - shown.length) + '校を表示</button>';
        }
        document.getElementById("finderList").innerHTML = html ||
          '<div class="py-10 text-center text-xs text-[#5E6675]"><button type="button" onclick="resetAllFilters()" class="btn-outline px-3 py-1.5">条件リセット</button></div>';
      }

      window.resetAllFilters = function () {
        state.filters = createDefaultState().filters;
        const searchEl = document.getElementById("inputSearch");
        if (searchEl) searchEl.value = "";
        saveState();
        renderAll();
      };

      // ================= VIEW 2: PANORAMA MATRIX =================
      const MATRIX_COLS = [
        { id: "jan1", label: "〜1/19", match: function (e) { return e.date < scheduleDate("01-20"); } },
        { id: "jan2", label: "1/20〜31", match: function (e) { return e.date >= scheduleDate("01-20") && e.date < scheduleDate("02-01"); } },
        { id: "0201_AM", label: "2/1 AM", match: function (e) { return e.date === scheduleDate("02-01") && e.slot === "AM"; } },
        { id: "0201_PM", label: "2/1 PM", pm: true, match: function (e) { return e.date === scheduleDate("02-01") && e.slot === "PM"; } },
        { id: "0202_AM", label: "2/2 AM", match: function (e) { return e.date === scheduleDate("02-02") && e.slot === "AM"; } },
        { id: "0202_PM", label: "2/2 PM", pm: true, match: function (e) { return e.date === scheduleDate("02-02") && e.slot === "PM"; } },
        { id: "0203_AM", label: "2/3 AM", match: function (e) { return e.date === scheduleDate("02-03") && e.slot === "AM"; } },
        { id: "0203_PM", label: "2/3 PM", pm: true, match: function (e) { return e.date === scheduleDate("02-03") && e.slot === "PM"; } },
        { id: "0204_AM", label: "2/4 AM", match: function (e) { return e.date === scheduleDate("02-04") && e.slot === "AM"; } },
        { id: "0204_PM", label: "2/4 PM", pm: true, match: function (e) { return e.date === scheduleDate("02-04") && e.slot === "PM"; } },
        { id: "0205_AM", label: "2/5 AM", match: function (e) { return e.date === scheduleDate("02-05") && e.slot === "AM"; } },
        { id: "0205_PM", label: "2/5 PM", pm: true, match: function (e) { return e.date === scheduleDate("02-05") && e.slot === "PM"; } },
        { id: "0206_PLUS", label: "2/6〜", match: function (e) { return e.date >= scheduleDate("02-06"); } }
      ];
      const MATRIX_BAND_STARTS = [68, 64, 60, 56, 52, 47, 41, -Infinity];

      function renderMatrixView() {
        const date = document.getElementById("matrixDate").value;
        const radius = document.getElementById("matrixDeviationRange").value;
        const columns = date ? ["AM", "PM"].map(function (slot) {
          return { label: fmtMD(date) + (slot === "AM" ? " 午前" : " 午後"), pm: slot === "PM", match: function (e) { return e.slot === slot; } };
        }) : MATRIX_COLS;
        const records = getFilteredExamRecords(true).filter(function (r) {
          return (!date || r.exam.date === date) &&
            (!radius || (fromYotsuya(r.exam.hensachi_yotsuya80, state.moshi) !== null && Math.abs(fromYotsuya(r.exam.hensachi_yotsuya80, state.moshi) - state.myDev) <= Number(radius)));
        });
        const uniq = new Set(records.map(function (r) { return r.school.school_id; })).size;
        document.getElementById("matrixCountBadge").textContent = uniq + "校・" + records.length + "入試回";
        const table = document.getElementById("matrixTable");
        table.classList.toggle("min-w-[1220px]", !date);
        table.classList.toggle("table-fixed", Boolean(date));

        const f = state.filters;
        const active = [f.q && "学校検索「" + f.q + "」", f.prefs.length < 4 && "都県", f.slots.length < 2 && "午前午後",
          f.zones.length && "難度", f.tags.length && "入試条件"].filter(Boolean);
        const clear = document.getElementById("matrixClearFinderFilters");
        clear.classList.toggle("hidden", !active.length);
        clear.textContent = active.join("・") + " の絞り込みを解除";

        const myY = toYotsuya(state.myDev, state.moshi);
        const pat = getActivePattern();
        const inPat = new Set(pat.entries.map(function (e) { return e.key; }));

        let thead = '<tr><th class="sticky left-0 z-20 bg-[#E6EAF0] p-2 text-left font-bold w-16 border-b border-r border-[#D5DCE6] num">' + esc(MOSHI_META[state.moshi].label) + '</th>';
        columns.forEach(function (c) {
          thead += '<th class="p-2 text-left border-b border-r border-[#D5DCE6] font-bold num ' + (c.pm ? 'bg-[#EDF2F7]' : 'bg-[#E6EAF0]') + '">' + esc(c.label) + '</th>';
        });
        thead += '</tr>';
        document.getElementById("matrixThead").innerHTML = thead;

        let tbody = "";
        const starts = MATRIX_BAND_STARTS.map(function (start) {
          return Number.isFinite(start) ? fromYotsuya(start, state.moshi) : start;
        });
        starts.push(null); // Unknown scores have their own row, not a numerical band.
        starts.forEach(function (min, i) {
          const unknownBand = min === null;
          const upper = i === 0 ? Infinity : starts[i - 1];
          const dispRange = unknownBand ? "偏差値未確認" : i === 0 ? min + "以上" : !Number.isFinite(min) ? upper + "未満" : min + "以上 " + upper + "未満";
          const bandRows = records.filter(function (r) {
            const dev = fromYotsuya(r.exam.hensachi_yotsuya80, state.moshi);
            return unknownBand ? dev === null : dev !== null && dev >= min && dev < upper;
          });
          if (!bandRows.length) return;

          const isMyBand = !unknownBand && state.myDev >= min && state.myDev < upper;
          tbody += '<tr class="border-b border-[#E6EAF0] ' + (isMyBand ? 'bg-[#E8F0FA]/35' : 'bg-white') + '">' +
            '<td class="sticky left-0 z-10 p-2 font-bold text-xs num border-r border-[#D5DCE6] align-top ' + (isMyBand ? 'bg-[#0B3B70] text-white' : 'bg-[#F8FAFC] text-[#111318]') + '">' + dispRange + '</td>';

          columns.forEach(function (col) {
            const cellItems = bandRows.filter(function (r) { return col.match(r.exam); });
            cellItems.sort(function (a, b2) { return b2.exam.hensachi_yotsuya80 - a.exam.hensachi_yotsuya80; });
            tbody += '<td class="p-1.5 border-r border-[#E6EAF0] align-top ' + (col.pm ? 'bg-[#FAFBFD]' : '') + '"><div class="flex flex-wrap gap-1">';
            cellItems.forEach(function (r) {
              const z = getZoneInfo(myY, r.exam.hensachi_yotsuya80);
              const conv = scoreText(fromYotsuya(r.exam.hensachi_yotsuya80, state.moshi));
              const added = inPat.has(r.key);
              const exact = fmtMD(r.exam.date) + " " + r.exam.slot;
              const roundLabel = (!date && (col.id === "jan1" || col.id === "jan2" || col.id === "0206_PLUS") ? exact + " " : "") + r.exam.label;
              const description = r.school.name + " " + exact + " " + r.exam.label;
              tbody += '<span class="max-w-full inline-flex items-stretch rounded-[4px] border text-[11px] leading-tight transition ' +
                (added ? 'bg-[#0B3B70] text-white border-[#0B3B70] font-bold' : 'bg-white text-[#111318] border-[#DCE2EC] hover:border-[#0B3B70]') + '">' +
                '<button type="button" onclick="toggleExamInPattern(\'' + r.key + '\')" aria-pressed="' + added + '" aria-label="' + esc(description + (added ? " を外す" : " を追加")) + '" class="px-1.5 py-1 border-r ' +
                  (added ? 'border-white/25 text-white' : 'border-[#EDF0F5] text-[#5E6675] hover:text-[#0B3B70]') + '">' + (added ? '✓' : '＋') + '</button>' +
                '<button type="button" title="' + esc(description) + '" onclick="openSchoolDetail(\'' + r.school.school_id + '\', \'' + r.exam.exam_id + '\')" class="min-w-0 px-1.5 py-1 inline-flex flex-wrap items-center gap-1">' +
                  (!added ? '<span class="dot ' + z.dotCls + '"></span>' : '') +
                  '<span class="text-left break-words">' + esc(shortSchoolName(r.school.name)) +
                    '<span class="block text-[10px]">' + esc(roundLabel) + '</span></span>' +
                  '<span class="num opacity-70">' + conv + '</span>' +
                '</button>' +
              '</span>';
            });
            tbody += '</div></td>';
          });
          tbody += '</tr>';
        });
        document.getElementById("matrixTbody").innerHTML = tbody ||
          '<tr><td colspan="' + (columns.length + 1) + '" class="p-4 text-center">この条件の入試回はありません</td></tr>';
      }

      // ================= VIEW 3: VISUAL SWIMLANE GANTT CHART & PASS/FAIL TOGGLES =================
      function previewEntry(en, scenario) {
        const rec = EXAM_BY_KEY[en.key];
        if (!scenario || !rec) return en;
        const jan = rec.exam.date < scheduleDate("02-01");
        const firstMorning = rec.exam.date === scheduleDate("02-01") && rec.exam.slot === "AM";
        let result = "pending";
        if (scenario === "win_main" && (jan || en.priority === 1 || firstMorning)) result = "pass";
        if (scenario === "retry_feb2") result = jan ? "pass" : firstMorning ? "fail" : "pending";
        if (scenario === "safe_mode" && jan) result = "fail";
        return Object.assign({}, en, { result: result });
      }

      function renderBranchView() {
        const pat = getActivePattern();
        document.querySelectorAll(".scen-btn").forEach(function (btn) {
          const selected = btn.getAttribute("data-scen") === (previewScenario || "reset");
          btn.setAttribute("aria-pressed", String(selected));
        });
        document.getElementById("scenarioStatus").textContent = previewScenario
          ? "仮の合否を表示中。「登録した合否」で実際の記録に戻れます。"
          : "登録した合否を表示中。各回の合否を変更できます。";
        const entries = activeEntries(pat.entries).map(function (en) { return previewEntry(en, previewScenario); }).filter(function (e) { return EXAM_BY_KEY[e.key]; }).sort(function (a, b) {
          const ea = EXAM_BY_KEY[a.key].exam, eb = EXAM_BY_KEY[b.key].exam;
          return ea.date.localeCompare(eb.date) || (ea.slot === "AM" ? -1 : 1);
        });

        const bannerEl = document.getElementById("branchSummaryBanner");
        if (entries.length === 0) {
          bannerEl.className = "px-3 py-2 rounded bg-[#F3F5F8] text-xs text-[#5E6675]";
          bannerEl.textContent = "受験校を追加するとガントチャートが生成されます";
          document.getElementById("ganttContainer").innerHTML = "";
          document.getElementById("actionTimeline").innerHTML = "";
          return;
        }

        // Non-linear visual timeline axis mapping Jan 6 -> Feb 12 onto 0%..100% (Feb 1-6 expanded for high resolution!)
        function dateToPct(isoDate, timeStr, fullIsoDt) {
          let dStr = isoDate;
          if (fullIsoDt && fullIsoDt.indexOf("T") !== -1) dStr = fullIsoDt.split("T")[0];
          if (!dStr) return null;
          const tMin = toEpochMinutes(dStr, timeStr || "12:00", fullIsoDt, false);
          const jan05 = toEpochMinutes(scheduleDate("01-05"), "00:00", null, false);
          const jan31 = toEpochMinutes(scheduleDate("01-31"), "12:00", null, false);
          const feb06 = toEpochMinutes(scheduleDate("02-06"), "23:59", null, false);
          const feb12 = toEpochMinutes(scheduleDate("02-12"), "18:00", null, false);
          if (tMin <= jan31) {
            return Math.max(2, Math.min(26, ((tMin - jan05) / (jan31 - jan05)) * 26));
          } else if (tMin <= feb06) {
            return 26 + ((tMin - jan31) / (feb06 - jan31)) * 56; // 26% .. 82% = Feb 1..6!
          }
          return Math.min(98, 82 + ((tMin - feb06) / (feb12 - feb06)) * 16);
        }

        // Find 1st-choice announcement X position for vertical reference line!
        const topEntry = entries.find(function (e) { return Number(e.priority) === 1; }) || entries[0];
        const topRec = EXAM_BY_KEY[topEntry.key];
        const topResPct = dateToPct(topRec.exam.result_date, "14:00", topRec.exam.result_datetime);
        const topResultExact = topRec.exam.result_datetime && verifiedExamField(topRec.exam, "result_datetime")
          ? toEpochMinutes(null, null, topRec.exam.result_datetime, null) : null;

        const passed = entries.filter(function (e) { return e.result === "pass"; });
        const bestPassedPrio = passed.length ? Math.min.apply(null, passed.map(function (e) { return e.priority; })) : 99;
        const bestPassedRec = passed.length ? EXAM_BY_KEY[passed.find(function (e) { return e.priority === bestPassedPrio; }).key] : null;

        let saveYen = 0;
        entries.forEach(function (en) {
          if (en.result === "pending" && en.priority > bestPassedPrio) {
            const pst = evalPostApplicationStatus(en, entries);
            if (pst.code === "ok" || pst.code === "tight") saveYen += EXAM_BY_KEY[en.key].exam.fee_jpy;
          }
        });

        if (bestPassedRec) {
          bannerEl.className = "px-3 py-2 rounded bg-[#E8F5EE] text-[#136844] text-xs font-bold flex items-center justify-between";
          bannerEl.innerHTML = '<span>合格確保: ' + esc(bestPassedRec.school.name) + ' (#' + bestPassedPrio + ')</span>' +
            (saveYen > 0 ? '<span class="num">後出し見送りで −' + fmtYen(saveYen) + ' 節約可</span>' : '');
        } else {
          bannerEl.className = "hidden";
        }

        // Build Visual Gantt Table
        const ticks = [
          { label: "1月前半", pct: 8 },
          { label: "1月後半", pct: 20 },
          { label: "2/1", pct: 31 },
          { label: "2/2", pct: 40 },
          { label: "2/3", pct: 49 },
          { label: "2/4", pct: 58 },
          { label: "2/5", pct: 67 },
          { label: "2/6", pct: 76 },
          { label: "2/8〜10", pct: 90 }
        ];

        let gHtml = '<div class="min-w-[820px]">' +
          /* Axis Header */
          '<div class="grid grid-cols-12 items-center pb-1.5 border-b border-[#D5DCE6] text-[11px] text-[#5E6675] font-bold num">' +
            '<div class="col-span-3">学校・志望順位</div>' +
            '<div class="col-span-7 relative h-5">' +
              ticks.map(function (t) {
                return '<span class="absolute -translate-x-1/2" style="left:' + t.pct + '%">' + t.label + '</span>';
              }).join("") +
            '</div>' +
            '<div class="col-span-2 text-right">合否シミュレーション</div>' +
          '</div>';

        entries.forEach(function (en) {
          const rec = EXAM_BY_KEY[en.key];
          const s = rec.school, e = rec.exam, c = usableCosts(e);
          const appPct = dateToPct(e.application_deadline, e.application_deadline_time || "15:00", null);
          const exmPct = dateToPct(e.date, e.slot === "PM" ? "15:00" : "09:00", null);
          const resPct = dateToPct(e.result_date, "12:00", e.result_datetime);
          const enrPct = dateToPct(e.enrollment_deadline, e.enrollment_deadline_time || "16:00", c.defer_until);

          const suggestSkip = en.result === "pending" && en.priority > bestPassedPrio;
          const enrollmentExact = c.defer_until
            ? toEpochMinutes(null, null, c.defer_until, null)
            : e.enrollment_deadline && e.enrollment_deadline_time && verifiedExamField(e, "enrollment_deadline") && verifiedExamField(e, "enrollment_deadline_time")
              ? toEpochMinutes(e.enrollment_deadline, e.enrollment_deadline_time, null, null) : null;
          const graceKnown = topResultExact !== null && enrollmentExact !== null;
          const graceSafe = graceKnown && enrollmentExact >= topResultExact;
          const barColor = Number(en.priority) === 1 ? "bg-[#0B3B70]" : !graceKnown ? "bg-[#5E6675]" : graceSafe ? "bg-[#136844]" : "bg-[#C93322]";

          const stateBtns = [
            { code: "pending", lbl: "未", cls: "bg-[#111318] text-white" },
            { code: "pass",    lbl: "合", cls: "bg-[#136844] text-white" },
            { code: "fail",    lbl: "否", cls: "bg-[#C93322] text-white" },
            { code: "skip",    lbl: "休", cls: "bg-[#5E6675] text-white" }
          ].map(function (b) {
            const on = en.result === b.code;
            return '<button type="button" ' + (previewScenario ? 'disabled ' : '') + 'onclick="updateEntryField(\'' + en.key + '\', \'result\', \'' + b.code + '\')" class="w-6 h-6 rounded text-[11px] font-bold transition ' +
              (on ? b.cls : 'bg-[#F3F5F8] text-[#5E6675] hover:bg-[#DCE2EC]') + '">' + b.lbl + '</button>';
          }).join("");

          gHtml += '<div class="grid grid-cols-12 items-center py-2.5 border-b border-[#EDF0F5] text-xs ' + (en.result === "skip" || suggestSkip ? 'opacity-45' : '') + '">' +
            '<div class="col-span-3 pr-2 flex items-center gap-1.5 min-w-0">' +
              '<span class="px-1.5 py-0.5 rounded text-[10.5px] font-bold num ' + (en.priority === 1 ? 'bg-[#C93322] text-white' : 'bg-[#EDF0F5] text-[#111318]') + '">#' + en.priority + '</span>' +
              '<button type="button" onclick="openSchoolDetail(\'' + s.school_id + '\', \'' + e.exam_id + '\')" class="font-bold text-[#111318] hover:text-[#0B3B70] truncate text-left">' + esc(shortSchoolName(s.name)) + '</button>' +
              '<span class="text-[11px] text-[#5E6675] num shrink-0">' + fmtMD(e.date) + e.slot + '</span>' +
            '</div>' +

            /* Swimlane Bar Track */
            '<div class="col-span-7 relative h-7 bg-[#F8FAFC] rounded">' +
              /* Vertical Red Reference Line for #1 Choice Announcement */
              (topResPct !== null ? '<div class="absolute top-0 bottom-0 w-0.5 bg-[#C93322]/60 z-10" style="left:' + topResPct + '%" title="第1志望 合格発表"></div>' : '') +
              /* Span line from Exam -> Result -> Enrollment Deadline */
              (exmPct !== null && enrPct !== null && enrPct > exmPct
                ? '<div class="absolute top-1/2 -translate-y-1/2 h-1.5 rounded-full opacity-75 ' + barColor + '" style="left:' + exmPct + '%;width:' + Math.max(2, enrPct - exmPct) + '%" title="試験〜手続締切"></div>'
                : '') +
              /* Node 1: Application Cutoff */
              (appPct !== null ? '<div class="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-2 h-2 rounded-full bg-[#5E6675]" style="left:' + appPct + '%" title="出願締切 ' + esc(fmtCompactDT(e.application_deadline, e.application_deadline_time, null)) + '"></div>' : '') +
              /* Node 2: Exam Day */
              (exmPct !== null ? '<div class="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-2.5 h-2.5 rounded-sm bg-[#0B3B70] ring-2 ring-white" style="left:' + exmPct + '%" title="試験 ' + fmtShortDate(e.date) + ' ' + e.slot + '"></div>' : '') +
              /* Node 3: Result Announcement */
              (resPct !== null ? '<div class="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-2.5 h-2.5 rounded-full bg-[#8E5606] ring-2 ring-white" style="left:' + resPct + '%" title="発表 ' + esc(fmtCompactDT(e.result_date, null, e.result_datetime)) + '"></div>' : '') +
              /* Node 4: Final Enrollment / Deferment Cutoff */
              (enrPct !== null ? '<div class="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 px-1 py-0.2 rounded text-[9.5px] font-bold text-white num ' + barColor + '" style="left:' + enrPct + '%">' + fmtMD((c.defer_until || "").split("T")[0] || e.enrollment_deadline) + '</div>' : '') +
            '</div>' +

            '<div class="col-span-2 flex items-center justify-end gap-1">' + stateBtns + '</div>' +
          '</div>';
        });
        gHtml += '</div>';
        document.getElementById("ganttContainer").innerHTML = gHtml;

        // Compact 2-Column Chronological Action Checklist
        const events = [];
        entries.forEach(function (en) {
          if (en.result === "skip") return;
          const rec = EXAM_BY_KEY[en.key];
          const s = rec.school, e = rec.exam, c = usableCosts(e);
          if (e.application_deadline) {
            events.push({ id: "app_" + en.key, sortMin: toEpochMinutes(e.application_deadline, e.application_deadline_time || "15:00", null, false), dt: fmtCompactDT(e.application_deadline, e.application_deadline_time, null), tag: "願", cls: "bg-[#E6EAF0] text-[#3E4552]", label: shortSchoolName(s.name) + " " + shortRoundLabel(e.label) });
          }
          events.push({ id: "exm_" + en.key, sortMin: toEpochMinutes(e.date, e.slot === "PM" ? "14:30" : "08:30", null, false), dt: fmtMD(e.date) + " " + e.slot, tag: "試", cls: "bg-[#0B3B70] text-white", label: shortSchoolName(s.name) + " " + shortRoundLabel(e.label) });
          otherStageDates(e).forEach(function (stage) {
            if (en.result === "fail" && stage.date > e.date) return;
            events.push({ id: "stage_" + stage.date + "_" + en.key, sortMin: toEpochMinutes(stage.date, null, null, false),
              dt: fmtMD(stage.date) + " 時刻要確認", tag: "試", cls: "bg-[#0B3B70] text-white",
              label: shortSchoolName(s.name) + " " + stage.label + (stage.date > e.date ? "（通過時）" : "") });
          });
          if (e.result_date || e.result_datetime) {
            events.push({ id: "res_" + en.key, sortMin: toEpochMinutes(e.result_date, "12:00", e.result_datetime, false), dt: fmtCompactDT(e.result_date, null, e.result_datetime), tag: "発", cls: "bg-[#FBF3E4] text-[#8E5606]", label: shortSchoolName(s.name) });
          }
          if ((e.enrollment_deadline || c.defer_until) && en.result !== "fail") {
            events.push({ id: "enr_" + en.key, sortMin: toEpochMinutes(e.enrollment_deadline, e.enrollment_deadline_time || "15:00", null, false), dt: fmtCompactDT(e.enrollment_deadline, e.enrollment_deadline_time, null), tag: "手", cls: "bg-[#FCEEEB] text-[#C93322]", label: shortSchoolName(s.name) });
          }
        });
        events.sort(function (a, b) { return (a.sortMin || 0) - (b.sortMin || 0); });
        document.getElementById("actionTimeline").innerHTML = events.map(function (ev) {
          const chk = Boolean(state.checkedTodos[ev.id]);
          return '<label class="flex items-center gap-2 py-1.5 text-xs cursor-pointer ' + (chk ? 'opacity-45' : '') + '">' +
            '<input type="checkbox" ' + (previewScenario ? 'disabled ' : '') + (chk ? 'checked' : '') + ' onchange="toggleTodoItem(\'' + ev.id + '\')" class="accent-[#0B3B70]">' +
            '<span class="w-5 h-5 rounded flex items-center justify-center text-[10.5px] font-bold shrink-0 ' + ev.cls + '">' + ev.tag + '</span>' +
            '<span class="font-bold num w-24 shrink-0">' + esc(ev.dt) + '</span>' +
            '<span class="truncate ' + (chk ? 'line-through' : 'font-medium') + '">' + esc(ev.label) + '</span>' +
          '</label>';
        }).join("");
      }

      // ================= VIEW 4: VISUAL COST BARS & 3-PATTERN COMPARISON =================
      function renderCostAndCompareView() {
        const pat = getActivePattern();
        const entries = activeEntries(pat.entries).filter(function (e) { return e.result !== "skip" && EXAM_BY_KEY[e.key]; });
        const fees = calcPatternFees(pat.entries);

        const topEntries = entries.filter(function (e) { return e.priority === 1; });
        const mainTarget = topEntries[0] || entries.slice().sort(function (a, b) { return a.priority - b.priority; })[0];
        let mainResMin = null, mainName = "第1志望";
        if (mainTarget) {
          const mr = EXAM_BY_KEY[mainTarget.key];
          mainName = shortSchoolName(mr.school.name);
          mainResMin = mr.exam.provisional ? null : toEpochMinutes(mr.exam.result_date, null, mr.exam.result_datetime, null);
        }

        let maxSunkYen = 0, unknownDeposits = 0;
        const deferRows = [];
        const seenS = new Set();

        entries.forEach(function (en) {
          if (mainTarget && en.key === mainTarget.key) return;
          const rec = EXAM_BY_KEY[en.key];
          const s = rec.school, e = rec.exam, c = usableCosts(e);
          if (s.funding !== "私立" || seenS.has(s.school_id) || (mainTarget && EXAM_BY_KEY[mainTarget.key].school.school_id === s.school_id)) return;

          const initMin = toEpochMinutes(e.enrollment_deadline, e.enrollment_deadline_time, null, null);
          let finalMin = initMin;
          if (c.defer_until) {
            const dm = toEpochMinutes(null, null, c.defer_until, null);
            if (dm && (!finalMin || dm > finalMin)) finalMin = dm;
          }

          let badge = "要項確認", cls = "bg-[#E6EAF0] text-[#3E4552]", cashDue = null;
          if (!e.provisional && mainResMin !== null && initMin !== null) {
            if (initMin >= mainResMin + 60) {
              badge = "0円待機"; cls = "bg-[#E8F5EE] text-[#136844]"; cashDue = 0;
            } else if (c.defer_available && finalMin && finalMin >= mainResMin + 60) {
              cashDue = c.defer_deposit_jpy ?? null;
              badge = cashDue === 0 ? "無償延納" : "延納 " + fmtManYen(cashDue);
              cls = cashDue === 0 ? "bg-[#E8F5EE] text-[#136844]" : "bg-[#FBF3E4] text-[#8E5606]";
            } else if (finalMin && finalMin < mainResMin + 60) {
              cashDue = c.enrollment_payment_jpy ?? c.entrance_fee_jpy ?? null;
              badge = "先払 " + fmtManYen(cashDue); cls = "bg-[#FCEEEB] text-[#C93322]";
            }
          }
          if (en.priority > (mainTarget ? mainTarget.priority : 1)) {
            if (cashDue === null) unknownDeposits++;
            else maxSunkYen += cashDue;
            seenS.add(s.school_id);
          }
          deferRows.push({ school: s, badge: badge, cls: cls, cashDue: cashDue });
        });

        const prePct = fees.totalDiscounted > 0 ? Math.round((fees.preCommitted / fees.totalDiscounted) * 100) : 100;
        const postPct = 100 - prePct;

        document.getElementById("costVisualHeader").innerHTML =
          '<div class="grid grid-cols-1 md:grid-cols-2 gap-4">' +
            /* Visual Stacked Exam Fee Bar */
            '<div class="p-3.5 rounded-[5px] bg-[#F8FAFC] space-y-2">' +
              '<div class="flex items-baseline justify-between">' +
                '<span class="text-xs font-bold text-[#3E4552]">受験料試算（割引は同時出願を想定）</span>' +
                '<div class="num"><b class="text-lg text-[#111318]">' + feeTotalText(fees, false) + '</b>' +
                  (fees.bundleSavings > 0 ? '<span class="text-xs text-[#136844] font-bold ml-2">−' + fmtYen(fees.bundleSavings) + ' 割引</span>' : '') +
                '</div>' +
              '</div>' +
              '<div class="h-3 w-full bg-[#E6EAF0] rounded-full overflow-hidden flex">' +
                '<div class="h-full bg-[#0B3B70]" style="width:' + prePct + '%" title="事前出願"></div>' +
                '<div class="h-full bg-[#136844]" style="width:' + postPct + '%" title="後出し温存可"></div>' +
              '</div>' +
              '<div class="flex justify-between text-[11px] num text-[#5E6675]">' +
                '<span><span class="inline-block w-2 h-2 rounded-sm bg-[#0B3B70] mr-1"></span>事前に用意する目安 ' + (fees.unknownFeeCount ? '判明分 ' : '') + fmtYen(fees.preCommitted) + '</span>' +
                '<span><span class="inline-block w-2 h-2 rounded-sm bg-[#136844] mr-1"></span>後出し温存可 ' + (fees.unknownFeeCount ? '判明分 ' : '') + fmtYen(fees.postSavable) + '</span>' +
              '</div>' +
              (fees.unknownFeeCount ? '<p class="text-[11px] text-[#5E6675]">金額未確認の ' + fees.unknownFeeCount + '枠は、この目安と割合に含みません。</p>' : '') +
            '</div>' +

            /* Sunk Deposit Visual Meter */
            '<div class="p-3.5 rounded-[5px] bg-[#F8FAFC] flex items-center justify-between gap-4">' +
              '<div>' +
                '<div class="text-xs font-bold text-[#3E4552]">対 ' + esc(mainName) + ' 手続先払いの目安</div>' +
                '<div class="text-[11px] text-[#5E6675] mt-0.5">延納一時金・発表前入学金</div>' +
              '</div>' +
              '<div class="text-2xl font-bold num ' + (maxSunkYen > 0 ? 'text-[#C93322]' : 'text-[#136844]') + '">' + (unknownDeposits ? '判明分 ' + fmtYen(maxSunkYen) + ' ＋ 未確認 ' + unknownDeposits + '校' : fmtYen(maxSunkYen)) + '</div>' +
            '</div>' +
          '</div>';

        document.getElementById("costExamBreakdown").innerHTML =
          '<div class="divide-y divide-[#EDF0F5] text-xs">' +
            fees.schoolBreakdowns.map(function (b) {
              return '<div class="py-2 flex items-center justify-between gap-2">' +
                '<div class="flex items-center gap-2 min-w-0">' +
                  '<span class="font-bold text-[#111318] truncate">' + esc(b.school.name) + '</span>' +
                  '<span class="px-1.5 py-0.2 rounded bg-[#F3F5F8] text-[#5E6675] text-[11px] num">' + b.items.length + '回</span>' +
                  (b.items.some(function (item) { return item.exam.fee_basis; })
                    ? '<span class="text-[11px] text-[#5E6675]">午前は一般単独額で試算</span>' : '') +
                  (b.appliedRule ? '<span class="px-1.5 py-0.2 rounded bg-[#E8F5EE] text-[#136844] text-[10.5px] font-bold">' + esc(b.appliedRule) + '</span>' : '') +
                '</div>' +
                '<span class="font-bold num shrink-0">' + (b.unknownFeeCount ? (b.discSum === 0 ? "金額未確認 " : "判明分 " + fmtYen(b.discSum) + " ＋ 未確認 ") + b.unknownFeeCount + "枠" : fmtYen(b.discSum)) + '</span>' +
              '</div>';
            }).join("") +
          '</div>';

        const uniqList = [], seenU = new Set();
        entries.forEach(function (en) {
          const rec = EXAM_BY_KEY[en.key];
          if (!seenU.has(rec.school.school_id)) { seenU.add(rec.school.school_id); uniqList.push(rec); }
        });

        document.getElementById("costTuitionTable").innerHTML =
          '<table class="w-full border-collapse text-xs">' +
            '<thead class="bg-[#F3F5F8] text-[#3E4552]">' +
              '<tr><th class="p-2 text-left">学校</th><th class="p-2 text-right">入学金</th><th class="p-2 text-right">初年度計</th><th class="p-2 text-right">対本命 手続</th></tr>' +
            '</thead>' +
            '<tbody class="divide-y divide-[#EDF0F5]">' +
              uniqList.map(function (rec) {
                const s = rec.school, c = usableCosts(rec.exam);
                const dr = deferRows.find(function (x) { return x.school.school_id === s.school_id; });
                return '<tr>' +
                  '<td class="p-2 font-bold">' + esc(shortSchoolName(s.name)) + '</td>' +
                  '<td class="p-2 text-right num">' + (c.entrance_fee_jpy != null ? fmtManYen(c.entrance_fee_jpy) : '要項確認') + '</td>' +
                  '<td class="p-2 text-right font-bold text-[#0B3B70] num">' + (c.first_year_total_jpy > 0 ? fmtManYen(c.first_year_total_jpy) : "諸費用は要項確認") + '</td>' +
                  '<td class="p-2 text-right">' +
                    (dr ? '<span class="px-2 py-0.5 rounded text-[11px] font-bold num ' + dr.cls + '">' + esc(dr.badge) + '</span>' : '<span class="text-[11px] font-bold text-[#0B3B70]">基準校</span>') +
                  '</td>' +
                '</tr>';
              }).join("") +
            '</tbody>' +
          '</table>';

        // Visual 3-Pattern Comparison Matrix
        document.getElementById("compareContainer").innerHTML =
          '<div class="grid grid-cols-1 md:grid-cols-3 gap-4">' +
            state.patterns.map(function (p) {
              const st = calcPortfolioStats(p);
              const pf = calcPatternFees(p.entries);
              const sigs = runVisualSignals(p);
              const hi = sigs.filter(function (a) { return a.level === "high"; }).length;
              const isCur = p.id === state.activePatternId;
              const myY = toYotsuya(state.myDev, state.moshi);
              const sorted = activeEntries(p.entries).filter(function (x) { return EXAM_BY_KEY[x.key]; }).sort(function (a, b) {
                return EXAM_BY_KEY[a.key].exam.date.localeCompare(EXAM_BY_KEY[b.key].exam.date) || (EXAM_BY_KEY[a.key].exam.slot === "AM" ? -1 : 1);
              });

              return '<div class="p-4 rounded-[5px] ' + (isCur ? 'bg-[#E8F0FA]/50 ring-2 ring-[#0B3B70]' : 'bg-[#F8FAFC]') + ' space-y-3">' +
                '<div class="flex items-center justify-between gap-2">' +
                  '<span class="font-bold text-sm truncate">' + esc(p.name) + '</span>' +
                  (isCur ? '<span class="px-2 py-0.5 rounded bg-[#0B3B70] text-white text-[11px] font-bold shrink-0">選択中</span>'
                         : '<button type="button" onclick="switchActivePattern(\'' + p.id + '\'); switchMainView(\'board\')" class="btn-outline px-2.5 py-1 text-xs shrink-0">切替</button>') +
                '</div>' +

                '<div class="text-xs num">第1・2志望 ' + st.topCount + '回 ｜ 受験日 ' + st.examDays + '日</div>' +

                '<div class="flex items-center justify-between text-xs num pt-1 border-t border-[#DCE2EC]">' +
                  '<span><b>' + st.totalEntries + '回</b> / ' + feeTotalText(pf, true) + '</span>' +
                  '<span class="font-bold ' + (hi > 0 ? 'text-[#C93322]' : 'text-[#136844]') + '">' + (hi > 0 ? '要調整 ' + hi : 'OK') + '</span>' +
                '</div>' +

                '<div class="flex flex-wrap gap-1 pt-1">' +
                  sorted.map(function (en) {
                    const r = EXAM_BY_KEY[en.key];
                    const z = getZoneInfo(myY, r.exam.hensachi_yotsuya80);
                    return '<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white text-[11px] num">' +
                      '<span class="dot ' + z.dotCls + '"></span>' +
                      '<span class="text-[#5E6675]">' + fmtMD(r.exam.date) + '</span>' +
                      '<b class="text-[#111318]">' + esc(shortSchoolName(r.school.name)) + '</b>' +
                    '</span>';
                  }).join("") +
                '</div>' +
              '</div>';
            }).join("") +
          '</div>';
      }

      // ================= A4 LANDSCAPE PRINT SHEET =================
      function buildPrintSheet() {
        const pat = getActivePattern();
        const stats = calcPortfolioStats(pat);
        const fees = calcPatternFees(pat.entries);
        const myY = toYotsuya(state.myDev, state.moshi);

        const sorted = activeEntries(pat.entries).filter(function (e) { return EXAM_BY_KEY[e.key]; }).sort(function (a, b) {
          const ea = EXAM_BY_KEY[a.key].exam, eb = EXAM_BY_KEY[b.key].exam;
          return ea.date.localeCompare(eb.date) || (ea.slot === "AM" ? -1 : 1);
        });

        const rowsHtml = sorted.map(function (en) {
          const rec = EXAM_BY_KEY[en.key];
          const s = rec.school, e = rec.exam, c = usableCosts(e);
          const conv = scoreText(fromYotsuya(e.hensachi_yotsuya80, state.moshi));
          const z = getZoneInfo(myY, e.hensachi_yotsuya80);
          const pst = evalPostApplicationStatus(en, pat.entries);
          const assemblyField = e.assembly_time ? "assembly_time" : "pm_assembly_time";
          const assembly = e[assemblyField] && verifiedExamField(e, assemblyField) ? "集合 " + e[assemblyField] : "集合時刻未確認";
          return '<tr>' +
            '<td class="num"><b>' + fmtShortDate(e.date) + ' ' + e.slot + '</b><br>' + esc(assembly) + '</td>' +
            '<td class="num">#' + en.priority + ' ' + esc(en.role) + '</td>' +
            '<td><b>' + esc(s.name) + '</b> ' + esc(e.label) + (e.provisional ? '［暫定］' : '') + (s.station ? ' / ' + esc(s.station) : '') + '</td>' +
            '<td>' + esc(e.subjects || "-") + '</td>' +
            '<td class="num">' + conv + ' (' + scoreDifference(z) + ')</td>' +
            '<td class="num">' + esc(fmtDateTime(e.application_deadline, e.application_deadline_time, null)) + ' [' + esc(pst.label) + ']</td>' +
            '<td class="num">' + esc(fmtDateTime(e.result_date, null, e.result_datetime)) + '</td>' +
            '<td class="num">' + esc(fmtDateTime(e.enrollment_deadline, e.enrollment_deadline_time, null)) + (c.defer_note ? '<br>' + esc(c.defer_note) : '') + '</td>' +
            '<td class="num">' + fmtYen(e.fee_jpy) + ' / ' + (fmtYen(c.entrance_fee_jpy)) + '</td>' +
          '</tr>';
        }).join("");

        document.getElementById("printSheet").innerHTML =
          '<div style="border-bottom:2px solid #111318; padding-bottom:6px; margin-bottom:10px; display:flex; justify-content:space-between; align-items:flex-end;">' +
            '<div>' +
              '<div style="font-size:14pt; font-weight:700;">' + ADMISSION_YEAR + '年度 中学受験 併願スケジュール — ' + esc(pat.name) + '</div>' +
              '<div style="font-size:9pt; color:#333;">' + esc(MOSHI_META[state.moshi].full) + ' <b>' + state.myDev + '</b>' + (pat.memo ? ' ｜ ' + esc(pat.memo) : '') + '</div>' +
            '</div>' +
            '<div style="font-size:9pt; text-align:right;">' +
              stats.totalEntries + '回 (' + stats.uniqueSchools + '校) ｜ 受験日 <b>' + stats.examDays + '日</b> ｜ 検定料計 <b>' + feeTotalText(fees, false) + '</b>' +
            '</div>' +
          '</div>' +
          '<table class="print-table">' +
            '<thead><tr><th>試験日時</th><th>順位</th><th>学校・回・駅</th><th>科目</th><th>偏差値</th><th>出願締切</th><th>発表</th><th>手続・延納</th><th>検定料/入学金</th></tr></thead>' +
            '<tbody>' + (rowsHtml || '<tr><td colspan="9">未選択</td></tr>') + '</tbody>' +
          '</table>';
      }

      function renderAll() {
        renderShell();
        renderLegacyPanel();
        if (state.activeView === "board") {
          renderBoardView();
          renderCandidateFinder();
        } else if (state.activeView === "matrix") {
          renderMatrixView();
        } else if (state.activeView === "branch") {
          renderBranchView();
        } else if (state.activeView === "cost") {
          renderCostAndCompareView();
        }
        if (currentOpenSchoolId) window.openSchoolDetail(currentOpenSchoolId);
      }

      // ================= EVENTS =================
      function bindEvents() {
        document.getElementById("btnUndo").addEventListener("click", function () { window.performUndo(); });
        const boardDate = document.getElementById("boardDate");
        boardDate.add(new Option("2/1〜2/5を並べて見る", ""));
        for (let day = Date.parse(SCHEDULE_START + "T00:00:00Z"); day <= Date.parse(SCHEDULE_END + "T00:00:00Z"); day += 86400000) {
          const iso = new Date(day).toISOString().slice(0, 10);
          boardDate.add(new Option(fmtShortDate(iso), iso));
        }
        boardDate.addEventListener("change", function (event) {
          const value = event.target.value;
          if (value !== "" && !validScheduleDate(value)) return;
          state.boardDate = value;
          state.filters.exactDate = value || null;
          state.filters.exactSlot = null;
          saveState(); renderAll();
        });
        document.getElementById("calendarReminder").addEventListener("change", function (event) {
          const value = event.target.value === "none" ? null : Number(event.target.value);
          if (value !== null && ![0, 60, 120, 1440].includes(value)) return;
          state.calendarReminder = value;
          saveState(); renderCalendarPanel();
        });
        document.getElementById("btnExportCalendar").addEventListener("click", exportActiveCalendar);

        document.querySelectorAll(".main-tab").forEach(function (btn) {
          btn.addEventListener("click", function () { window.switchMainView(btn.getAttribute("data-view")); });
        });

        document.querySelectorAll(".mnav-btn").forEach(function (btn) {
          btn.addEventListener("click", function () {
            const code = btn.getAttribute("data-mnav");
            if (code === "board" || code === "finder") { state.activeView = "board"; state.mobileSub = code; }
            else { state.activeView = code; state.mobileSub = code; }
            saveState();
            renderAll();
          });
        });

        window.addEventListener("resize", function () { renderShell(); });
        document.getElementById("btnBackToBoard").addEventListener("click", function () { window.switchMainView("board"); });
        document.getElementById("btnTargetJan").addEventListener("click", function () { window.targetSlot("JAN", null); });
        document.getElementById("btnClearSlotTarget").addEventListener("click", function () {
          state.filters.exactDate = null;
          state.filters.exactSlot = null;
          saveState();
          renderAll();
        });

        document.querySelectorAll(".gender-btn").forEach(function (btn) {
          btn.addEventListener("click", function () { state.gender = btn.getAttribute("data-gender"); saveState(); renderAll(); });
        });
        document.querySelectorAll(".moshi-btn").forEach(function (btn) {
          btn.addEventListener("click", function () {
            const nextM = btn.getAttribute("data-moshi");
            if (nextM === state.moshi) return;
            const curY = toYotsuya(state.myDev, state.moshi);
            state.moshi = nextM;
            state.myDev = fromYotsuya(curY, nextM);
            saveState();
            renderAll();
          });
        });

        function setMyDev(val) {
          const clamped = Math.max(25, Math.min(82, Math.round(Number(val) * 2) / 2));
          if (Number.isNaN(clamped)) return;
          state.myDev = clamped;
          saveState();
          renderAll();
        }
        document.getElementById("inputMyDev").addEventListener("change", function (e) { setMyDev(e.target.value); });
        document.getElementById("sliderMyDev").addEventListener("input", function (e) { setMyDev(e.target.value); });
        document.getElementById("btnDevMinus").addEventListener("click", function () { setMyDev(state.myDev - 0.5); });
        document.getElementById("btnDevPlus").addEventListener("click", function () { setMyDev(state.myDev + 0.5); });

        const searchEl = document.getElementById("inputSearch");
        searchEl.value = state.filters.q || "";
        searchEl.addEventListener("input", function (e) { state.filters.q = e.target.value; renderCandidateFinder(); });
        document.getElementById("btnClearSearch").addEventListener("click", function () {
          state.filters.q = ""; searchEl.value = ""; renderCandidateFinder(); searchEl.focus();
        });
        document.getElementById("btnResetFilters").addEventListener("click", function () { window.resetAllFilters(); });

        document.querySelectorAll(".pref-pill").forEach(function (btn) {
          btn.addEventListener("click", function () {
            const p = btn.getAttribute("data-pref"), idx = state.filters.prefs.indexOf(p);
            if (idx !== -1 && state.filters.prefs.length > 1) state.filters.prefs.splice(idx, 1);
            else if (idx === -1) state.filters.prefs.push(p);
            saveState(); renderCandidateFinder();
          });
        });
        document.querySelectorAll(".slot-pill").forEach(function (btn) {
          btn.addEventListener("click", function () {
            state.filters.exactDate = null; state.filters.exactSlot = null;
            const sl = btn.getAttribute("data-slotf"), idx = state.filters.slots.indexOf(sl);
            if (idx !== -1 && state.filters.slots.length > 1) state.filters.slots.splice(idx, 1);
            else if (idx === -1) state.filters.slots.push(sl);
            saveState(); renderAll();
          });
        });
        document.querySelectorAll(".zone-pill").forEach(function (btn) {
          btn.addEventListener("click", function () {
            const z = btn.getAttribute("data-zonef"), idx = state.filters.zones.indexOf(z);
            if (idx !== -1) state.filters.zones.splice(idx, 1);
            else state.filters.zones.push(z);
            saveState(); renderCandidateFinder();
          });
        });
        document.querySelectorAll(".tag-pill").forEach(function (btn) {
          btn.addEventListener("click", function () {
            const tg = btn.getAttribute("data-tagf"), idx = state.filters.tags.indexOf(tg);
            if (idx !== -1) state.filters.tags.splice(idx, 1);
            else state.filters.tags.push(tg);
            saveState(); renderCandidateFinder();
          });
        });
        document.getElementById("selectListSort").addEventListener("change", function (e) {
          state.listSort = e.target.value; renderCandidateFinder();
        });

        const dateSelect = document.getElementById("matrixDate");
        const dates = Array.from(new Set(Object.values(EXAM_BY_KEY).map(function (r) { return r.exam.date; }))).sort();
        dateSelect.add(new Option("全日程", ""));
        dates.forEach(function (d) { dateSelect.add(new Option(fmtShortDate(d), d)); });
        if (window.innerWidth < 768 && dates.includes(scheduleDate("02-01"))) dateSelect.value = scheduleDate("02-01");
        dateSelect.addEventListener("change", renderMatrixView);
        document.getElementById("matrixDeviationRange").addEventListener("change", renderMatrixView);
        document.getElementById("matrixClearFinderFilters").addEventListener("click", window.resetAllFilters);
        document.getElementById("finderList").addEventListener("click", function (e) {
          if (e.target.closest("[data-show-more]")) {
            finderLimit += 80;
            renderCandidateFinder();
          }
        });

        const mWrap = document.getElementById("matrixScrollWrap");
        let isDown = false, startX = 0, scrollL = 0;
        mWrap.addEventListener("mousedown", function (e) {
          if (e.target.closest("button")) return;
          isDown = true; startX = e.pageX - mWrap.offsetLeft; scrollL = mWrap.scrollLeft;
        });
        window.addEventListener("mouseup", function () { isDown = false; });
        mWrap.addEventListener("mousemove", function (e) {
          if (!isDown) return;
          e.preventDefault();
          mWrap.scrollLeft = scrollL - ((e.pageX - mWrap.offsetLeft) - startX);
        });

        document.getElementById("btnRenamePattern").addEventListener("click", function () {
          const row = document.getElementById("renamePatternRow");
          const open = row.classList.contains("hidden");
          row.classList.toggle("hidden", !open);
          if (open) {
            const pat = getActivePattern();
            document.getElementById("inputPatternName").value = pat.name;
            document.getElementById("inputPatternMemo").value = pat.memo || "";
            document.getElementById("inputPatternName").focus();
          }
        });
        document.getElementById("btnSavePatternName").addEventListener("click", function () {
          const pat = getActivePattern();
          const v = document.getElementById("inputPatternName").value.trim();
          if (v) pat.name = v;
          pat.memo = document.getElementById("inputPatternMemo").value.trim();
          document.getElementById("renamePatternRow").classList.add("hidden");
          saveState(); renderAll();
        });
        document.getElementById("btnCancelPatternName").addEventListener("click", function () {
          document.getElementById("renamePatternRow").classList.add("hidden");
        });

        document.getElementById("btnDuplicatePattern").addEventListener("click", function () {
          const cur = getActivePattern();
          const dst = state.patterns[(state.patterns.findIndex(function (p) { return p.id === cur.id; }) + 1) % state.patterns.length];
          pushUndo("複製");
          dst.entries = JSON.parse(JSON.stringify(cur.entries));
          dst.memo = cur.memo || "";
          state.activePatternId = dst.id;
          saveState(); renderAll();
          showToast(dst.id + "案へ複製", "info", true);
        });

        document.getElementById("btnClearPattern").addEventListener("click", function () {
          const cur = getActivePattern();
          openConfirm(cur.id + "案を白紙化", "登録中の候補をすべて外します。", function () {
            pushUndo("白紙化");
            cur.entries = [];
            saveState(); renderAll();
            showToast("白紙にしました", "info", true);
          });
        });

        document.querySelectorAll(".scen-btn").forEach(function (btn) {
          btn.addEventListener("click", function () {
            const sc = btn.getAttribute("data-scen");
            previewScenario = sc === "reset" ? null : sc;
            renderBranchView();
          });
        });

        document.getElementById("btnOpenPreset").addEventListener("click", function () { document.getElementById("presetModal").classList.remove("hidden"); });
        document.getElementById("btnClosePreset").addEventListener("click", function () { document.getElementById("presetModal").classList.add("hidden"); });
        document.querySelectorAll(".preset-choice").forEach(function (btn) {
          btn.addEventListener("click", function () {
            const pr = PRESETS[btn.getAttribute("data-preset")];
            if (!pr) return;
            pushUndo("サンプル読込");
            state.gender = pr.gender; state.moshi = pr.moshi; state.myDev = pr.myDev;
            const cur = getActivePattern();
            cur.name = pr.patternName.replace(/^A案/, cur.id + "案");
            cur.memo = pr.memo || "";
            cur.entries = filterValidEntries(JSON.parse(JSON.stringify(pr.entries)));
            document.getElementById("presetModal").classList.add("hidden");
            saveState(); renderAll();
            showToast("サンプルを展開", "info", true);
          });
        });

        document.getElementById("btnOpenGuide").addEventListener("click", function () { document.getElementById("guideModal").classList.remove("hidden"); });
        document.getElementById("btnCloseGuide").addEventListener("click", function () { document.getElementById("guideModal").classList.add("hidden"); });
        document.getElementById("btnOpenJson").addEventListener("click", function () { document.getElementById("jsonModal").classList.remove("hidden"); });
        document.getElementById("btnCloseJson").addEventListener("click", function () { document.getElementById("jsonModal").classList.add("hidden"); });

        document.getElementById("btnDownloadJson").addEventListener("click", function () {
          const blob = new Blob([JSON.stringify(state, null, 2)], { type: "application/json" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url; a.download = "juken-schedule-" + ADMISSION_YEAR + ".json";
          document.body.appendChild(a); a.click(); document.body.removeChild(a);
          URL.revokeObjectURL(url);
          showToast("保存しました");
        });

        document.getElementById("inputJsonFile").addEventListener("change", function (e) {
          const file = e.target.files && e.target.files[0];
          if (!file) return;
          const reader = new FileReader();
          reader.onload = function (ev) {
            let restored;
            try {
              restored = normalizeSavedState(JSON.parse(String(ev.target.result)), true);
            } catch (err) {
              showToast("読込失敗。現在の案を保持しました。", "err");
              return;
            }
            pushUndo("JSON読込");
            state = restored;
            previewScenario = null;
            saveState(); renderAll();
            document.getElementById("jsonModal").classList.add("hidden");
            showToast("復元しました", "info", true);
          };
          reader.readAsText(file);
        });

        document.getElementById("btnShareUrl").addEventListener("click", function () {
          const compact = {
            g: state.gender, m: state.moshi, d: state.myDev, a: state.activePatternId,
            p: state.patterns.map(function (pt) {
              return { id: pt.id, n: pt.name, memo: pt.memo || "", e: pt.entries.map(function (x) { return [x.key, x.priority, x.role, x.branchRule, x.result, { memo: x.memo, replacement_key: x.replacement_key }]; }) };
            })
          };
          const b64 = btoa(unescape(encodeURIComponent(JSON.stringify(compact))));
          const shareUrl = window.location.href.split("#")[0] + "#plan=" + b64;

          const fallbackCopy = function (txt) {
            const ta = document.createElement("textarea");
            ta.value = txt; ta.style.position = "fixed"; ta.style.opacity = "0";
            document.body.appendChild(ta); ta.select();
            try { document.execCommand("copy"); } catch (e) {}
            document.body.removeChild(ta);
          };
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(shareUrl).then(function () { showToast("共有URLをコピー"); }).catch(function () { fallbackCopy(shareUrl); showToast("共有URLをコピー"); });
          } else { fallbackCopy(shareUrl); showToast("共有URLをコピー"); }
        });

        document.getElementById("btnPrint").addEventListener("click", function () { buildPrintSheet(); window.print(); });

        document.getElementById("btnConfirmCancel").addEventListener("click", function () { pendingConfirmFn = null; document.getElementById("confirmModal").classList.add("hidden"); });
        document.getElementById("btnConfirmOk").addEventListener("click", function () {
          const fn = pendingConfirmFn; pendingConfirmFn = null;
          document.getElementById("confirmModal").classList.add("hidden");
          if (typeof fn === "function") fn();
        });

        ["schoolDrawer", "presetModal", "guideModal", "jsonModal", "confirmModal"].forEach(function (mid) {
          const el = document.getElementById(mid);
          el.addEventListener("click", function (e) {
            if (e.target === el) {
              if (mid === "schoolDrawer") window.closeSchoolDetail();
              else el.classList.add("hidden");
            }
          });
        });

        window.addEventListener("keydown", function (e) {
          const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
          if (e.key === "/" && tag !== "input" && tag !== "textarea" && tag !== "select") {
            e.preventDefault();
            if (state.activeView !== "board") window.switchMainView("board");
            document.getElementById("inputSearch").focus();
          } else if (e.key === "Escape") {
            if (!document.getElementById("schoolDrawer").classList.contains("hidden")) window.closeSchoolDetail();
            else if (!document.getElementById("presetModal").classList.contains("hidden") ||
                     !document.getElementById("guideModal").classList.contains("hidden") ||
                     !document.getElementById("jsonModal").classList.contains("hidden") ||
                     !document.getElementById("confirmModal").classList.contains("hidden")) {
              ["presetModal", "guideModal", "jsonModal", "confirmModal"].forEach(function (mid) { document.getElementById(mid).classList.add("hidden"); });
            } else if (state.filters.exactDate) {
              state.filters.exactDate = null; state.filters.exactSlot = null;
              saveState(); renderAll();
            }
          }
        });
      }

      loadState();
      bindEvents();
      renderAll();
    })();
  </script>
</body>
</html>
"""


def build(dist_dir=None, extra_out=None, check_only=False):
    ui_dir = REPO_ROOT / "scripts" / "ui"
    licenses = "\n\n".join((ui_dir / filename).read_text(encoding="utf-8")
                           for filename in ("LICENSE-tailwind", "LICENSE-lucide"))
    html_out = (HTML_TEMPLATE
                .replace("__UTILITIES_CSS__", (ui_dir / "utilities.min.css").read_text(encoding="utf-8"))
                .replace("__UI_LICENSES__", licenses)
                .replace("__ADMISSION_YEAR__", str(master["meta"]["year"]))
                .replace("__CALENDAR_JS__", (ui_dir / "calendar.js").read_text(encoding="utf-8").replace("</", "<\\/"))
                .replace("__MASTER_JSON__", master_json))
    for placeholder in ("__MASTER_JSON__", "__CALENDAR_JS__", "__ADMISSION_YEAR__"):
        assert placeholder not in html_out, f"Unreplaced {placeholder} placeholder"
    if check_only:
        for path in (OUT_REPO_ROOT, OUT_REPO_APP):
            if not path.exists() or path.read_text(encoding="utf-8") != html_out:
                raise SystemExit(f"Generated file is stale: {path.name}. Run python3 scripts/build.py")
        print(f"Verified generated files: {len(schools_list)} schools, {exam_total} exams, HTML {len(html_out):,} chars")
    else:
        targets = [OUT_REPO_ROOT, OUT_REPO_APP]
        if extra_out:
            targets.append(Path(extra_out))
        for p in targets:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(html_out, encoding="utf-8")
            print(f"Wrote {p} ({p.stat().st_size:,} bytes)")
    if dist_dir:
        dist = Path(dist_dir)
        (dist / "app").mkdir(parents=True, exist_ok=True)
        (dist / "data").mkdir(parents=True, exist_ok=True)
        (dist / "index.html").write_text(html_out, encoding="utf-8")
        (dist / "app" / "index.html").write_text(html_out, encoding="utf-8")
        (dist / ".nojekyll").write_text("", encoding="utf-8")
        for jf in (REPO_ROOT / "data").glob("*.json"):
            shutil.copy2(jf, dist / "data" / jf.name)
        print(f"Built static Pages bundle in {dist} ({len(schools_list)} schools / {exam_total} exams)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build juken-scheduler single-file web application")
    parser.add_argument("--check", action="store_true", help="Validate master JSON and HTML generation without modifying repo files")
    parser.add_argument("--dist", type=str, default=None, help="Output static deployment directory for GitHub Pages (e.g. _site)")
    parser.add_argument("--extra-out", type=str, default=None, help="Optional extra HTML output path")
    args = parser.parse_args()
    build(dist_dir=args.dist, extra_out=args.extra_out, check_only=args.check)
