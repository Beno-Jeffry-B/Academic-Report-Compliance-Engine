# Checking rules and where each one is defined

This lists every checking rule in the proof of concept and the exact place that defines it.
There are **43 rules** in `rulebooks/psg-amcs-v1.yaml`, implemented by **39 check functions**
(two rules share a check whenever the only difference is a parameter, such as figure vs table).

All line numbers refer to the files at this commit.

## Where a rule is defined

A rule is not defined in one place. It is split across four places, and all four must agree:

| Layer | File | What it defines |
|---|---|---|
| The rule itself | `rulebooks/psg-amcs-v1.yaml` | rule `id`, title, problem text, source (`MOM`/`REVIEW`), which check runs it, severity, parameters, `enabled`, and the fix shown to the student |
| The rule's shape | `rulebooks/schema.json` | allowed fields, required fields, id pattern, severity enum (`error`/`warning`), `enabled` flag, coverage shape |
| The check logic | `src/reportcheck/rules/checks/*.py` | the function that actually inspects the document and yields `Finding`s; registered with `@check("<name>", ...)` |
| Loading, validation, execution | `src/reportcheck/rules/loader.py`, `engine.py`, `base.py` | rejects an unknown check, unknown/missing/wrong-typed parameter, or duplicate rule id before anything runs; applies `needs_pdf` / `needs_chapters` / `needs_original` gating; downgrades inferred findings to warnings |

Supporting pieces:

- `src/reportcheck/rules/base.py:96` — `REGISTRY`, the map from check name (used in the YAML `check:` field) to implementation.
- `src/reportcheck/rules/base.py:99` — `@check(...)` decorator that registers a check and declares its parameter types and needs flags.
- `src/reportcheck/rules/checks/__init__.py:1` — imports every check module so all `@check` registrations run.
- `src/reportcheck/rules/loader.py:14-15` — rulebook directory and default rulebook path.
- `src/reportcheck/rules/loader.py:41-61` — schema validation, duplicate id check, unknown check check, parameter checks.
- `src/reportcheck/rules/loader.py:65` — splits rules on `enabled: false` into `off` (they are loaded but not run).
- `src/reportcheck/rules/engine.py:51-60` — skips a rule as `couldnt_check` when its needs flags are not met (no PDF, chapters not found, converted Word file, PDF/Word mismatch).
- `src/reportcheck/rules/engine.py:71-76` — certainty rule: findings from inferred structure or untrusted alignment become warnings; rulebook `severity` is the most serious result allowed.
- `rulebooks/psg-amcs-v1.yaml:357-398` — `coverage:` maps each meeting requirement (`MOM x.y`, `REVIEW n`) to the rule ids that implement it.

## The rules

`Rulebook line` is the line of the `- id:` entry in `rulebooks/psg-amcs-v1.yaml`.
`Check implementation` is the file and line of the `@check` decorator that registers the function
in `src/reportcheck/rules/checks/`.

| Rule id | Rulebook line | Check name | Check implementation | Severity | Enabled | Params (from YAML) | Needs flags / param types (in code) | Source |
|---|---:|---|---|---|---|---|---|---|
| `font.same-family` | 14 | `font_family_consistent` | `typography.py:62` | error | yes | – | – | MOM 1.1, MOM 3, REVIEW 1 |
| `font.arial` | 21 | `font_family_expected` | `typography.py:78` | warning | yes | `family=Arial` | `family=str` | MOM 1.4 |
| `font.same-size` | 29 | `font_size_consistent` | `typography.py:90` | error | yes | – | – | MOM 1.1, MOM 3 |
| `text.justified` | 36 | `alignment` | `typography.py:118` | error | yes | `expected=justify, min_chars=100` | `needs_original=True, expected=str, min_chars=int` | MOM 1.2, MOM 3 |
| `spacing.lines` | 44 | `line_spacing_consistent` | `typography.py:130` | error | yes | `min_chars=100` | `needs_original=True, min_chars=int` | MOM 1.3, MOM 3 |
| `spacing.paragraphs` | 52 | `paragraph_spacing_consistent` | `typography.py:138` | error | yes | `min_chars=100` | `needs_original=True, min_chars=int` | MOM 1.3, MOM 3 |
| `spacing.margins` | 60 | `margins_consistent` | `typography.py:150` | error | yes | – | `needs_original=True` | MOM 1.3 |
| `caption.present` | 69 | `caption_missing` | `captions.py:76` | error | yes | – | – | MOM 3, REVIEW 6 |
| `caption.called-figure` | 76 | `caption_label` | `captions.py:94` | error | yes | – | – | MOM 2.3 |
| `caption.position` | 83 | `caption_position` | `captions.py:108` | error | yes | `figure=below, table=above` | `figure=str, table=str` | MOM 2.4 |
| `figure.number-format` | 91 | `caption_number_format` | `captions.py:156` | error | yes | `kind=figure` | `kind=str` | MOM 2.6 |
| `figure.sequence` | 99 | `caption_sequence` | `captions.py:150` | error | yes | `kind=figure` | `kind=str` | MOM 2.6, MOM 3 |
| `table.number-format` | 107 | `caption_number_format` | `captions.py:156` | warning | yes | `kind=table` | `kind=str` | MOM 2.5 |
| `table.sequence` | 115 | `caption_sequence` | `captions.py:150` | error | yes | `kind=table` | `kind=str` | MOM 2.5, MOM 3 |
| `figure.mentioned` | 123 | `caption_mentioned` | `captions.py:165` | error | yes | `kind=figure` | `kind=str` | MOM 2.2, MOM 3, REVIEW 6 |
| `table.mentioned` | 131 | `caption_mentioned` | `captions.py:165` | error | yes | `kind=table` | `kind=str` | MOM 2.2, MOM 3, REVIEW 6 |
| `mention.exists` | 139 | `mention_exists` | `captions.py:175` | warning | yes | – | – | ADDED |
| `table.borders` | 146 | `table_borders` | `tables.py:4` | error | yes | – | `needs_original=True` | MOM 1.6, MOM 3 |
| `equation.numbered` | 155 | `equation_numbered` | `equations.py:18` | error | yes | – | – | MOM 1.8, MOM 3 |
| `equation.right` | 162 | `equation_number_right` | `equations.py:29` | error | yes | – | – | MOM 1.8 |
| `equation.sequence` | 169 | `equation_sequence` | `equations.py:53` | warning | yes | – | – | MOM 1.8 |
| `equation.mentioned` | 176 | `equation_mentioned` | `equations.py:62` | error | yes | – | – | MOM 1.8, MOM 3 |
| `references.last` | 185 | `references_section` | `references.py:28` | error | yes | – | `needs_chapters=True` | MOM 1.7, MOM 3 |
| `references.match` | 192 | `citations_match` | `references.py:41` | warning | **no** | – | `needs_chapters=True` | MOM 1.7, MOM 3 |
| `contents.depth` | 202 | `contents_depth` | `contents.py:37` | error | yes | `max_level=2` | `max_level=int` | REVIEW 2 |
| `contents.headings` | 210 | `contents_match_headings` | `contents.py:45` | error | yes | `max_level=2` | `needs_chapters=True, max_level=int` | MOM 1.5, MOM 3 |
| `contents.pages` | 220 | `contents_pages` | `contents.py:76` | error | yes | – | `needs_pdf=True` | MOM 1.5, MOM 3 |
| `figure.list` | 229 | `list_pages` | `contents.py:85` | error | yes | `kind=figure` | `needs_pdf=True, kind=str` | MOM 1.5 |
| `table.list` | 237 | `list_pages` | `contents.py:85` | error | yes | `kind=table` | `needs_pdf=True, kind=str` | MOM 1.5 |
| `pages.numbered` | 245 | `page_numbers_present` | `pages.py:26` | error | yes | – | – | MOM 1.5, MOM 3 |
| `pages.front-roman` | 252 | `front_pages_roman` | `pages.py:38` | error | yes | `sections=[acknowledg, synopsis, abstract]` | `needs_pdf=True, sections=list` | REVIEW 3 |
| `pages.body-sequence` | 260 | `body_pages_sequence` | `pages.py:69` | error | yes | `roman_references=true` | `needs_pdf=True, needs_chapters=True, roman_references=bool` | MOM 1.5, MOM 3 |
| `pages.front-length` | 270 | `section_max_pages` | `pages.py:96` | error | yes | `sections=[acknowledg, synopsis, abstract], max_pages=1` | `needs_pdf=True, sections=list, max_pages=int` | REVIEW 3 |
| `pages.chapter-length` | 278 | `chapter_min_pages` | `pages.py:106` | error | yes | `min_pages=3` | `needs_pdf=True, needs_chapters=True, min_pages=int` | REVIEW 5 |
| `pages.total` | 286 | `report_length` | `pages.py:115` | warning | **no** | `min_pages=30, max_pages=40` | `needs_pdf=True, needs_chapters=True, min_pages=int, max_pages=int` | REVIEW 5 |
| `chapter.opening` | 297 | `chapter_opens_with_text` | `chapters.py:38` | error | yes | – | `needs_chapters=True` | REVIEW 4 |
| `chapter.ending` | 304 | `chapter_ends_with_text` | `chapters.py:46` | error | yes | – | `needs_chapters=True` | REVIEW 4 |
| `conclusion.unnumbered` | 311 | `conclusion_unnumbered` | `chapters.py:119` | error | yes | – | – | REVIEW 8 |
| `text.no-bullets` | 318 | `no_bullets` | `chapters.py:54` | warning | yes | – | – | REVIEW 7 |
| `text.no-emphasis` | 325 | `no_emphasis` | `chapters.py:83` | warning | yes | `allow_references=true` | `allow_references=bool` | REVIEW 7 |
| `text.no-first-person` | 333 | `no_first_person` | `chapters.py:102` | warning | yes | – | – | REVIEW 7 |
| `cover.batch` | 342 | `batch_year` | `cover.py:22` | error | yes | – | – | MOM 2.1, MOM 3 |
| `cover.same-date` | 349 | `front_dates_agree` | `cover.py:54` | error | yes | – | – | ADDED |

## Rules switched off

Both are still defined in the rulebook and loaded (into `Rulebook.off`), but not run:

- `references.match` (`rulebooks/psg-amcs-v1.yaml:198`) — switched off 29 Dec 2026; meeting notes ask for it, confirm with faculty.
- `pages.total` (`rulebooks/psg-amcs-v1.yaml:292`) — switched off 29 Dec 2026; longer reports are accepted.

To switch either back on, change `enabled: false` to `true` (or remove the line) in the rulebook.

## Shared checks

Four check functions implement more than one rule through a `kind` parameter:

- `caption_number_format` → `figure.number-format`, `table.number-format`
- `caption_sequence` → `figure.sequence`, `table.sequence`
- `caption_mentioned` → `figure.mentioned`, `table.mentioned`
- `list_pages` → `figure.list`, `table.list`

(Everything else is a one-to-one rule-to-check mapping. `caption_number_format` and `caption_sequence`
are also called by `equation_sequence` for equation numbering.)

## Rule behaviour fixed in code (not editable in the rulebook)

Some thresholds and word lists are part of the check code rather than the YAML. They are listed here
so it is clear where to look if one of them needs changing:

- `typography.py:9` — fonts ignored by the same-family rule (`symbol`, `wingdings`, `webdings`, `cambria math`, `emoji`, `dingbat`).
- `typography.py:46` — a run is "the whole paragraph" when it covers 90% or more of its letters.
- `typography.py:103-108` — heading-size outlier check needs at least 3 headings of that level and a majority size.
- `captions.py:8-12` — caption mention patterns and roman numerals.
- `captions.py:61` — a range like "Figures 2.1 to 2.5" is expanded only when under 30 numbers.
- `captions.py:70` — captions in `contents`, `front_matter` and `appendix` scopes are ignored.
- `captions.py:78` / `chapters.py:56` / `chapters.py:105` — fallback scope when no chapters exist (`cover` included).
- `chapters.py:13-16` — first-person pronoun exceptions ("Phase I", "I/O", etc.) and quoted-text stripping.
- `tables.py:6` — table-border rule applies to `chapters` and `appendix` tables (layout tables excluded).
- `equations.py:50` — equation number counts as right-aligned within 12 pt of the right margin.
- `cover.py:7-11` — recognised month names, batch-range pattern, roll-number pattern.
- `cover.py:31` — a batch range must span 2 to 6 years.
- `cover.py:58` — a cover/certificate date must be on a line of 30 characters or fewer.
- `references.py:7-10` — numeric citation pattern `[n]` and author-year pattern.
- `references.py:55` — a numeric citation range is expanded only when under 30 numbers.
- `pages.py:50`, `pages.py:59`, `pages.py:62` — roman numeral pattern `[ivxl]+`.
- `loader.py:48-57` — rulebook loading rejects unknown check names, unknown parameters, missing parameters, and wrong parameter types.
