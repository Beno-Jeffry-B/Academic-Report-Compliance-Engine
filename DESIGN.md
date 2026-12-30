# Internship Report Checker — Design Document

**Date:** 2026-12-22
**Status:** Draft in progress. Sections are added one at a time, each after review.

---

## Section 1: The Problem

Every semester, around 160 students from the 7th and 10th semesters complete six-month industry
internships and submit a detailed report of 40 to 50 pages describing the work they did. These
reports must follow a common format — consistent fonts and margins, a prescribed set of sections,
correctly numbered figures and tables, an index whose page numbers are actually correct, and
properly referenced sources — and every single report has to be checked before it is accepted.
Each faculty member supervises at least four students and currently performs this check by hand,
page by page, inside a single one-week correction window at the end of the semester. The result is
that faculty spend their scarcest week hunting for wrong fonts and mismatched page numbers — work a
computer can do faster and more reliably than any person — while the part that genuinely requires
their expertise, judging whether a student's account of their industry work is any good, receives
whatever time is left over. The goal of this system is to hand the mechanical checking to software,
so that faculty attention goes to content rather than formatting, and so that every student is held
to the same standard, applied the same way.

---

## Section 2: The Technical Plan

### What this first release does, and does not do

**It does:**

- Check every submitted report against the department's formatting and structure rules, automatically.
- Let students check their own work privately, as often as they like, from the first day of the semester.
- Give faculty a place to read the report, comment on specific passages, see what changed between
  versions, and give final approval.
- Keep the rules editable by an administrator, without anyone writing or changing code.
- Run entirely on the department's own server.

**It does not:**

- Judge the quality, accuracy or depth of what the student wrote. All content judgment stays with the
  faculty member.
- Correct anything automatically. It reports what is wrong; the student makes the change.
- Block a student from submitting, or override a faculty member's decision. A faculty member can
  always approve a report regardless of what the checker says.
- Detect plagiarism or copied content.
- Store the signed copy returned by the external examiner.

Software that reads the content and points faculty at sections worth a closer look is a planned later
addition. It is **not** part of this release, nothing in this release depends on it, and faculty should
not be told to expect it in the first semester the system is used.

### The shape of the system

One website, three kinds of user, and a single checking engine behind all of them — running entirely on
the department's own server, so no student's report and no company's confidential material ever leaves
the building.

Students use the site throughout the semester to check their own work in private. Faculty use it during
the review window to read reports, leave comments, and give final approval. An administrator sets up
each semester's cohort and maintains the formatting rules. Everything they do passes through one
pipeline: it reads a submitted report, compares it against the department's rules, and produces a list
of findings, each pointing at a specific place on a specific page.

```
     STUDENT                     FACULTY                      ADMIN
  checks own work,          reads the report,            sets the rules,
  submits, revises          comments, approves         assigns students
       │                           │                           │
       └───────────────┬───────────┴─────────────┬─────────────┘
                       │                         │
          ┌────────────▼─────────────────────────▼────────────┐
          │                 Web application                   │
          │     accounts · semesters · student assignments    │
          └────────────┬─────────────────────────┬────────────┘
                       │                         │
       ┌───────────────▼───────────────┐   ┌─────▼──────────────────┐
       │        DOCUMENT READER        │   │       RULEBOOK         │
       │                               │   │                        │
       │  Word file ──▶ formatting     │   │  the department's      │
       │  PDF       ──▶ page layout    │◀──│  formatting rules,     │
       │  match both ─▶ structure      │   │  versioned and frozen  │
       │                               │   │  for each semester     │
       └───────────────┬───────────────┘   └────────────────────────┘
                       │
       ┌───────────────▼───────────────┐
       │         RULE CHECKER          │
       │  compares what the document   │
       │  is against what it should be │
       └───────────────┬───────────────┘
                       │
       ┌───────────────▼───────────────┐   ┌────────────────────────┐
       │           FINDINGS            │   │   CONTENT ANALYSIS     │
       │  grouped into a readable      │◀╌╌│  (later — same output, │
       │  report, each pointing at a   │   │   runs on our own      │
       │  page and a paragraph         │   │   hardware)            │
       └───────────────┬───────────────┘   └────────────────────────┘
                       │
       ┌───────────────▼─────────────────────────────────────────────┐
       │  STORAGE                                                    │
       │  records: students, versions, findings, comments            │
       │  documents: kept only while a semester's review is open     │
       └─────────────────────────────────────────────────────────────┘

                 Everything above runs on the department server.
```

### 1. The Document Reader

The reader takes two files from the student: their Word document, and a PDF they export from Word
themselves.

**The Word file is the authority on formatting.** It records exactly what font, size, spacing,
indentation and margin applies to every paragraph — and, crucially, whether each of those came from a
proper Word style or was applied by hand. None of this is guesswork; it is read directly out of the
file, exactly, every time.

**The PDF is the authority on page layout.** It answers the one question the Word file cannot answer
reliably: what is actually on which page. Where page breaks fall depends on the version of Word, the
fonts installed on the machine, and other local details, so our server cannot faithfully reproduce the
student's pagination on its own. By using the PDF the student exported from their own copy of Word, we
see exactly the pages they see — and exactly the pages the external examiner will see. This is what
makes checking the index possible at all.

**The reader's third job is to match the two files against each other**, word by word. One mechanism,
three benefits: it proves the Word file and the PDF are the same document, so a student cannot correct
one and submit the other; it gives every paragraph a real page number; and it gives every finding a
precise location we can show on screen.

Finally, the reader works out the report's **structure** — which paragraphs are chapter headings, where
the front matter ends and the body begins, which text is a figure caption, which section is the
bibliography. When a student has used Word's heading styles, this is simply read from the file. When
they have formatted headings by hand, which is common because most students start from a senior's
document rather than a blank template, the reader falls back on other evidence the file still contains:
hidden markers that Word leaves behind wherever an index was generated, numbering prefixes such as
"4.2", and the list of expected section titles taken from the rulebook itself.

### 2. The Rulebook

The department's formatting rules live in configuration, not inside the program. Each rule records four
things: what kind of check it is, where in the document it applies, what the expected value is, and how
serious a violation is.

Two properties of the rulebook matter more than anything else in this design.

**A rule knows where it applies.** A report is not a uniform object — a cover page, a scanned
supervisor's certificate, body text, a figure caption, a block of code and the bibliography are all
different kinds of material, and a rule written for body text is simply wrong when applied to a scanned
certificate. Treating the document as five or six distinct regions is what prevents the system from
generating a flood of nonsense findings that nobody can act on.

**The rulebook is versioned, and frozen when a submission window opens.** A student who passed a check
on Monday cannot be failed on Wednesday because someone adjusted a rule in between. Every check that
the system ever runs records which version of the rulebook judged it.

Taken together, these mean that changing a margin from one inch to one and a quarter is an
administrator editing a value — not a programmer changing code and redeploying. That is the single most
important property for the system surviving past the people who built it.

### 3. The Rule Checker

The checker compares the facts gathered by the reader against the rules in the rulebook. Each rule
produces zero or more findings, and every finding records what was expected, what was actually found,
and exactly where.

One principle governs it: **the system only blocks a student over things it can prove.** Facts read
exactly from the Word file — fonts, sizes, margins, spacing, where a caption sits relative to its
figure — are certain, and a failure there is a genuine failure. Anything that depends on the reader
having *worked out* the structure produces a warning, or an explicit "this check could not be run,"
rather than a block. A student is never penalised for something the system was unsure about; instead
they are told plainly what prevented the check and what to do about it.

Because the checker deals only in fixed rules and measured facts, the same document always produces the
same result. That predictability is the whole reason the formatting layer can be trusted to gate a
submission at all.

### 4. The Findings Report

A list of forty findings is a log, not a report. The same engine that produces findings also arranges
them for human reading.

Findings are **grouped by rule**, so twelve captions in the wrong position read as one problem with
twelve locations rather than twelve separate problems. Where many findings share a single underlying
cause — nine wrongly-formatted headings because the student never used heading styles at all — the
report says so, and presents the cause above the symptoms. And the list is **ordered by what unblocks
the most**, so a student fixing things from the top down does the highest-value work first rather than
wandering through the document page by page.

### 5. The Practice Area

The same reader, the same rulebook and the same checker, with recording switched off.

From the first day of the semester, a student can upload their draft as often as they like and see
exactly what is wrong with it. Nothing is submitted, no faculty member sees it, and the uploaded files
are discarded as soon as the report is produced — which also means months of confidential company
material never accumulate on the server.

This is a small amount of extra work and the single biggest improvement to the process. A student who
has been checking since the second month arrives at the deadline already formatting-clean, which means
the review week can be spent on content — the thing it was always supposed to be for.

### 6. The Review Workspace

Faculty read the student's own PDF in the browser, select a passage, and attach a comment to it.
Comments are anchored to the *text* rather than to a position on a page, which is what allows them to
survive the student rewriting and re-uploading the document.

When a new version arrives, the system shows each faculty member what changed in the exact place they
commented. It does not try to decide whether the student actually addressed the comment — that is a
judgment about content, and content judgment belongs to the faculty member. It simply puts the change
in front of them so the decision takes seconds. Comments whose text the student deleted entirely are
flagged rather than lost.

The faculty member approves when they are satisfied, and can reopen a report afterwards if the external
examiner sends corrections back.

### 7. Storage

Three tiers, with different lifetimes:

- **Practice-area uploads** are never stored at all.
- **Submitted versions** are kept while that semester's review is open, because comparing versions and
  tracking comments depends on them, and are cleared when the semester closes.
- **The final approved report** is kept indefinitely, so previous years remain available to anyone who
  wants to look.

### 8. Room for content analysis later

The first release judges formatting only; faculty continue to judge content themselves. But the system
is built so that a later content-analysis layer — software that points a faculty member at sections
worth a closer look — produces findings in exactly the same form as the formatting checks, and
therefore inherits the grouping, the page anchoring, and the review workspace without any of it being
rebuilt. It would run on the department's own hardware, like everything else, so reports still never
leave the server.

### Why it is arranged this way

Every significant decision in this design follows from one rule: **the machine judges only what it can
prove, and everything else goes to a human — with the system's job being to put them on the right
page.** That is why formatting and content are separated, why the rulebook is frozen, why uncertain
structure produces warnings instead of failures, why the system shows faculty a change rather than
deciding what it means, and why a faculty member can always approve a report regardless of what the
checker says.

---

## Section 3: Alternatives Considered and Rejected

This section records the designs we examined and chose not to build, and why. It exists for two
reasons: so that nobody re-opens a settled question without new information, and so that if
circumstances change — different hardware, a different policy on cloud services, a different amount of
time — whoever reads this can see exactly which reasoning no longer applies.

### How the document is read

**Accepting only a PDF.** Rejected because a PDF describes how text was *drawn*, not how it was
*defined*. Fonts, styles, margins and the distinction between a real heading and a hand-bolded line are
either absent or must be reconstructed by guesswork. Most of the rulebook becomes unverifiable.

**Accepting only a Word file.** Rejected because the Word file cannot tell us what is on which page.
Page breaks depend on the version of Word, the fonts installed, and local settings, so the index check
— one of the most frequent mistakes in these reports — cannot be performed from the Word file alone.

**Accepting either file, at the student's choice.** Rejected because two files of the same report can
diverge. A student could correct the Word file, export a PDF from an earlier state, and the system's
verdict would describe a document nobody actually submitted.

**Re-rendering the Word file on our server to work out pagination.** This was the obvious way to get
page numbers without asking for a second file. Rejected because server-side rendering does not
reproduce Word's layout exactly — the dominant cause is font substitution, which shifts line breaks and
therefore page boundaries. A drift of one or two pages would make the index check report mismatches
that are not real, and it would do so for the entire cohort at once, destroying trust in the system in
its first hour of use.

> **Instead:** both files are required on submission, and the system matches them against each other
> word by word. The Word file is the authority on formatting, the student's own PDF is the authority on
> pagination, and the match proves they are the same document.

### How the rules are defined

**An administrator writes rules in plain English, which the software interprets.** This was the
original plan and it is the single largest change made during design. Rejected because a rule
interpreted by language-understanding software is re-interpreted on every run: the same document can
pass on Monday and fail on Wednesday with nothing changed. In a system that gates a student's
submission, that is not a rough edge — it removes the only property that justifies letting software
gate anything.

**A general rule-authoring system that can express any new kind of check without programming.**
Rejected as unachievable in the honest sense: a setting can only exist for a check that has been built.
The administrator chooses values within a space the software defines; pretending otherwise would have
produced a system that silently failed to enforce rules someone believed they had created.

> **Instead:** a fixed catalogue of roughly fifteen check types, each with configurable values, scopes
> and severities. Changing a margin, a font, a required section or where a rule applies is
> configuration, not code. For rules the catalogue cannot express, a request goes into a visible
> backlog for a developer. If plain-English authoring is ever added, it will run at *authoring* time —
> proposing a structured rule that a human reviews and freezes — never while judging a student's
> document.

### How the document's structure is identified

**Using a language or machine-learning model to recognise headings and sections.** Rejected for the
same reason as plain-English rules: it puts an unpredictable judgment inside the layer that blocks
submissions. A classifier that is right 96% of the time still misreads a few headings in every 50-page
report, which means the same document gets different verdicts on different runs. It is also
unexplainable — it cannot tell a student *why* a paragraph was treated as a heading, and in a system
that gates a submission, being able to show your working is worth more than a few points of accuracy.

> **Instead:** structure is read from exact evidence in the file — Word heading styles, outline levels,
> the hidden markers Word leaves at every heading when an index is generated, numbering prefixes, and
> the list of expected section titles from the rulebook. Where that evidence is insufficient, the
> affected checks are reported as "could not be run" and the underlying cause is surfaced. Inferred
> structure never produces a failure.

### How formatting review and content review relate

**A sequential gate: the student must pass formatting before a faculty member reads the report.** This
was the original flow. Rejected because it makes the bottleneck worse rather than better. In a one-week
window, students would spend days correcting formatting and every report would reach faculty on day
six — whereas today a faculty member can at least begin reading on day one. The design would have
optimised the cheap half of the process by compressing the expensive half.

> **Instead:** formatting and content are independent tracks running in parallel, converging at a
> single approval gate owned by the faculty member. And because the practice area lets students check
> formatting from the first day of the semester, most of the formatting work now happens before the
> window opens at all.

### How the system talks about content quality

**A content quality score, shown to faculty only.** Rejected on three grounds. It anchors the reader —
once a faculty member has seen "Section 4: very poor," they read that section hunting for confirmation,
and the failure mode is not that they ignore the software but that they agree with it. It leaks — a
student asks why, a faculty member explains, and a faculty-only verdict becomes a judgment delivered to
the student with no process behind it. And it is unanchored — "poor" compared to what? Without a stated
rubric the number means nothing while looking authoritative.

> **Instead:** when content analysis is eventually built, it will produce *verifiable pointers* rather
> than scores — statements a faculty member can confirm by looking, such as a section's length against
> the cohort median, citations in the text with no matching reference, or a results section containing
> no numbers. Evidence invites checking; a number demands trust. In the first release there is no
> content layer at all.

### How mistakes and disagreements are handled

**A formal appeals process with accept/dismiss verdicts.** Rejected in favour of something lighter, for
two distinct reasons. For formatting checks there is usually nothing to argue about — a margin either
is or is not the required width — and where a student does have a legitimate case, the cause is almost
always that the rule was applied somewhere it shouldn't have been. For faculty comments, a formal
appeal institutionalises a logged dispute between a student and the person evaluating them, adjudicated
by that same person, and it adds work in the one week when faculty have none.

**Handling a mistaken rule through per-student appeals.** Rejected because it misdiagnoses the problem.
A rule applied by fixed logic does not fail one student — it fails dozens. An appeals queue would
process the same error eighty times, slowly, during the worst week of the semester.

**Blocking submission when checks fail.** Rejected because a formatting check must never be able to
cost a student a degree requirement, and because no system should be able to put a person in a state
that no human can release them from.

> **Instead:** three mechanisms replace the appeals process. Rules carry *scopes*, so the certificate
> page is not judged by body-text rules in the first place. An administrator sees a live dashboard of
> how many students each rule is failing, and can demote a suspect rule to a warning with one click —
> unblocking everyone at once, within the hour. Individual cases are handled by a per-finding exception
> granted by the faculty member. And underneath all of it, a faculty member can always approve a report
> regardless of what the checker says; the software never has the last word. Disagreements about
> content are handled as comment threads, which is what they are — a conversation, not an arbitration.

### How we verify that comments were addressed

**Having the software infer, from the changes between versions, whether a comment was addressed.**
Rejected because it collapses into one of two bad outcomes. Either it checks only that the text in that
region changed — which a student satisfies with a cosmetic edit — or it judges whether an edit
genuinely responds to the comment, which is content judgment and therefore not the software's job.

**Having the student mark comments as addressed.** Rejected as self-reporting with no verification.

**Letting faculty close all comments at once, without restriction.** Rejected because it is precisely
the rubber stamp the review loop exists to prevent.

> **Instead:** the system *presents* rather than decides. For each comment it shows the faculty member
> exactly what changed in the passage they commented on, and the decision takes seconds. Comments can
> be closed in bulk only where the commented passage actually changed; comments where nothing changed —
> the ones that matter — must be closed individually.

### Where the software runs

**Using a cloud language-model service for content analysis.** Rejected. These reports describe work
performed inside real companies, and some students are bound by confidentiality agreements. Sending
every report to an external provider is a decision for the department and not for a project team, and
the safe answer is not to need the decision at all.

> **Instead:** everything runs on the department's own server, including any future content analysis,
> which will use local hardware. No report leaves the building.

### What the tool does to documents

**Automatically repairing formatting and returning a corrected document.** Considered seriously,
because for a large class of problems — body font, margins, spacing, caption position — the software
could simply fix them, and this would collapse several rounds of correction into one. Rejected on the
principle that the system should not modify a student's own work. The accepted cost is that students
perform more corrections by hand, and therefore need more attempts; the practice area is what makes
that cost bearable, since those attempts now happen over months rather than inside the review week.

### How faculty annotate the report

**Faculty download the Word file, use Word's own commenting feature, and upload it back.** Not chosen,
but deliberately kept in reserve. It is far cheaper to build, and faculty already know how to use it.
We chose in-browser reading and commenting because it keeps comment threads, resolution states and
version comparison as first-class parts of the system rather than something reconstructed from a file.
However, the in-browser reader is the largest single piece of this build, so the Word round-trip
remains the documented fallback if that work runs late, and the system is structured so comments can
arrive either way.

### What we keep

**Keeping every uploaded version indefinitely**, and its opposite, **deleting all but the final version
shortly after approval**, were both rejected. The first accumulates material that nobody will ever
read, including confidential company content. The second destroys the records that version comparison
and comment tracking depend on while a review is still open.

> **Instead:** practice-area uploads are never stored; submitted versions live until the semester's
> review closes; the final approved report is kept indefinitely.

### Cheaper alternatives to building anything

These deserve recording because they will be raised, and because they are not wrong — they are simply
insufficient.

**Issue a proper Word template and build nothing.** A styled template would prevent a significant share
of the errors at source, and it is recommended regardless of this project. Rejected as a complete
solution because students work from previous students' documents rather than from a template, and
because no template prevents the errors that arise later — a stale index, an unreferenced figure, a
missing citation. Every report still has to be checked.

**Move the draft deadline earlier and leave the process manual.** Also genuinely useful, and also not
sufficient: more time does not make a faculty member's manual page-by-page formatting check any less
tedious or any more consistent. In practice the practice area achieves most of the same relief, since
students begin correcting formatting months before the deadline rather than days after it.

### Deliberately out of scope

**Plagiarism or similarity detection.** Technically within reach — the system will accumulate an
archive of approved reports — but it is a different product with real policy consequences, and it
should be adopted by an explicit departmental decision rather than appearing as a side effect of a
formatting checker.

**Treating the external examiner as a user of the system.** The examiner receives the report by email
and signs it there. We do not model them, and we do not store the signed copy; the system's
responsibility ends at faculty approval.

**Detecting content copied from a senior's report.** Narrowly, the system will flag *residual identity*
— a previous student's name or company surviving in a header, or an academic year that doesn't match —
because that is exact string matching against records we already hold. Judging whether the substance
was copied is not attempted.

---

## Section 4: Detailed Implementation

### 4.0 Assumptions this plan rests on

**There is no existing code.** The repository holds `FINDINGS.md`, `FINDINGS_2.md`, `DESIGN.md` and
`.gitignore`. Every file listed below is new, except the two noted in §4.8.

**The stack has not been agreed.** This plan assumes:

| Layer | Choice | Why | Swappable? |
|---|---|---|---|
| Pipeline language | **Python** | The Word and PDF ecosystems live here (`python-docx`, `lxml`, `PyMuPDF`), and the later content layer will want Python for local model serving. | **No.** Choosing otherwise means writing the OOXML handling yourself. |
| Web framework | **Django** | Gives authentication, roles, an ORM with migrations, roster CRUD and a usable built-in admin out of the box — which for a small team with five months removes weeks of scaffolding. Keeping the web layer in Python also avoids a second language in the project. | Yes. FastAPI works; you then build the admin screens yourself. |
| Database | **PostgreSQL** | Nothing exotic is needed; this is the default that won't surprise anyone maintaining it later. | Yes. |
| Background jobs | **Celery + Redis** | Checks must not run inside a web request, and the content layer will later need a real queue. | Yes. |
| Faculty reader | **PDF.js** inside an otherwise server-rendered app | The review workspace is the one genuinely interactive screen. Making *only* that page JavaScript-heavy, rather than building a full single-page application, is the cheapest route to the largest piece of UI in the project. | Yes, but see §4.7. |

**One structural rule matters more than any of the above:** the document pipeline is a standalone
Python package with no web dependencies, and the Django application imports it. This is what allows
months 1 and 2 to be validated against real documents with no user interface in existence, and it is
the one boundary that should not be compromised.

**On enumeration.** The pipeline files below are real design decisions — each one exists because a
boundary belongs there. The Django files are partly conventional; exact names will drift as the apps
are built. Files marked ★ are load-bearing: their boundaries are part of the design, and moving them
changes it.

### 4.1 Repository layout

```
report_check/
├── DESIGN.md                      ← changed
├── FINDINGS.md                    ← unchanged
├── FINDINGS_2.md                  ← unchanged
├── README.md
├── .gitignore                     ← changed
├── pyproject.toml
├── docker-compose.yml
├── Dockerfile
│
├── rulebooks/
│   ├── schema.json
│   └── 2027-odd-v1.yaml
│
├── corpus/
│   ├── README.md
│   ├── expectations.yaml
│   └── documents/                 (git-ignored)
│
├── src/reportcheck/               ← the pipeline — no web dependencies
│   ├── reader/
│   ├── rules/
│   ├── report/
│   ├── diffing/
│   └── cli.py
│
├── tests/
│
└── web/                           ← the Django project
    ├── manage.py
    ├── config/
    ├── accounts/
    ├── cohorts/
    ├── submissions/
    ├── practice/
    ├── checking/
    ├── review/
    ├── rulebook/
    ├── notifications/
    ├── templates/
    └── static/
```

### 4.2 The pipeline package — `src/reportcheck/`

#### `reader/` — turning two files into facts

| File | Why it exists |
|---|---|
| ★ `model.py` | Defines the normalised document: `Paragraph`, `Run`, `Table`, `Figure`, `Caption`, `Field`, `Bookmark`, `SectionProperties`, each carrying resolved formatting, outline level, numbering, page number, bounding box and scope. **Everything downstream depends only on this.** The parser can be rewritten without touching a single rule. |
| `docx_parser.py` | Reads the Word file into the model. Uses `python-docx` where it suffices and drops to raw XML via `lxml` where it doesn't — bookmarks, outline levels and cached field results are not exposed by the high-level library, and we need all three. |
| ★ `style_resolver.py` | Resolves each property through document defaults → style chain → numbering → direct formatting, **recording which layer supplied the value**. Separate because this is the subtlest logic in the system and the sole source of hand-formatting detection, which underpins the root-cause reporting. |
| `pdf_parser.py` | Extracts per-page text with coordinates via PyMuPDF, and filters out running headers and footers by position so they don't corrupt the alignment. |
| ★ `aligner.py` | Matches the Word token stream against the PDF token stream. Produces the mismatch verdict, the page number for every paragraph, and the bounding boxes. **The highest-risk component in the project**, isolated here so it can be tested and measured on its own in week one. |
| ★ `structure.py` | Identifies headings and section boundaries via an explicit evidence ladder — heading styles, outline levels, `_Toc` bookmarks left by Word's index generation, numbering prefixes, expected section titles, then heuristics — and returns both the structure and *which evidence produced it*. That evidence record is what lets the checker refuse to block on uncertain structure. |
| `scopes.py` | Assigns every paragraph exactly one scope (front matter, body, caption, code listing, appendix, bibliography). Separate from `structure.py` because scope rules are policy and heading detection is mechanics. |
| `errors.py` | Typed failures — corrupt file, unreadable PDF, mismatched pair — so the web layer can show a sensible message rather than a stack trace. |

#### `rules/` — turning facts into findings

| File | Why it exists |
|---|---|
| ★ `base.py` | The `Check` protocol (`applies_to(scope)`, `run(document, params) -> [Finding]`) and the `Finding` dataclass with `source`, `confidence`, `severity`, `anchor`, `observed`, `expected`. **This is the seam for the future content layer** — a content check is just another `Check` producing `Finding`s with `source="model"`. |
| `registry.py` | Maps check-type names to implementations. The administrator's configuration can only reference what is registered, which is what makes config editing safe. |
| ★ `loader.py` | Loads a rulebook YAML file, validates it against `rulebooks/schema.json`, and rejects unknown check types, impossible parameters and undefined scopes **before** anything runs. The guard that stops a typo in a config file from silently disabling a rule. |
| `scoping.py` | Filters which paragraphs a rule sees. One implementation, so scope semantics can't drift between checks. |

#### `rules/checks/` — one file per check type

Each file implements one catalogue entry. Separate files because they are independently testable,
independently reviewable with faculty, and new ones must be addable without touching existing ones.

| File | Check |
|---|---|
| `text_style.py` | Font family, size, weight, colour on a scope |
| `paragraph_format.py` | Alignment, line spacing, indentation, spacing before/after |
| `page_setup.py` | Margins, page size, orientation, per document section |
| `required_sections.py` | Required sections present, in order, at the right depth |
| `heading_conformance.py` | Headings use defined styles; depth limits |
| `numbering.py` | Chapter and section numbering format and continuity |
| `captions.py` | Caption presence, position relative to the object, numbering scheme and continuity |
| `cross_references.py` | Every figure and table referenced in nearby body text |
| `toc_consistency.py` | Index entries match headings, and page numbers match real pages |
| `list_of_figures.py` | Figure and table lists match the body |
| `page_numbering.py` | Numbering style and position per scope |
| `citations.py` | In-text citations reconciled against the bibliography, both directions |
| `length_bounds.py` | Word and page bounds per scope or named section |
| `required_artifacts.py` | Cover page fields, logo image present, declaration, certificate |
| ★ `residual_content.py` | Prior students' names, companies, mismatched academic years, document metadata authored by someone else, Word's broken-reference errors, leftover placeholders. Load-bearing because it is the only check that reads from institutional records rather than from the document alone. |

#### `report/`, `diffing/`, `cli.py`

| File | Why it exists |
|---|---|
| `report/grouping.py` | Turns raw findings into grouped, ordered output. Separate from checking so the report can be redesigned without touching rule logic. |
| ★ `report/root_causes.py` | Detects that many findings share one cause and re-parents them. The difference between "40 problems" and "6 decisions". |
| `diffing/text_diff.py` | Paragraph-level comparison between two versions, plus the whole-document text hash that identifies a formatting-only change. |
| ★ `diffing/reanchor.py` | Relocates a faculty comment into a new version by fuzzy-matching its text fingerprint; classifies the result as relocated, unchanged, or orphaned. Everything in the review loop depends on this working. |
| ★ `cli.py` | `reportcheck check report.docx report.pdf --rulebook 2027-odd-v1.yaml`. **The most important file in the first two months** — it is how the engine is validated against real documents before any web application exists. |

### 4.3 Rulebooks and the validation corpus

| File | Why it exists |
|---|---|
| ★ `rulebooks/schema.json` | The formal definition of a valid rule. Makes rulebooks machine-checkable and gives the administrator's editor something to validate against. |
| `rulebooks/2027-odd-v1.yaml` | The first ratified rulebook, derived from the approved documents. Version-controlled, because the question "what were we enforcing last March?" must be answerable. |
| `corpus/README.md` | How to obtain and place the approved documents, and the rule that they are never committed. |
| `corpus/expectations.yaml` | For each corpus document, the expected outcome — approved documents should produce no blocking findings. |
| `corpus/documents/` | Git-ignored. Real student work does not go into version control. |

### 4.4 Tests

| File | Why it exists |
|---|---|
| `tests/fixtures/` | Small, purpose-built Word and PDF files, each exhibiting exactly one defect. Hand-made so each check can be tested in isolation. |
| `tests/test_reader/test_style_resolver.py` | Verifies formatting provenance — the distinction between a styled heading and a bolded paragraph. |
| ★ `tests/test_reader/test_aligner.py` | Measures alignment accuracy and page-number correctness against known documents. **This is the spike that must run in week one**; if it fails, the input-format decision changes. |
| `tests/test_reader/test_structure.py` | Tests the evidence ladder, including the case where no styles exist at all. |
| `tests/test_rules/test_<check>.py` | One per check type. |
| ★ `tests/test_corpus.py` | Runs a full rulebook against every approved document and asserts no blocking findings. **This is the gate that a rulebook must pass before it can be published**, and the mechanism that answers "how do we know a rule is right?". |

### 4.5 The Django application — `web/`

#### `config/`

| File | Why |
|---|---|
| `settings/base.py`, `dev.py`, `prod.py` | Split because the production server is on-premises with real student data; development settings must never reach it. |
| `urls.py`, `wsgi.py`, `asgi.py` | Standard entry points. |
| `celery.py` | Registers the background worker. |

#### `accounts/`

| File | Why |
|---|---|
| `models.py` | A user with a role — student, faculty, administrator. Role drives every access decision in the system. |
| `auth_backends.py` | Institutional sign-in if the college has it; seeded accounts otherwise. Isolated so the choice can be made late. |
| `views.py`, `urls.py`, `admin.py`, `migrations/` | Sign-in, profile, administrative access. |

#### `cohorts/`

| File | Why |
|---|---|
| ★ `models.py` | `Cycle` (a submission window with its deadlines and its **frozen rulebook version**), `StudentProfile`, `FacultyAssignment`. The cycle is the organising object for the entire system — access, retention and rule freezing all key off it. |
| `services/roster_import.py` | Imports the semester's roster from a spreadsheet. Separate from views because it will be re-run and debugged repeatedly. |
| `views.py`, `urls.py`, `admin.py`, `migrations/` | Administrator screens for cohort setup and assignment. |

#### `submissions/`

| File | Why |
|---|---|
| ★ `models.py` | `Submission` (one per student per cycle) and `Version` (one per upload pair), with the state fields for both tracks and the approval record. The authoritative state of every report. |
| `storage.py` | Where files live on disk, and the access rules. Isolated so retention can be enforced in exactly one place. |
| ★ `tasks/retention.py` | Purges submitted versions when a cycle closes, keeping only approved reports. The three-tier retention policy, in code, running on a schedule — because a policy nobody implements is a policy that doesn't exist. |
| `forms.py` | Upload handling: both files required, size and type validation. |
| `views.py`, `urls.py`, `admin.py`, `migrations/` | Upload, version history, download. |

#### `practice/`

| File | Why |
|---|---|
| ★ `views.py` | The self-check workspace. Its own app, deliberately, so that **the "never persist" rule is enforced by the code path itself** rather than by a flag someone can get wrong. |
| `services.py` | Runs the pipeline in a temporary directory and deletes it. Optionally records counts only. |
| `urls.py`, `templates/` | The student's private checking page. |

#### `checking/`

| File | Why |
|---|---|
| ★ `models.py` | `CheckRun` (which version, which rulebook version, when) and `Finding` (mirroring the pipeline dataclass, including `source` and `confidence` so content findings fit without a migration later). |
| ★ `tasks.py` | The Celery job that runs the pipeline. The seam where content analysis is added as a second, slower stage. |
| `services/exceptions.py` | Per-finding waivers requested by a student and granted by a faculty member, with the reason recorded. |
| `views.py`, `urls.py`, `migrations/` | The student's findings report. |

#### `review/`

| File | Why |
|---|---|
| ★ `models.py` | `Comment`, `CommentThread`, `Anchor` (paragraph index, character range, text fingerprint, page, box), `Approval` as an **event rather than a flag**, so a report can be reopened after the external examiner without the history becoming incoherent. |
| ★ `services/anchoring.py` | Calls `diffing/reanchor.py` on each new version and updates every comment's anchor and changed/orphaned status. |
| ★ `services/approval.py` | The approval gate: every comment terminal, every blocking finding resolved or waived, or an explicit recorded override. The single place where "can this be approved?" is decided. |
| `views.py`, `urls.py`, `migrations/`, `templates/` | The faculty workspace, the comparison view, the approval screen. |

#### `rulebook/`

| File | Why |
|---|---|
| ★ `models.py` | `Rulebook` (versioned, with publication state) and `Rule` rows. Versioning lives in the database because a cycle must pin one. |
| ★ `services/publishing.py` | Runs a draft rulebook against the corpus and blocks publication on new failures against previously approved documents, unless each is explicitly acknowledged. |
| ★ `views/health.py` | The cohort dashboard — failure rate per rule, live — and the one-click demotion of a rule to a warning. **The operational safety net for a bad rule**, and the reason no appeals queue is needed. |
| `views/editor.py`, `forms.py`, `urls.py`, `migrations/`, `templates/` | The administrator's rule configuration screens. |

#### `notifications/`

| File | Why |
|---|---|
| `models.py` | Notification records and per-user preferences. |
| `tasks.py` | Digest emails rather than one per event, because students are remote and per-comment mail trains people to filter you. |
| `templates/email/` | Message bodies. |

#### `templates/` and `static/`

| File | Why |
|---|---|
| `templates/base.html`, partials | Shared layout. |
| ★ `static/js/reader.js` | PDF.js, text-layer selection, comment overlay, version comparison. **The single largest front-end file in the project** and the main reason the Word round-trip fallback is documented in Section 3. |
| `static/js/findings.js` | Grouping and expansion in the student report. |
| `static/css/app.css` | Styling. |

### 4.6 Build order

Each stage ends with a test that must pass before the next begins.

| Stage | Weeks | Builds | Done when |
|---|---|---|---|
| **0. Rulebook archaeology** | 1–3 | No code. Fifteen approved documents collected; candidate rules derived by measurement; one ratification session; a named owner. | A signed-off rule list exists. |
| **1. The reader** | 3–7 | `reader/`, `cli.py`, reader tests. | The CLI reads all fifteen documents and reports correct page numbers for every heading. **The aligner spike happens in week one of this stage, not at the end.** |
| **2. Rules and rulebook** | 7–11 | `rules/`, `rulebooks/`, `test_corpus.py`. | The full rulebook runs against all fifteen approved documents with no blocking findings. |
| **3. Report shaping** | 11–12 | `report/`. | A real document produces a grouped report with root causes identified. |
| **4. Web skeleton + practice area** | 12–17 | `config`, `accounts`, `cohorts`, `submissions`, `practice`, `checking`. | A student can log in and check their own document. **Releasable on its own.** |
| **5. Review workspace** | 17–21 | `review`, `diffing`, `reader.js`, approval and post-approval flow. | A faculty member can read, comment, see what changed, and approve. |
| **6. Administration** | 21–22 | `rulebook` editor, publishing gate, health dashboard, `notifications`. | An administrator can change a margin and publish without a developer. |
| **7. Dry run** | 22–24 | Nothing new. A mandated practice submission with real students. | Whatever it breaks is fixed. |

The ordering is deliberate: everything verifiable without a user interface is verified without one, and
the first thing real users touch is the piece needing no faculty cooperation.

### 4.7 The decision that could change this plan

If stage 5 is running late at week 19, switch the faculty track to the Word round-trip: faculty
download the document, comment using Word, upload it back, and `review/services/word_comments.py`
extracts the comments. That is roughly a week of work against four or more for the in-browser reader.
Deciding this at week 19 is a planned contingency; discovering it at week 23 is a crisis. The `Anchor`
and `Comment` models are designed so comments can arrive by either route.

### 4.8 Existing files

| File | Change | Why |
|---|---|---|
| `.gitignore` | **Changed** | Must exclude `corpus/documents/`, uploaded files, the virtual environment, local settings and any credentials. Real student work must never be committable. |
| `DESIGN.md` | **Changed** | This section is appended to it; it continues as the living design record. |
| `FINDINGS.md` | Unchanged | Historical. It records the pre-requirements position and should stay as written — several of its conclusions were revised, and the revision is visible precisely because it wasn't edited. |
| `FINDINGS_2.md` | Unchanged | Same. |
| `README.md` | **New** | How to install, run the CLI, run the tests and start the server. Without it, nothing here survives the current team's graduation. |

### 4.9 Not built in this release

No `src/reportcheck/content/` package exists yet. When it does, it adds checks implementing the same
`Check` protocol with `source="model"`, a section-level cache keyed on section text hashes so unchanged
sections are not re-analysed, and a second Celery queue bound to the GPU. Nothing in the files above
needs to change to accommodate it — which is the entire purpose of the `Finding` dataclass being
defined where it is.
