# Test Guide

## Overview
This repository uses automated unit, configuration, and integration tests to validate container hardening, entrypoint clock recovery, version filtering, security severity detection, adaptive cooling buffers (12h vs 24h), and decoupled promotions. All suites below run automatically in GitHub Actions via `.github/workflows/ci-tests.yml` and gate `.github/workflows/docker-publish.yml`.

Most configuration tests check that expected text is present in a file. They do not prove the behavior works. Suite 5, the container integration test in `docker-publish.yml` and the runtime cases in [`Review.md`](Review.md#5-defects-and-fixes) do that.

## Test Suites

### 1. Python Security & Promotion Test Suite
Validates CVE identification, keyword scanning, threshold calculations, real-world CVE payloads (Unbound 1.26.2), decoupled version promotion logic, and parity execution of the Bash test suite.

```bash
# Run with Python 3:
python3 environment/tests/test_security_eval.py
```

### 2. Python Container Configuration & Hardening Test Suite
Validates Unbound parameters (serve-expired, prefetch-key, cache sizing, auto-trust-anchor-file, ACLs), Dockerfile hardening (bind-tools, libunbound, strip), entrypoint supervision (unbound-checkconf, fail-fast), and publish workflow triggers.

```bash
# Run with Python 3:
python3 environment/tests/test_container_config.py
```

### 3. Bash Workflow Logic Test Suite
Sources `.github/scripts/update_lib.sh` directly to validate the exact shell functions used in `.github/workflows/update-checker.yml` (CVE/keyword detection, downgrade guard, and 4-layer tag/release filters).

```bash
# Run with Bash:
bash environment/tests/test_security_eval.sh
```

The JSON filter tests need `jq` and are skipped without it.

### 4. Auto-Update Script Tests (maintainer only)
Tests the update and mail scripts in `local-deploy/`, which is gitignored. All four tests are skipped on a normal clone and in CI.

```bash
python3 environment/tests/test_autoupdate_scripts.py
```

### 5. Clock Recovery Tests
Runs `docker/clock-sync.sh` with stubbed `date`, `busybox`, `wget` and `ip`, so it never changes the clock.

```bash
python3 environment/tests/test_clock_sync.py
```

To test real recovery, use a disposable VM: a container with `SYS_TIME` changes the clock of its host.

### 6. Shell Syntax and Lint

```bash
sh -n docker/custom-entrypoint.sh
sh -n docker/clock-sync.sh
shellcheck -s dash docker/clock-sync.sh docker/custom-entrypoint.sh
```

## Adding New Tests
- Place new test scripts inside `/environment/tests/`.
- Ensure all tests exit with status code `0` on success and non-zero on failure.
- Always record results in `TEST_RESULTS.md` after running test suites.
