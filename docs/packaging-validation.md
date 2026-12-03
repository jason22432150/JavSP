# Packaging and container verification

Daily validation uses a single Ubuntu Python 3.12 job. Run 47012080535 validated the committed security lock, Linux cx_Freeze 8.7.4 build, and the packaged executable's help command. It did not test normal processing or the other OS binaries.

Docker builds use Python 3.12 and the locked runtime dependency set. The builder retains Git history for dynamic version calculation; the final image copies only the application, required resources, license and virtual environment. Local cookie folders, environment files and build output are excluded from the Docker build context. The image still includes the checked-in default configuration; do not put private credentials in that file or commit them.

The development CI builds an unpushed local image and runs offline help plus runtime-layout checks. No host media directory is mounted; the check does not access external sites or modify user files. It does not certify runtime workloads or a registry release.

The final image retains the existing root execution default for compatibility with bind-mounted directories. Restrict mounted paths and choose an appropriate UID/GID at deployment where supported. Base-image OS vulnerabilities are not covered by the Python dependency audit.

## Docker validation and release gate

Run 47013145031 passed the offline container checks, 81 tests and a zero-finding dependency audit. The reported local image size was 99,949,411 bytes. The basic workflow now includes executable packaging on tag and manual cross-platform runs, avoiding duplicate runners. The temporary development-branch exception was removed after P08 acceptance. Docker publication is a reusable workflow called only after all basic matrix jobs succeed on a version tag; it tests the exact local image before pushing. Manual Docker checks build without pushing. The existing independent external network workflow stays separate, and its tracebacks no longer dump local variables. No release or registry write is performed by the acceptance branch.

## Cross-platform acceptance (2026-12-03)

Run 47013671299: Ubuntu, Windows and macOS 15 each passed 81 offline tests, CLI import/help, executable packaging and packaged help. The Ubuntu audit reported no known vulnerabilities in 75 packages. Docker publishing was skipped, as intended for a branch. Ordinary branch pushes again use Ubuntu only; enable cross_platform in a manual run for all three platforms, or docker_check for a local image check. Tag runs require all three platform jobs before the Docker publication job. Actual registry publication and external network workloads have not been exercised.

## Final daily CI cleanup

Run 47014152758 passed the restored single Ubuntu job; packaging, optional Docker and publication steps were skipped as intended. The obsolete Poetry direnv configuration is replaced with activation of an existing uv .venv only, without automatic installations. README installation uses uv sync --locked. Python 3.12 remains the recommended version; actual registry publication and external integration tests remain outside this offline acceptance.
