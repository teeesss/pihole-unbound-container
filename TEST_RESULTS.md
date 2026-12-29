# Test Results

## Latest Run: 2026-12-29 (published from `03b254f`)

Linux amd64 host; clock tests in disposable VMs. Defect numbers refer to [`Review.md`](Review.md).

| Check | Result | Status |
| :--- | :--- | :--- |
| `test_container_config.py` | 40 of 40, also in a clean copy | ✅ PASS |
| `test_clock_sync.py` | 12 of 12, also in a clean copy | ✅ PASS |
| `test_security_eval.py` | 7 of 7, also in a clean copy | ✅ PASS |
| `test_security_eval.sh` | 26 passed, 0 failed, also in a clean copy | ✅ PASS |
| `test_autoupdate_scripts.py` | 4 of 4; 4 skipped in a clean copy (D8) | ✅ PASS |
| `sh -n` and `shellcheck -s dash`, both container scripts | No findings | ✅ PASS |
| `actionlint`, all workflows | Style and info notes only | ✅ PASS |
| Healthcheck while DNS returns `SERVFAIL` (D1) | Fails as it should | ✅ PASS |
| Unbound killed (D5) | Back in about 3s | ✅ PASS |
| Startup when clock recovery cannot succeed (D2) | 9s delay (was 14 min 12 s) | ✅ PASS |
| Empty `/var/lib/unbound` (D14) | Starts | ✅ PASS |
| README `cap_drop: ALL` set (D16), `network_mode: host`, rollback to `2026.11.0-1.26.3` | Work | ✅ PASS |
| `ntp-verifier.yml` script in a temporary copy (D13) | Keeps an unlisted address that answers; replaces it when the probe fails | ✅ PASS |
| Maintainer's whitelist scripts, Bash and PowerShell tests | All pass | ✅ PASS |

Time from container start to working DNS or a corrected clock, with `SYS_TIME`:

| VM clock | amd64, NTP | amd64, HTTP only | arm64 (emulated), NTP |
| :--- | :--- | :--- | :--- |
| Correct | not timed | not timed | 8s |
| 1970 | 8s | 12s | 13s |
| 60 days back | 8s | not tested | 12s |
| 60 days back, image built 120 days ago | 11s | 15s | not tested |
| 40 days ahead | 10s | not tested | not tested |
| Network appears after 45s (D4) | 58s | not tested | not tested |

arm64 used the published image with the changed scripts and config copied in; it also passed the DNSSEC, kill and stop checks.

On GitHub, `docker-publish.yml` built and tested both architectures natively:
- Run 52447240817 from the branch passed and skipped `publish-manifest`.
- Run 52448058881 from `master` passed and published `:latest`. Both container scripts in the image match `master`, and the labels show `2026.12.0-1.26.3` and `03b254f`.
- After the update, a production amd64 host was `healthy` with the strict healthcheck, DNS was back after 6s, and `dnssec-failed.org` returned `SERVFAIL`.

Not tested: the changed update checker and NTP verifier on GitHub, and a real Raspberry Pi.

---

## Previous Run: 2026-12-29 (commit `fa0bc49`)

Run on Linux amd64 with `jq` available. Defect numbers refer to [`Review.md`](Review.md).

| Check | Result | Status |
| :--- | :--- | :--- |
| `environment/tests/test_container_config.py` | 35 of 35 passed, also in a clean clone | ✅ PASS |
| `environment/tests/test_security_eval.py` | 7 of 7 passed, also in a clean clone | ✅ PASS |
| `environment/tests/test_security_eval.sh` | 19 passed, 0 failed | ✅ PASS |
| `sh -n docker/custom-entrypoint.sh` | exit 0 | ✅ PASS |
| `environment/tests/test_autoupdate_scripts.py`, maintainer's working copy | 4 of 4 passed | ✅ PASS |
| `environment/tests/test_autoupdate_scripts.py`, clean clone | 2 failures, 2 errors (files missing, D8) | ❌ FAIL |
| Image built from `master` (Pi-hole 2026.12.0, Unbound 1.26.3) | Builds, resolves, `ad` flag set; root hints fallback works | ✅ PASS |
| Published `:latest` | Healthy, resolves, rejects a broken DNSSEC domain | ✅ PASS |
| Healthcheck while DNS returns `SERVFAIL` | Reports `healthy` (D1) | ❌ FAIL |
| Unbound killed in a running container | Not restarted, DNS stops (D5) | ❌ FAIL |
| Startup when clock recovery cannot succeed | DNS started after 14 min 12 s (D2) | ❌ FAIL |

Not tested: successful clock recovery, the arm64 image outside CI, and the PowerShell scripts.

---

## Previous Run: 2026-11-26 (All Passed)

### Summary
| Test Suite | Total Tests | Passed | Failed | Skipped | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `environment/tests/test_container_config.py` | 35 | 35 | 0 | 0 | ✅ PASS |
| `environment/tests/test_security_eval.py` | 7 | 7 | 0 | 0 | ✅ PASS |
| `environment/tests/test_security_eval.sh` | 17 | 17 | 0 | 2 (`jq` absent locally) | ✅ PASS |
| Shell, Python & PowerShell Syntax Checks | 9 | 9 | 0 | 0 | ✅ PASS |

---

### Detailed Test Breakdown

#### 1. Python Container Configuration, Hardening, Entrypoint & CI Safety (`test_container_config.py`)
- `TestUnboundConfiguration` (5/5): RFC 8767 `serve-expired`, `prefetch`/`prefetch-key`, cache/socket buffer sizing (`64m`/`128m`/`4m`/`4096`), DNSSEC root anchor + hardening, privacy & ACLs.
- `TestDockerfileHardening` (7/7): `bind-tools`, `libunbound` shared libs, binary stripping, `root.hints` size check, removal of legacy `lighttpd`/`/etc/services.d/unbound`/`apk update`, Unbound source `wget` timeout/retries, FTL EDNS cap.
- `TestCustomEntrypoint` (5/5): `unbound-checkconf` pre-flight, `unbound-anchor` init, fail-fast `exit 1`, `/proc/$UNBOUND_PID/stat` zombie-safe startup check, `bash -n` syntax validation.
- `TestPublishWorkflow` (4/4): `20*`/`v*` triggers, scoped GHA cache efficiency, parallel native `ubuntu-24.04-arm` + `ubuntu-latest` matrix with `imagetools create` manifest merge (`provenance: false`), integration assertions for `UNBOUND_VERSION_CLEAN`, `+dnssec` `ad` flag, and failure log output.
- `TestNtpServersConfig` (4/4): 5 Tier-1 providers, IPv4 format validity, dual-IP redundancy, weekly `ntp-verifier.yml` with `probe_ntp_udp` separation.
- `TestClockResuscitation` (5/5): `/etc/build_year` generation and comparison in `clock_year_ok`, `AUTO_TIME_SYNC`, `/^default via /` gateway extraction, `timeout 5 busybox ntpd`, `--max-redirect=0` + `\r` stripping, NTP-before-HTTP ordering.
- `TestWorkflowSafetyAndCI` (4/4): `concurrency:` groups, `--autostash` rebase safety, `update-checker.yml` sourcing `.github/scripts/update_lib.sh` with no volatile timestamp commits, `ci-tests.yml` coverage, PyYAML syntax validation across all workflow and compose YAML files.
- `TestPublishedQuickStart` (1/1): README Pi-hole v6 `FTLCONF_dns_upstreams` and `SYS_TIME` contract.

#### 2. Python Security & Decoupled Resolution (`test_security_eval.py`)
- `test_cve_pattern_detection`: ✅ PASS
- `test_security_keywords`: ✅ PASS (space, hyphenated, and multi-line wrapped indicators)
- `test_standard_release_clean`: ✅ PASS
- `test_threshold_overrides`: ✅ PASS
- `test_real_world_unbound_1_26_2`: ✅ PASS
- `test_decoupled_resolution_scenarios`: ✅ PASS
- `test_bash_lib_suite_passes`: ✅ PASS (invokes `test_security_eval.sh` against production `.github/scripts/update_lib.sh`)

#### 3. Bash Workflow Function Tests (`test_security_eval.sh` sourcing `.github/scripts/update_lib.sh`)
- CVE detection & formatting (`CVE-2026-35501`): ✅ PASS (2/2)
- Severity keywords (space, hyphenated `remote-code-execution`, multi-line wrapped `remote\ncode execution`): ✅ PASS (3/3)
- Standard clean release non-match: ✅ PASS (1/1)
- Adaptive thresholds (12h security, 24h standard, 6h override, 0s force): ✅ PASS (4/4)
- Unbound 1.26.2 real-world payload & threshold: ✅ PASS (2/2)
- Downgrade guard (`is_downgrade` across `2026.10.0`/`2026.9.0`, `release-1.26.2`/`release-1.26.10`, cross-prefix equality): ✅ PASS (5/5)
- 4-layer JSON tag/release filters (`jq`): skipped locally on Windows (`jq` runs in GitHub Actions `ubuntu-latest`)

#### 4. Local Scripts & Syntax Checks
- `bash -n` on `.github/scripts/update_lib.sh`, `docker/custom-entrypoint.sh`, `local-deploy/pihole-autoupdate.sh`, `local-deploy/install.sh`, `local-deploy/install-tools.sh`, `local-deploy/tools.sh`, `whitelist-domain.sh`, `remove-whitelist-domain.sh`: ✅ PASS
- `python -m py_compile local-deploy/sendmail.py`: ✅ PASS
- PowerShell AST parse on `whitelist-domain.ps1` and `remove-whitelist-domain.ps1`: ✅ PASS
