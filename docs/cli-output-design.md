# P09 — CLI output and logging

Goal: improve readability without changing processing behavior. Default Traditional Chinese presentation, concise human-facing logs, predictable plain output for noninteractive environments, detailed file logs and readable error summaries.

1. P09.1: resolve and audit Rich, establish an isolated console and offline tests.
2. P09.2: connect console and CLI modes while preserving configuration and exit behavior.
3. P09.3: remove global print replacement and coordinate progress rendering.
4. P09.4–P09.6: unified progress, error model and summary presentation.
5. P09.7: bounded log rotation and sensitive-data filtering; validate limitations rather than claiming complete redaction.
6. P09.8: noninteractive, Linux, Windows, macOS and Docker acceptance.

The first commit deliberately does not change the CLI runtime: the new dependency is resolved on the development branch only, then its lockfile is reviewed and committed before integration. Daily CI remains Ubuntu Python 3.12. No changes to processing, network integration or file-moving behavior are planned.
