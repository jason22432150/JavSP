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
