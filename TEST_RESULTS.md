# Test Results

## Latest Run: 2026-11-26 (All Passed - 100%)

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
