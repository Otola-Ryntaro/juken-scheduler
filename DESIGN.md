# DESIGN.md — 首都圏中学受験 併願設計室 (juken-scheduler)

## Atmosphere & Design Character
Modern Japanese architectural timetable and studio planning sheet. Built on a crisp cool-mineral drafting ground (`#F3F5F8`), pure white schedule plates (`#FFFFFF`), deep carbon Sumi ink (`#111318`), hairline rules (`#D5DCE6`), authoritative Prussian/Aizome navy (`#0B3B70`), and restrained signal vermilion (`#C93322`) reserved strictly for critical timeline hazards and 1st-choice seals. Zero SaaS purple/indigo gradients, zero AI-beige cream clichés, zero emoji icons, zero nested cards, and zero rainbow pastel pill soup.

## Color Tokens
- `--paper`: `#F3F5F8` (page drafting ground)
- `--paper-subtle`: `#E6EAF0` (control ribbon and table header ground)
- `--surface`: `#FFFFFF` (active sheet and schedule cells)
- `--surface-pm`: `#F8FAFC` (afternoon slot tint)
- `--ink`: `#111318` (primary text, >16:1 contrast)
- `--ink-2`: `#3E4552` (secondary labels, >9:1 contrast)
- `--ink-3`: `#5E6675` (supporting metadata, ≥5.7:1 WCAG AA contrast)
- `--rule`: `#D5DCE6` (1px hairline structural dividers)
- `--rule-strong`: `#111318` (1.5px editorial header & 1st-choice border)
- `--navy`: `#0B3B70` / `--navy-tint`: `#E8F0FA` (primary interactive focus, selected slot, fit zone)
- `--vermilion`: `#C93322` / `--vermilion-tint`: `#FCEEEB` (critical conflict alert, 1st-choice seal, high-challenge dot)
- `--pine`: `#136844` / `--pine-tint`: `#E8F5EE` (safe zone dot, post-result application OK, confirmed pass)
- `--ochre`: `#8E5606` / `--ochre-tint`: `#FBF3E4` (challenge zone dot, tight transit advisory)

## Typography
- Unified Japanese Editorial Sans with Tabular Numerals: `'Zen Kaku Gothic New'`, `'BIZ UDPGothic'`, `'Hiragino Kaku Gothic ProN'`, sans-serif (`font-variant-numeric: tabular-nums; font-feature-settings: "tnum" 1`).
- Fixed px scale: `h1` 20px (700), `h2` 16px (700), `h3` 14px (700), `body` 14px (400/500), metadata floor 11–12px.

## Layout & Component Rules
- Single-line 48px masthead + single-line 42px control ribbon + 36px tabular portfolio ledger bar keep the entire January warm-up strip AND full 5-day February AM/Connection/PM timetable visible in the first viewport on desktop without horizontal scrolling.
- Clicking any date/time cell locks the sticky right-hand Candidate Finder onto that exact slot and annotates every candidate with live AM-to-PM transit compatibility and post-result application feasibility.
- School inspection uses a non-blocking right slide-over sheet rather than a center-screen modal so the timetable remains visible while toggling exam rounds.
