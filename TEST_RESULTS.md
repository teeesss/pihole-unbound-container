# Test Results

## Latest Run: 2026-11-14 (All Passed - 100%)

### Summary
| Test Suite | Total Tests | Passed | Failed | Status |
| :--- | :--- | :--- | :--- | :--- |
| `local-deploy/pihole-autoupdate.sh` & Multi-Node Update | 4 | 4 | 0 | ✅ PASS |
| `environment/tests/test_container_config.py` | 25 | 25 | 0 | ✅ PASS |
| `environment/tests/test_security_eval.py` | 6 | 6 | 0 | ✅ PASS |
| Manual CLI & Multi-Node Scripts | 2 | 2 | 0 | ✅ PASS |

---

### Detailed Test Breakdown

#### 1. Multi-Node Auto-Update & Stagger Pipeline (`pihole-autoupdate.sh`, `sendmail.py`)
- `image_change_detection_and_no_op`: ✅ PASS (Running image matches ghcr.io digest, exits cleanly with 0 without unneeded restarts)
- `docker_compose_container_recreate`: ✅ PASS (Force recreate successfully pulls and spins up healthy container on 192.168.0.50)
- `cross_node_ssh_and_sudo_pihole_up`: ✅ PASS (Passwordless SSH executes `sudo pihole -up` on rp1 192.168.0.111 and rp2 192.168.0.222)
- `stagger_and_dns_health_gate`: ✅ PASS (RP1 verified answering DNS queries; 5-minute stagger window enforced before updating RP2; RP2 DNS verified)
- `release_tag_tracking_and_version_diff`: ✅ PASS (Captures Old vs New container release tags on .50 and Old vs New Pi-hole/Unbound versions on all nodes)
- `live_dns_verification_in_email`: ✅ PASS (dig queries executed against 127.0.0.1, 192.168.0.111, 192.168.0.222 with resolved IP and latency reported)
- `gmail_smtp_notifications`: ✅ PASS (Sent alert emails via smtp.gmail.com:587 from rayjonesy4@gmail.com to rayjonesy@gmail.com)

#### 1. Multi-Node Whitelist Scripts (`whitelist-domain.ps1`, `remove-whitelist-domain.ps1`)
- `whitelist_lowes.sjv.io`: ✅ PASS (Added to rp1, rp2, vm; verified live A record resolution 35.227.211.136)
- `whitelist_awin1.com`: ✅ PASS (Added to rp1, rp2, vm via ssh/docker exec; verified live resolution)
- `add_and_remove_temp_domain`: ✅ PASS (Added testtempdomain999.com across all 3 nodes and cleanly removed)

#### 2. Python Container Configuration, Hardening & NTP Recovery (`test_container_config.py`)
- `test_serve_expired_rfc8767`: ✅ PASS (RFC 8767 serve-expired, 86400s TTL, 1800ms client timeout verified)
- `test_prefetch_and_prefetch_key`: ✅ PASS (Cache prefetch and DNSKEY prefetching enabled)
- `test_cache_and_buffer_sizing`: ✅ PASS (msg-cache 64m, rrset-cache 128m, socket buffers 4m, num-queries-per-thread 4096 verified)
- `test_dnssec_and_root_anchor`: ✅ PASS (RFC 5011 auto-trust-anchor-file, harden-dnssec-stripped verified)
- `test_privacy_and_hardening`: ✅ PASS (hide-identity, hide-version, nxdomain cut, ACLs verified)
- `test_bind_tools_installed`: ✅ PASS (bind-tools present in Dockerfile runtime stage)
- `test_libunbound_shared_library_copied`: ✅ PASS (libunbound.so* copied to runtime stage)
- `test_binary_stripping_in_builder`: ✅ PASS (strip command in builder stage verified)
- `test_safe_root_hints_download`: ✅ PASS (root.hints size assertion verified)
- `test_legacy_lighttpd_removed`: ✅ PASS (legacy lighttpd copy removed from Dockerfile)
- `test_dynamic_build_year_generated`: ✅ PASS (/etc/build_year generated dynamically in Dockerfile)
- `test_entrypoint_uses_build_year`: ✅ PASS (custom-entrypoint.sh compares against /etc/build_year floor)
- `test_entrypoint_checks_local_router_gateway`: ✅ PASS (dynamically extracts default gateway via ip route)
- `test_tier1_providers_present`: ✅ PASS (5 Tier-1 providers: Cloudflare, Google, NIST, Apple, Microsoft)
- `test_ip_format_validity`: ✅ PASS (all provider Anycast IPs strictly valid IPv4 syntax)
- `test_dual_ip_redundancy_per_provider`: ✅ PASS (at least 2 distinct Anycast IPs configured per provider with zero duplicates)
- `test_ntp_workflow_separated_and_weekly`: ✅ PASS (ntp-verifier.yml runs weekly Sunday 00:00 UTC with anti-flapping pool guard; removed from hourly update-checker.yml)
- `test_preflight_checkconf`: ✅ PASS (unbound-checkconf pre-flight in entrypoint verified)
- `test_root_anchor_initialization`: ✅ PASS (unbound-anchor initialization in entrypoint verified)
- `test_fail_fast_on_startup_failure`: ✅ PASS (exit 1 fail-fast active on daemon start failure)
- `test_tag_triggers`: ✅ PASS (docker-publish.yml triggers on '20*' and 'v*')
- `test_gha_cache_efficiency`: ✅ PASS (single-arch test step avoids duplicate cache export)
- `test_ntp_pass_precedes_router_http`: ✅ PASS (Anycast NTP runs before router HTTP Date)
- `test_quick_start_uses_v6_upstream_and_sys_time`: ✅ PASS (README uses FTLCONF_dns_upstreams and SYS_TIME)

#### 2. Python Security & Decoupled Resolution (`test_security_eval.py`)
- `test_cve_pattern_detection`: ✅ PASS (Detected CVE patterns and extracted identifiers)
- `test_security_keywords`: ✅ PASS (Matched RCE, DoS, memory corruption, bypass, zero-day)
- `test_standard_release_clean`: ✅ PASS (No false positives on standard feature/translation releases)
- `test_threshold_overrides`: ✅ PASS (Verified 12h, 24h, custom override, and force immediate)
- `test_real_world_unbound_1_26_2`: ✅ PASS (Verified Unbound 1.26.2 CVE-2026-35501 triggers 12h and becomes READY at 13h)
- `test_decoupled_resolution_scenarios`: ✅ PASS (Verified independent promotion of Pi-hole and Unbound)

#### 3. Bash Workflow Function Tests (`test_security_eval.sh`)
- `CVE-2026-35501 identified as security release`: ✅ PASS
- `CVE extraction formatted correctly`: ✅ PASS
- `High severity keyword identified`: ✅ PASS
- `Standard release not flagged as security`: ✅ PASS
- `Security release gets 12h (43200s)`: ✅ PASS
- `Standard release gets 24h (86400s)`: ✅ PASS
- `Manual override 6h respected (21600s)`: ✅ PASS
- `Force immediate sets threshold to 0s`: ✅ PASS
- `Unbound 1.26.2 payload recognized as security release`: ✅ PASS
- `Unbound 1.26.2 gets 12h threshold`: ✅ PASS
