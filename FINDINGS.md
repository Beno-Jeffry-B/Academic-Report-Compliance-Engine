# Internship Report Checker — Initial Findings

**Date:** 2026-12-15
**Status:** Pre-requirements. Nothing is decided; this is input for the requirements meeting.

---

## 1. The main finding: most of this is not an AI problem

The pitch bundles everything under "leverage AI", but the checklist splits cleanly into two very
different kinds of work, and conflating them is the biggest risk to the project.

| | **Deterministic layer** | **Judgment layer** |
|---|---|---|
| Examples | Font family/size, margins, line spacing, heading hierarchy, page numbers, section order, caption numbering, TOC consistency, reference format, page count | Is the abstract actually an abstract? Is a section real content or filler? Are figures referenced in the text? Does the conclusion answer the objectives? |
| Tool | Plain code reading the file's XML | Local LLM |
| Accuracy | 100%, reproducible | Good-but-fallible, needs human sign-off |
| Cost | Milliseconds, no GPU | Seconds per report, GPU |
| Share of the faculty's pain | **~80%** | ~20% |

**Why this matters:**

1. **An LLM cannot see the font.** If you extract the text and hand it to a model, every piece of
   formatting information is already gone. To check the font you must parse the document structure
   with code first — and once you have `font.name == "Calibri"` in a variable, the check is an `if`
   statement, not a prompt. Asking a model to do it is strictly worse and slower.
2. **Deterministic findings are defensible.** "Page 14, paragraph 3: body text is Calibri 11pt,
   required Times New Roman 12pt" is something a faculty member can point at and a student cannot
   argue with. "The AI thinks your formatting looks off" is not auditable, and the first time it is
   wrong, faculty stop trusting the tool entirely.
3. **It de-risks the schedule.** The deterministic layer is buildable and demoable without the GPU
   server existing yet.

**Recommendation to pitch tomorrow:** rule engine first, LLM as a second-pass reviewer on top of it.
Not "an AI that reads reports".

---

## 2. Where the LLM genuinely earns its place

Worth being concrete here, because "AI" needs a real job description:

- **Section sanity** — a required section exists *and* contains substantive content, not `TODO`,
  `Lorem ipsum`, "Insert company description here", or three padding sentences.
- **Abstract quality** — reads as an abstract (problem → method → result), within word count, no
  citations, not just a restated title.
- **Cross-reference integrity** — every figure/table is actually referred to in the body text
  ("as shown in Fig. 3.2"), not just dropped in. Partly rule-based, partly judgment.
- **Internal consistency** — company name / mentor name / dates on the certificate page match what
  the body says; objectives stated in Ch.1 are the ones the conclusion addresses.
- **Language quality** — a short summary of grammar and register problems, with examples, rather
  than 400 individual squiggles.
- **Guideline → rules extraction (one-time, high value)** — feed it the official college guideline
  document and have it draft the machine-readable rule set. A human verifies it once. This saves
  doing it by hand for every department.

Deliberately *not* on this list: deciding whether the report passes. The tool produces findings;
faculty sign off.

---

## 3. Big open decision: `.docx` or PDF?

This single question changes the whole architecture, so it needs answering tomorrow.

- **`.docx`** gives full formatting fidelity — fonts, styles, spacing, margins, the lot — and makes
  auto-fix and in-document comments possible. **But `.docx` does not store where page breaks fall.**
  So page count, "page number at bottom centre", and "each chapter starts on a new page" cannot be
  checked reliably from `.docx` alone. Multiple existing thesis checkers hit this same wall.
- **PDF** gives true rendered geometry — real page count, real margins, real page numbers — but
  fonts get subsetted and renamed, and the style structure is gone.

**Proposed answer: require `.docx` submission, and have the tool convert it to PDF itself**
(LibreOffice headless) to run the page-geometry checks. Best of both, and the student only uploads
one file. Needs a check that the college's existing submission process allows mandating `.docx`
(if the official flow is "print and sign", the certificate/signature pages arrive as scans and need
their own handling).

---

## 4. Making it faculty-friendly (the actual product)

The time saving does not come from a cleverer checker. It comes from faculty never seeing a badly
formatted report in the first place.

**Flip the order: students self-check before submitting.**
A student-facing upload page that runs the same rule engine and returns findings in seconds means
the majority of format errors are fixed by the person who created them. Faculty then receive reports
that already pass format, and spend their time on the academic content — which is what they are
actually for. This is the single highest-leverage design decision and it costs nothing extra, since
it is the same engine behind a different door.

**For the faculty side:**

- **Comments inside the Word file, not a separate report.** Findings can be injected as native Word
  comments anchored to the exact paragraph. Faculty open the document in Word — which they already
  live in — and see margin comments where the problems are. Far better adoption than a PDF report
  they have to cross-reference by hand.
- **One batch view.** Drop a folder of 40 reports, get a table: student, status, blocker count.
  Traffic lights. Sort by worst. Faculty should never see a terminal.
- **Three severity tiers** — *Blocker* (fails submission), *Must fix*, *Advisory*. Advisories can be
  bulk-dismissed so the tool never nags about trivia.
- **Findings must be dismissible with a reason.** The rules will be wrong sometimes (a quoted block
  legitimately in a different font). If faculty can't override, they will stop using it.
- **One click to send findings back to the student.**
- **Rules as editable config, not code.** Guidelines change between departments and years. A HOD
  should be able to change `12pt` to `11pt` in a settings screen without a developer. Build this in
  from day one — it is painful to retrofit.

---

## 5. Suggested stack

Nothing here needs a cloud API.

**Rule engine (build first)**
- Python. `python-docx` for the document object model; drop to raw OOXML with `lxml` where
  `python-docx` is thin — notably `numbering.xml`, since list and heading numbering is not fully
  exposed by the library and needs resolving by hand.
- `PyMuPDF` for the rendered-PDF geometry pass.
- Rule definitions in YAML/JSON, versioned per department and academic year.

**LLM serving**
- **Dev: Ollama.** Trivial to set up, fine for one user.
- **Production: vLLM.** Red Hat's A100 benchmark had vLLM throughput rising with concurrency while
  Ollama stayed flat — a tuned Ollama peaked around 41 tok/s against vLLM's 793. Ollama defaults to
  4 parallel requests; it is built for single-user use.
- **Model:** depends entirely on the college GPU's VRAM, which we need to confirm. A 7–8B model
  (Qwen3-8B class) is likely enough for these tasks and runs comfortably on 16GB; a ~27–30B model
  needs ~24GB at 4-bit quantisation. Worth testing both on real reports before committing —
  benchmark rankings don't predict performance on this specific task.

**Scale reality check:** 160 reports × a few LLM calls each is a *small* workload. It is an
overnight batch job, not a live service. The GPU requirement is modest and the submission deadline
is known weeks in advance. A simple job queue (RQ, or even a SQLite job table) is sufficient —
no need for serious distributed infrastructure.

**Existing work worth reading before writing code** — several open-source thesis format checkers
already exist and are local-first with configurable JSON rules (`teng08/Checker`,
`mogiiee/thesis-er`, `wksudud/format-thesis-docx`). All are built around other universities' rules,
so none drops in directly, but they are a free map of which checks are easy and which are hard.

---

## 6. Scope risk to raise explicitly: AI-content detection

Faculty will almost certainly ask for "check if the student used ChatGPT". This needs pushing back
on, on the record, before it gets written into requirements.

AI-text detectors are unreliable and **specifically biased against non-native English writers**. The
Stanford study found detectors were near-perfect on essays by US-born students but flagged **61% of
TOEFL essays by non-native English students as AI-generated**. For a college where English is a
second language for most students, that is a false-accusation generator pointed at our own students.
Vanderbilt disabled Turnitin's detector for essentially this reason. Independent reviews find that
once you constrain false positives below 1%, most detectors stop catching anything.

**Recommendation:** do not ship an AI-written verdict. If the requirement is immovable, the most we
should do is surface passages for a human to *read*, with no score and no accusation attached.

**The defensible alternative, which is actually more useful:** check reports against *previous
years' reports from this college*. Report recycling between batches is a real, checkable problem,
the corpus already exists in-house, the matching is deterministic text similarity (no LLM needed),
and a match is concrete evidence rather than a probability. Worth proposing as a swap.

---

## 7. Questions for tomorrow

**Process**
1. What file format is submitted today — `.docx`, PDF, or printed? Can we mandate `.docx`?
2. Is there an existing submission system (LMS, portal, email, shared drive) to plug into, or is
   this greenfield?
3. Can students be made to self-check before submission, or must everything route through faculty?
4. What happens to a report that fails — returned to student, or faculty fixes it?
5. Are the signature/certificate pages scans?

**The checklist itself**
6. **Can we get the official guideline document?** This is the most important artifact. Everything
   is derived from it.
7. Can we get 3–5 real past reports — ideally a clean one, a messy one, and one that was rejected?
8. Do the rules differ between 7th and 10th sem, or between departments?
9. Is there a written rubric for content, or is that purely faculty judgment today?
10. What does a faculty member currently spend the most time on? (Worth asking 2–3 of them directly
    — the pitch is secondhand, and the real answer may not be formatting at all.)

**Infrastructure**
11. GPU model and VRAM? OS? Who administers it, and can we get a service deployed on it?
12. Is the server reachable from student devices, or internal network only?
13. Does student report data leaving the machine need approval even for an on-prem deployment?

**Scope**
14. Is plagiarism / AI detection in scope, and who owns that decision?
15. Does the tool *auto-fix* formatting or only report it? (Auto-fix is very attractive to students
    and slightly dangerous — it can silently alter content.)
16. Who is the actual user of v1 — faculty, students, or the exam cell?

---

## 8. Suggested first step

Before any GPU or framework decision: take **one real report plus the official guideline document**,
hand-code around ten rules, and produce a `.docx` with Word comments anchored at each problem.

That demo answers the only question that matters — "does this actually save a faculty member time?" —
in a couple of days, with no infrastructure, and it makes the requirements conversation concrete
instead of hypothetical.

---

## Sources

- [python-docx: Working with Text](https://python-docx-oss.readthedocs.io/en/latest/user/text.html) ·
  [Understanding Styles](https://python-docx.readthedocs.io/en/latest/user/styles-understanding.html) ·
  [Paragraph formatting](https://docstest.readthedocs.io/en/latest/dev/analysis/features/text/paragraph-format.html)
- [docx2python](https://pypi.org/project/docx2python) ·
  [reading custom numbering from docx](https://kiwix.lema.org/stackoverflow.com_en_all_2023-11/questions/67425690/read-custom-numbering-from-docx-using-python)
- Existing checkers: [teng08/Checker](https://github.com/teng08/Checker) ·
  [mogiiee/thesis-er](https://github.com/mogiiee/thesis-er) ·
  [wksudud/format-thesis-docx](https://github.com/wksudud/format-thesis-docx) ·
  [scholarchecktu](https://github.com/mktopuz/scholarchecktu) ·
  [Uniformat](https://uniformat.ca/en/)
- [Ollama vs vLLM deep dive benchmarking (Red Hat)](https://developers.redhat.com/articles/2025/08/08/ollama-vs-vllm-deep-dive-performance-benchmarking) ·
  [vLLM vs Ollama: when to use each](https://www.redhat.com/en/topics/ai/vllm-vs-ollama)
- [Best open-source/open-weight LLMs to run locally](https://huggingface.co/blog/daya-shankar/open-source-llm-models-to-run-locally) ·
  [Best local LLMs for document analysis](https://llmconfigurator.com/en/best-local-llm/document-analysis)
- [AI detectors biased against non-native English writers (Stanford HAI)](https://hai.stanford.edu/news/ai-detectors-biased-against-non-native-english-writers) ·
  [Style as a Confound: False Positives in AI Detection of Non-Native Academic Writing](https://arxiv.org/pdf/2608.26710) ·
  [Contra generative AI detection in higher education assessments](https://arxiv.org/pdf/2312.05241) ·
  [AI content detection (overview)](https://en.wikipedia.org/wiki/Artificial_intelligence_content_detection)
