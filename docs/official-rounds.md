# Official admission rounds and saved-plan compatibility

The official-round catalog represents a school's published selection units.
The app identity registry separately fixes which selectable app records belong
to each unit. Dates and labels are attributes, never identity keys.

## Identity rules

- `official_round_id` is `school_id:source_round_key`, and survives date changes.
- `data/exam_identity_registry.json` retains each assigned app `exam_id`.
  New IDs use the school and source key; they contain no admission-year/date.
- Seven previously reviewed IDs retain their identity. Five of these represented
  four-subject examinations. Their score and four-subject scope remain together;
  a separately selectable two-subject sibling has an unknown score.
- A new official round has `hensachi_yotsuya80: null`. A matching date or similar
  name does not justify importing an old round's score.
- Sixteen unresolved old IDs retain every old value and remain readable by
  saved plans. Their `lifecycle_status` is `legacy_unresolved`; same-school
  `replacement_exam_ids` are choices, never automatic aliases.
- `active` records are usable subject to per-field source confirmation.
  Conditional times and fees stay in `variants`; a common unknown value stays
  null. Known four-/two-subject sibling records use only their matching variant.

## Import

Download the reviewed official-round catalog, the reviewed school summaries,
and the previously reviewed three-school input/candidate. Then run:

```bash
python scripts/import_official_rounds.py official-rounds-reviewed.json \
  --school-review research004-reviewed.json \
  --prior-review research003-reviewed.json \
  --prior-candidate research003-candidate.json \
  --reviewed-at 2026-12-12T14:41:53+09:00 \
  --out review-output
```

The default writes a draft under `review-output/draft/data`, three CSV views,
an ID map, a candidate JSON/diff, and validation results. `--apply` additionally
writes the four app data files and the registry after validation. It does not
commit, push, merge or publish. Existing files are read before generation;
prior reviewed field changes fail if the current value is neither the reviewed
before nor after value.
If the review adds later primary evidence, pass its actual `--reviewed-at`.
This allows that explicitly bounded evidence without rewriting the source
agent's original start/finish timestamps. With no flag, the original finish
remains the upper bound for `checked_at`.

Each run verifies the JSON contract, admission period, temporal order,
unique source/app IDs, retained old IDs and legacy values, unchanged unrelated
schools, subset consistency, and a second execution with no changes.

## The three views

- `schools_overview.exam_count` counts selectable active app records.
- `exams_2027` contains active and legacy rows; its final columns identify the
  official parent and lifecycle. Legacy dates/fees are blank in the review view
  to avoid presenting old unverified dates as current official dates. The app
  data retains those old values for reading saved plans.
- `check_notes` retains manual source notes plus one compact row per app exam.
  The full unconfirmed-field list and variants remain in the exam JSON columns.

For this pilot, 38 official parent rounds become 43 selectable app records
because five four-subject records have separately identified two-subject
choices. Together with the preceding three schools, that is 46 official parent
rounds, 51 active app records, and 16 legacy compatibility records (67 table rows).

## Annual updates

Reuse the registry and official school links. Start a new annual catalog with
unconfirmed dates; never advance last year's dates automatically. A renamed,
split or merged official selection unit needs a reviewed registry mapping.
The current app's annual storage/ICS identity remains governed by the app's
admission year; this importer does not migrate household plans across years.
