# Test Guide

## Overview
This repository uses automated unit, configuration, and integration tests to validate container hardening, entrypoint clock recovery, version filtering, security severity detection, adaptive cooling buffers (12h vs 24h), and decoupled promotions. All suites run automatically in GitHub Actions via `.github/workflows/ci-tests.yml` and gate `.github/workflows/docker-publish.yml`.

## Test Suites

### 1. Python Security & Promotion Test Suite
Validates CVE identification, keyword scanning, threshold calculations, real-world CVE payloads (Unbound 1.26.2), decoupled version promotion logic, and parity execution of the Bash test suite.

```bash
# Run with Python 3:
python environment/tests/test_security_eval.py
```

### 2. Python Container Configuration & Hardening Test Suite
Validates Unbound parameters (serve-expired, prefetch-key, cache sizing, auto-trust-anchor-file, ACLs), Dockerfile hardening (bind-tools, libunbound, strip), entrypoint supervision (unbound-checkconf, fail-fast), and publish workflow triggers.

```bash
# Run with Python 3:
python environment/tests/test_container_config.py
```

### 3. Bash Workflow Logic Test Suite
Sources `.github/scripts/update_lib.sh` directly to validate the exact shell functions used in `.github/workflows/update-checker.yml` (CVE/keyword detection, downgrade guard, and 4-layer tag/release filters).

```bash
# Run with Bash:
bash environment/tests/test_security_eval.sh
```

## Adding New Tests
- Place new test scripts inside `/environment/tests/`.
- Ensure all tests exit with status code `0` on success and non-zero on failure.
- Always record results in `TEST_RESULTS.md` after running test suites.
