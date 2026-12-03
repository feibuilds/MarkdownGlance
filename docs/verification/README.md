# Verification records

These are historical measurements of the revisions and environments named in
each report. A passing assertion count is not a claim that the whole product
or manual test plan passed. Later fixes need new evidence.

## Records

| Record | Revision | Environment and coverage | Outcome and limits |
| --- | --- | --- | --- |
| [macOS close crash, 2026-12-03](macos-2026-12-03-close-crash.md) | `ef9ac00`, tested as the same change on `665d032` | macOS 27 arm64 / ST 4215 and 4200; close-key and Cmd+Q trials judged by exit status; minimal plugin; scenario matrix | 0.8.0 and HEAD crash on closing the last Markdown file with a preview open; the fix 0 of 32, and every scenario passes on both builds with a clean exit. |
| [macOS, 2026-12-03](macos-2026-12-03.md) | `fae0c4d` (0.8.0) against `665d032` | macOS 27 arm64 / ST 4215 and 4200; 17 skill scenarios plus links through a folder link; embedded suite | New commits pass; 0.8.0 fails exactly on them. Pre-existing crash on quit with a preview open found; its counts are corrected by the close-crash record. Package Control upgrade not exercised. |
| [Windows, 2026-09-06](windows-2026-09-06.md) | `cfdaf25`, 0.4.2 | Windows 11 / ST 4200; steps 6, 9, 10, 12 and math from step 7; Linux layout confirmation | Two defects found; 70 export/math checks pass; 58 expected-behaviour checks pass and six confirm defects. Browser anchor clicks unverified. |
| [Linux manual, 2026-09-06](manual-2026-09-06.md) | `4597f58`, 0.4.1 | Linux / ST 4200; steps 12–15 | Installation, library recovery and coexistence pass; synthetic HTTP browser checks pass; original `file://` navigation unverified. |
| [Release 0.4.2](release-0.4.2.md) | `d0f3181` plus release metadata | Linux / ST 4200; two Python/library pairs; Chrome export rendering | 295 tests per pair, native math and contract checks pass; full manual matrix not rerun. |
| [Math, 2026-09-06](math-2026-09-06.md) | `4597f58` plus the then-uncommitted math change | Linux / ST 4200; math from step 7 | Enable, scheme refresh, diagnostics and disable checks pass; see report for rendering observations. |
| [Initial implementation audit](implementation-audit.md) | Initial implementation; exact tested revision not recorded | Linux / ST 4200 and pure Python checks | Historical requirement audit, including deferred gates; its platform scope and parser details are not current release claims. |

The initial audit also uses [CPython benchmark data](cpython-benchmark.json)
and [ST 4200 contract data](st4200-contract.json). Test procedures live in the
[manual test plan](../manual-test-plan.md).

**Step numbers in these records are the plan's numbering on the day they were
written.** `c6f59c6` inserted a two-documents step at 10 and pushed the old
10 to 15 down by one, so a record dated 2026-09-06 or earlier that says step
*n* means step *n+1* from 10 upwards -- its "step 12: browser export" is the
plan's step 13. The records are not renumbered: a dated measurement says what
was run, and rewriting it to match a later plan would make it say something
else.

## Follow-up

Track the Windows absolute-image-path and TOC/outline layout defects in
[Verification findings](../todos/verification-findings.md). Close an item only
with the fix revision and a new verification record covering its acceptance
checks.

## Keeping evidence

- Keep a report beside its evidence directory, using the same dated or release
  name. Record the tested revision, local changes, environment, coverage,
  failures and unverified behaviour.
- Commit what a reader needs to check the report, not everything a run wrote:
  the report, a summary of every run (`summary.json`, or each scenario's
  `summarise.py` table), the screenshots the report cites, and the
  run-specific scripts and fixtures. Commit a phase's raw JSON only when the
  phase failed or the report links to it. A skill run writes the whole body
  HTML into every phase, so most of a run is one document many times over:
  `8048f0a` committed 489 JSON files, 1.7 MB, holding 26 distinct bodies,
  and neither report linked to any of them.
- Keep the rest of a run out of Git. Archive it as one `tar.xz` outside the
  repository and record its SHA-256 and location in the report; for a CI run,
  record the run id, and put its summary table in the report, because the
  artifacts expire after 90 days. Verify a run's hash manifest, if it has one,
  before archiving it. Do not overwrite an old run with results from a newer
  checkout.
- Before committing evidence, replace home and temporary directories with `~`
  and `$TMPDIR`. The repository is public, and a path such as `/Users/<name>`
  names the user of the machine that ran it. The run-markdownglance probe
  does this for the JSON it writes; logs, console output and screenshots
  still need a look.
- Correct report wording when needed, making clear that the underlying run is
  unchanged. Add a new report and directory for fix verification.
- Run historical checkers on a copy: some overwrite their result JSON.
  `KNOWN DEFECT` assertions describe broken behaviour and must not become CI
  success criteria. Extract reusable tooling into `tests/` when needed, with
  regression tests asserting the intended behaviour.
- Keep editor workspace files out of Git. `/docs` is excluded from release
  archives by `.gitattributes`, but evidence still adds to every clone: Git
  keeps a file after it is deleted, so a bundle committed by mistake costs
  its size for good. Records committed before this rule keep their bundles.
