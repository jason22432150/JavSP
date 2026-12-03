# Dependency security maintenance

Daily CI remains Ubuntu with Python 3.12. The lockfile is checked before installation and is not regenerated in CI. The existing functional tests remain a required part of development.

The dependency audit uses the uv-native audit command against the committed lockfile, including optional dependencies. It queries public vulnerability data; unlike the offline regression tests it needs network access. It is currently advisory: an audit failure or finding produces a warning and the audit output is uploaded with test reports. This is not a security pass. Review findings and scanner failures before releasing.

## Reproduce locally

- `uv lock --check`: verify that the checked-in lock matches the dependency specification.
- `uv audit --frozen`: report known issues in the locked dependency set without changing it. Use a recent uv release that supports this command.
- `uv sync --frozen --extra dev`: install the exact locked versions and development dependencies.
- `uv run --frozen python -m pytest unittest/test_file.py unittest/test_cli_support.py unittest/test_naming.py unittest/test_excel_export.py unittest/test_datatype_rename_duplicate.py`: run local regression checks before changing dependencies.

## Upgrade procedure

1. Review vulnerability IDs, affected and patched versions, and whether the package is used at runtime or only during development.
2. Adjust only the relevant constraints in pyproject.toml, then regenerate uv.lock with uv using targeted package upgrades. Never edit package hashes manually.
3. Review the resolved versions and lockfile diff; run the full basic CI and CLI smoke checks.
4. Repeat the audit. Track findings that cannot be resolved rather than suppressing them silently.
5. Run the appropriate manual packaging checks before release. A passing functional CI alone does not establish dependency security.

Initial known examples (not an exhaustive audit): requests 2.31.0 is affected by CVE-2024-35195; Pillow 10.2.0 is affected by CVE-2024-28219. The current constraints and lockfile remain unchanged pending resolution and regression testing.

## First candidate (2026-12-03)

The first audit found 94 known vulnerabilities in 14 affected packages; 81 offline tests passed. Test the direct requests, Pillow and tqdm upgrades on the existing Ubuntu runner before adopting the generated lock. Pillow's proposed range allows the resolver to choose a compatible version for each supported Python version; any remaining findings must be tracked. Candidate resolution is read-only with respect to GitHub. No automated push, new credentials, or repository write permission is required. The original dependency files stay unchanged until the candidate is reviewed and committed.

## First candidate adopted

Run 47009457200 passed all 81 offline tests and CLI smoke checks. Audit findings decreased from 94 to 81. The generated lockfile SHA-256 was verified before adoption: cffc21cf6d2302261690c676404d62de13dcdfd249342cda908c3deee1de3f28. Python 3.10 still requires Pillow 12.3.0, which accounts for 43 remaining findings. The second candidate tests a minimum Python 3.11, Pillow 13, cryptography 49, lxml 6 and pytest 9, with targeted transitive updates. The committed Python range remains unchanged until this candidate is reviewed. Daily CI first verifies the committed lock and then the temporary candidate; a failed candidate must not be adopted.

## Second candidate adopted

Run 47009859016 passed 81 offline tests for both committed and candidate dependencies. Audit findings fell from 94 initially to 8. The candidate lock SHA-256 was independently verified before adoption: bd910a6c7d84739594ad86284be623c64ab479276efe1759e7d6fe7d8213ec13. The committed Python minimum is now 3.11, and the recommended development version remains 3.12. Remaining findings: cryptography (1), lief (1), setuptools (3), soupsieve (3). The third candidate raises the Python patch floor to 3.11.5, upgrades cryptography and relaxes packaging/cx-freeze constraints to allow patched transitive dependencies. Packaging compatibility still needs a separate build check; do not infer a packaging pass from the offline tests.
