# ReportGuard — Project Findings

> **One-line idea:** ReportGuard helps students validate internship/project reports against predefined college guidelines and helps faculty track submission quality and improvement.

## 1. Problem Statement

- Faculty currently check student reports manually for formatting, structure, required sections, captions, numbering, references, and other college guidelines.
- Students often need multiple correction-and-resubmission cycles, making the process time-consuming for both students and faculty.
- **Our goal:** automate repeatable document checks and provide clear, actionable feedback while keeping final academic review with the faculty.

## 2. Product Overview

ReportGuard has two role-based views. Both are protected by **authentication** (who the user is) and **authorization** (what the user is allowed to access).

| View | Access |
|---|---|
| **Student** | Can access and manage only their own report and validation results. |
| **Faculty** | Can view only students allocated to them; the entire faculty view is read-only. |

## 3. Student View

- **Upload:** Student can upload or replace their report. Only the latest document is retained; previous PDF files are not stored as versions.
- **Validation result:** Display an overall validation score (%) with detected errors, warnings, and actionable suggestions, including page-specific details where possible.
- **Summary and history:** Show a concise summary of what passed and what needs attention. Each revalidation creates a new score and summary record so the student can track progress.
- **Correction workflow:** Student makes corrections outside ReportGuard and uploads the updated document. ReportGuard provides feedback; it does not edit the document.

## 4. Faculty View

- **Assigned-student overview:** Show only the faculty member's allocated students, with each student's latest score and a short progress summary.
- **Student detail:** Selecting a student opens their validation history, showing score changes and the corresponding summaries for previous validation runs.
- **Progress at a glance:** Show whether the student's score is improving or declining, and highlight when all configured automated checks pass (for example, 100%).
- **Latest document:** Faculty can download the student's latest uploaded PDF. Previous document files are not retained.
- **Read-only access:** Faculty can view student details, scores, summaries, and download the latest document; they cannot upload, edit, or change validation results.

## 5. Validation Approach

- **No AI agents in the initial version.** Document parsing and deterministic checks will first be implemented using Python code.
- Python-based checks will validate items such as document structure, formatting, required sections, numbering, captions, and references wherever reliably detectable.
- The system will collect the check results and generate a concise summary of what passed, what failed, and what the student should fix. Initial summaries can be generated from these structured results.
- The score represents completion of the configured automated checks only. **A 100% score is not a guarantee of content correctness or faculty approval.**

## 6. Document and Validation History

| Item | What we retain |
|---|---|
| Uploaded document | Latest document only |
| Validation score | Every validation run |
| Findings and suggestions | Every validation run |
| Summary | Every validation run |

- Re-uploading replaces the current document; it does not erase earlier validation history.
- Historical scores and summaries remain available so students and faculty can understand progress over time.

## 7. Core Principles

- **Assist, don't replace:** ReportGuard supports faculty review; it does not make the final approval decision.
- **Suggest, don't modify:** The original report is never automatically changed by the system.
- **Privacy by role:** Students see only their own data; faculty see only their allocated students.
- **Transparent scoring:** Scores and trends reflect actual validation results, including decreases when new issues are detected.

## 8. Initial Scope

- Student and faculty authentication and role-based access.
- Student report upload/replacement, Python-based validation, score, findings, suggestions, summaries, and history.
- Faculty assigned-student overview, student-wise validation history, progress summary, and latest PDF download.
- Database design and implementation details will be finalised separately.
