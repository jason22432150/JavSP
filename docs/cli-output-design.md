# P09 — CLI output and logging

Goal: improve readability without changing processing behavior. Default Traditional Chinese presentation, concise human-facing logs, predictable plain output for noninteractive environments, detailed file logs and readable error summaries.

1. P09.1: resolve and audit Rich, establish an isolated console and offline tests.
2. P09.2: connect console and CLI modes while preserving configuration and exit behavior.
3. P09.3: remove global print replacement and coordinate progress rendering.
4. P09.4–P09.6: unified progress, error model and summary presentation.
5. P09.7: bounded log rotation and sensitive-data filtering; validate limitations rather than claiming complete redaction.
6. P09.8: noninteractive, Linux, Windows, macOS and Docker acceptance.

The first commit deliberately does not change the CLI runtime: the new dependency is resolved on the development branch only, then its lockfile is reviewed and committed before integration. Daily CI remains Ubuntu Python 3.12. No changes to processing, network integration or file-moving behavior are planned.

## P09.1 acceptance and P09.2 integration

Run 47018402509: 90 tests passed; 78 packages audited with zero known findings. Rich 15.0.0 and its two new dependencies were adopted after independent SHA-256 verification (8d940ee5cdb8b010f2ca4daf8cbef542f326fc56e1da0b07e975b0cba1ffe08e). The CLI now accepts --output-mode, --plain and --no-color. Rich replaces the standard console handler while the file handler retains DEBUG records. Normal and verbose currently differ by logger name; detailed step events are planned later. Quiet suppresses INFO logging, not all legacy prompts and summaries. The legacy global print adapter and tqdm remain temporarily for compatibility. Only the two main progress bars are explicitly disabled for plain/redirected/quiet output; remaining nested progress and direct prints need P09.3/P09.4 review. Configuration validation shows field paths and error types without raw input values. No complete secret redaction or logging rotation is claimed yet.

## P09.2 acceptance and P09.3 print isolation

Run 47018946181 passed 94 tests, verified CLI output flags and reported zero known vulnerabilities in 78 packages. The legacy print module no longer mutates builtins. Explicit literal line output coordinates with tqdm and escapes control characters; manual review, final report display and update status headers use the explicit API. Logger messages retain their separate Rich handler. The outer progress bar is explicitly closed before the summary, including exceptional exits. Existing stdout report placement remains compatible; its legacy per-source details remain until P09.6. Other legacy direct prints (including shutdown and third-party output) are not automatically redirected. Full plain-mode progress coverage and log redaction remain pending.

## P09.3 acceptance and P09.4 batch display

Run 47020780480 passed 99 tests and the audit found zero known vulnerabilities in 78 packages. A shared Rich Progress now presents the batch count, success/failure count, elapsed/remaining time and active step. The step total includes optional file moves. Completed totals are derived from the existing result records; an interrupted item without a result is not counted. The CLI suppresses legacy nested progress rendering using a discard stream while retaining existing progress counters. No download, retry, processing or file-operation behavior is changed. The new display is disabled for noninteractive or quiet output; static per-item logs remain. Direct third-party output and legacy summaries still require further work. No warning/skip counts are invented from incomplete result data.

## P09.4 acceptance and P09.5 error presentation

Run 47021423820 passed 103 tests and found zero known vulnerabilities in 78 packages. A small error catalogue now classifies common filesystem errors by exception type/errno and explicit failed steps by stable code. It does not infer causes from arbitrary strings. Main batch failures log a concise Traditional Chinese message with the actual current step, advice and continuation outcome. Raw exception details remain in DEBUG logging; redaction is pending P09.7. Existing Excel failure reasons/columns are unchanged; an internal error_code field supports later summaries. Configuration, missing directory/no items and report-output errors receive friendly messages. Report exception exit remains nonzero. No claim of rollback or file integrity is made. Network/source-level logging is unchanged and not all startup exceptions are covered yet. No processing, retry or filesystem operations are changed.

## P09.5 acceptance and P09.6 session reports

Run 47022394730 passed 114 tests and audited 78 packages with zero known findings. The batch now prints a compact result summary and writes three UTF-8 files in a unique directory under reports/ beside the startup log. The report uses existing completed records, a monotonic timer, stable error codes and explicit remaining counts. It contains item sequence numbers, not source identities, raw exception messages, filenames or URLs. Existing Excel output remains separate. The detailed legacy source summary is no longer printed by the main batch; its callable remains for compatibility. Interrupted batches that reach the finally block are summarized without marking incomplete items successful. Report write errors do not alter batch results, and may leave a partial report directory. Startup failures before the batch, forced process termination and report retention are not covered. Warning and skip counts are not inferred. P09.7 still needs to sanitize existing DEBUG/file logging and implement log rotation.

## P09.6 acceptance and P09.7 logging safeguards

Run 47022816043 passed 120 tests; the audit found zero known vulnerabilities in 78 packages. The application file handler now rotates at 10 MiB with five backups. Console messages, explicit line output and file formatting use best-effort redaction of recognizable credential keys, authorization/cookie headers, bearer/basic credentials and URL userinfo/query/fragment. File formatting copies records, preserves traceback structure and redacts exception text. Handler errors do not dump raw arguments. No automatic deletion or rewriting of pre-existing logs occurs except normal rotation. Existing reports/ and rotated logs are excluded from new Git changes and Docker build context; ordinary offline CI no longer uploads raw application logs. Redaction is not a security boundary: unlabeled values, arbitrary encodings, direct third-party output, pre-existing logs, existing Excel reports and uncaught errors outside the configured handlers may still contain sensitive information. Rotation is designed for one process writing a given log; it is not a hard disk quota or multiprocess-safe. Review logs before sharing.

## P09.7 acceptance and P09.8 final validation

Run 47023469219 passed 134 tests; the audit found zero known vulnerabilities in 78 packages. A synthetic --output-demo mode exercises the console handler, friendly error messages and summary without executing real work. Source and packaged preview smoke tests validate plain output, severity filtering, UTF-8 and absence of local output files. Docker runs the same synthetic check with networking disabled. The acceptance branch temporarily runs Linux, Windows and macOS 15 plus an unpushed Docker build; remove this branch exception after successful acceptance. Normal push policy remains single Ubuntu outside this branch. No external content or real file operations are tested. Terminal-specific interactive rendering still has limitations in headless CI.

## P09.8 packaged resource path correction

Run 47023863950 passed all 138 offline tests on Ubuntu and Windows but failed the packaged preview from an empty working directory. The frozen resource helper returned a relative path, causing startup image loading to look in the launch directory. Resolve frozen resources relative to sys.executable and source resources relative to the module, while leaving explicit user configuration paths unchanged. Add two cwd-independence regressions, retain the original empty-directory smoke test and ensure both CLI streams use UTF-8 for redirected output. The same-branch concurrency policy cancels obsolete in-flight acceptance runs on the next push. This correction has not yet passed the new cross-platform acceptance.

## P09.8 acceptance and daily CI restoration

Run 47024351955 succeeded on the corrected code (24d079b18cce7561d60bd3b2139294006d9e7f21). All 140 tests passed on each of Ubuntu, Windows and macOS 15 (420 total executions). Source and frozen synthetic CLI checks passed on all three systems, including startup from an empty working directory. Docker built successfully and the network-disabled synthetic preview and runtime layout checks passed. The Ubuntu audit reported no known vulnerabilities or adverse project statuses in 78 packages. Executable artifacts were uploaded; no release tag or registry push was performed. Restore the regular single-Ubuntu push policy, retaining synthetic source output checks on every push and packaged checks on cross-platform/tag runs. The optional Docker check retains the synthetic output test. This final CI configuration requires its own push verification before merge. Headless synthetic checks do not establish behavior on every real terminal; actual external operations, full secret redaction and report retention remain outside the verified scope.

## P10 report retention and maintenance

P09 main run 47026058023 passed 140 tests and audited 78 packages with zero known findings. P10 adds explicit preview/apply report retention, default 30 newest complete canonical reports, with strict directory and schema checks, no recursive deletion and no implicit cleanup. Modified, incomplete, oversized or linked reports are retained. Revalidate each candidate before removal; this is for a private inactive report directory and is not a concurrency-safe security boundary. No user data is deleted by the development CI. The redaction marker is recognized on repeated formatting. A release-check/ branch exercises all platforms and an offline Docker build without tagging or publishing. See release-readiness.md for scope and residual risks.


## P11-T01 — per-item log boundaries (R01)

Add INFO start/end separators and a stable batch sequence/total and original movie ID to all item-scoped application console/file messages. The existing per-item processing is sequential; each crawler thread receives its own copied context, so late logs after a join timeout retain the originating item label rather than being attributed to the next item. This does not buffer/reorder records or change timeout, retry, download or file operations. Quiet mode preserves its WARNING+ threshold; visible warnings/errors still carry the item label. DEBUG file output, redaction, log rotation, existing startup/batch summary and report schemas are unchanged. Unknown IDs use a fallback label and the existing filename message. End separators indicate leaving the item scope, not success. Existing logs are not rewritten. Offline regressions cover file and console output, redaction, quiet mode, early failure, exceptions and late crawler output; CI acceptance pending.
