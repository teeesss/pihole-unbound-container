#!/usr/bin/env python3
"""
Unit and regression tests for Pi-hole + Unbound container configuration,
Dockerfile hardening, custom-entrypoint lifecycle, and CI workflow specifications.
"""

import os
import re
import shutil
import subprocess
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCKERFILE_PATH = os.path.join(PROJECT_ROOT, "docker", "Dockerfile")
UNBOUND_CONF_PATH = os.path.join(PROJECT_ROOT, "docker", "unbound-pihole.conf")
ENTRYPOINT_PATH = os.path.join(PROJECT_ROOT, "docker", "custom-entrypoint.sh")
CLOCK_SYNC_PATH = os.path.join(PROJECT_ROOT, "docker", "clock-sync.sh")
WORKFLOW_PUBLISH_PATH = os.path.join(PROJECT_ROOT, ".github", "workflows", "docker-publish.yml")
WORKFLOW_CHECKER_PATH = os.path.join(PROJECT_ROOT, ".github", "workflows", "update-checker.yml")
WORKFLOW_NTP_PATH = os.path.join(PROJECT_ROOT, ".github", "workflows", "ntp-verifier.yml")
WORKFLOW_CI_TESTS_PATH = os.path.join(PROJECT_ROOT, ".github", "workflows", "ci-tests.yml")
UPDATE_LIB_PATH = os.path.join(PROJECT_ROOT, ".github", "scripts", "update_lib.sh")


class TestUnboundConfiguration(unittest.TestCase):
    """Validate unbound-pihole.conf parameters and performance tuning."""

    @classmethod
    def setUpClass(cls):
        with open(UNBOUND_CONF_PATH, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_serve_expired_rfc8767(self):
        """Verify RFC 8767 serve-expired is enabled with adequate TTL and timeout."""
        self.assertRegex(self.content, r"serve-expired:\s+yes", "serve-expired must be enabled")
        self.assertRegex(self.content, r"serve-expired-ttl:\s+86400", "serve-expired-ttl must be 86400 (24h)")
        self.assertRegex(self.content, r"serve-expired-client-timeout:\s+1800", "serve-expired-client-timeout must be 1800ms")

    def test_prefetch_and_prefetch_key(self):
        """Verify both record prefetching and DNSKEY prefetching are active."""
        self.assertRegex(self.content, r"prefetch:\s+yes", "prefetch must be enabled")
        self.assertRegex(self.content, r"prefetch-key:\s+yes", "prefetch-key must be enabled")

    def test_cache_and_buffer_sizing(self):
        """Verify memory cache and socket buffer sizing."""
        self.assertRegex(self.content, r"msg-cache-size:\s+64m", "msg-cache-size must be at least 64m")
        self.assertRegex(self.content, r"rrset-cache-size:\s+128m", "rrset-cache-size must be at least 128m")
        self.assertRegex(self.content, r"so-rcvbuf:\s+4m", "so-rcvbuf must be configured")
        self.assertRegex(self.content, r"so-sndbuf:\s+4m", "so-sndbuf must be configured")
        self.assertRegex(self.content, r"num-queries-per-thread:\s+4096", "num-queries-per-thread must be 4096")

    def test_dnssec_and_root_anchor(self):
        """Verify DNSSEC hardening and root key trust anchor path."""
        self.assertRegex(self.content, r'auto-trust-anchor-file:\s*"/var/lib/unbound/root\.key"')
        self.assertRegex(self.content, r"harden-dnssec-stripped:\s+yes")
        self.assertRegex(self.content, r"harden-glue:\s+yes")

    def test_privacy_and_hardening(self):
        """Verify privacy flags and access controls."""
        self.assertRegex(self.content, r"hide-identity:\s+yes")
        self.assertRegex(self.content, r"hide-version:\s+yes")
        self.assertRegex(self.content, r"harden-below-nxdomain:\s+yes")
        self.assertRegex(self.content, r"qname-minimisation:\s+yes")
        self.assertRegex(self.content, r"access-control:\s+127\.0\.0\.1/32\s+allow")
        self.assertRegex(self.content, r"access-control:\s+0\.0\.0\.0/0\s+refuse")


class TestDockerfileHardening(unittest.TestCase):
    """Validate Dockerfile build dependencies, stripping, shared libraries, and safety checks."""

    @classmethod
    def setUpClass(cls):
        with open(DOCKERFILE_PATH, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_bind_tools_installed(self):
        """Verify bind-tools (dig) is included in runtime stage for healthchecks."""
        self.assertIn("bind-tools", self.content, "bind-tools must be present in runtime apk add")

    def test_libunbound_shared_library_copied(self):
        """Verify libunbound.so* is copied from builder stage."""
        self.assertIn(
            "COPY --from=builder /usr/lib/libunbound* /usr/lib/",
            self.content,
            "Shared libunbound libraries must be copied to runtime stage",
        )

    def test_binary_stripping_in_builder(self):
        """Verify debug symbols are stripped in builder stage."""
        self.assertRegex(
            self.content,
            r"strip\s+/usr/sbin/unbound\*",
            "strip command must be run on compiled binaries",
        )

    def test_safe_root_hints_download(self):
        """Verify root hints download asserts file existence and non-zero size."""
        self.assertIn("-s /var/lib/unbound/root.hints", self.content, "Must assert root hints size > 0")
        self.assertNotIn("wget ... | tee", self.content)

    def test_legacy_artifacts_and_apk_cache_clean(self):
        """Verify legacy lighttpd/s6 dirs and redundant apk update are removed."""
        self.assertNotIn("lighttpd-external.conf", self.content, "Legacy lighttpd config must be removed")
        self.assertNotIn("/etc/services.d/unbound", self.content, "Unused s6 v2 service dir should be removed")
        self.assertNotIn("apk update", self.content, "apk add --no-cache does not need separate apk update")

    def test_source_download_has_timeout_and_retries(self):
        """Verify Unbound tarball wget uses explicit timeout and retries."""
        self.assertRegex(self.content, r"wget\b.*--timeout=\d+.*--tries=\d+.*unbound\.tar\.gz")

    def test_edns_cap_set_through_ftl(self):
        """Pi-hole v6 applies dnsmasq lines from FTLCONF, not from a hidden dnsmasq.d file."""
        self.assertIn(
            "FTLCONF_misc_dnsmasq_lines=edns-packet-max=1232",
            self.content,
            "Image must set the EDNS cap through FTL so a bind mount cannot hide it",
        )


class TestCustomEntrypoint(unittest.TestCase):
    """Validate custom-entrypoint.sh supervision and error handling."""

    @classmethod
    def setUpClass(cls):
        with open(ENTRYPOINT_PATH, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_preflight_checkconf(self):
        """Verify entrypoint runs unbound-checkconf before daemon launch."""
        self.assertIn("unbound-checkconf", self.content)

    def test_root_anchor_initialization(self):
        """Verify entrypoint initializes DNSSEC root key if missing."""
        self.assertIn("unbound-anchor", self.content)
        self.assertIn("/var/lib/unbound/root.key", self.content)

    def test_fail_fast_on_startup_failure(self):
        """Verify entrypoint aborts container execution (exit 1) if Unbound fails."""
        self.assertRegex(self.content, r"exit 1")
        active_exits = [line for line in self.content.splitlines() if line.strip() == "exit 1"]
        self.assertGreaterEqual(len(active_exits), 1, "At least one active exit 1 must guard startup failure")

    def test_zombie_safe_process_check(self):
        """Verify Unbound startup check inspects /proc state rather than ps -p alone."""
        self.assertIn("/proc/$UNBOUND_PID/stat", self.content)
        self.assertNotIn("ps -p", self.content)

    def test_shell_syntax_valid(self):
        """Verify the container scripts pass shell syntax check when sh/bash is available."""
        git_bash = r"C:\Program Files\Git\bin\bash.exe"
        if os.name == "nt" and os.path.exists(git_bash):
            bash = git_bash
        else:
            bash = shutil.which("bash")
        if not bash:
            self.skipTest("No POSIX shell available on host")
        for script in ("docker/custom-entrypoint.sh", "docker/clock-sync.sh"):
            res = subprocess.run([bash, "-n", script], cwd=PROJECT_ROOT, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"Syntax error in {script}: {res.stderr}")


class TestSupervisionAndHealthcheck(unittest.TestCase):
    def test_unbound_is_supervised(self):
        with open(ENTRYPOINT_PATH, "r", encoding="utf-8") as f:
            entrypoint = f.read()
        supervise = entrypoint.find("supervise_unbound &")
        self.assertGreater(supervise, 0)
        self.assertGreater(entrypoint.find("exec /usr/bin/start.sh"), supervise)

    def test_healthcheck_requires_an_address_from_both_daemons(self):
        """dig +short exits 0 on SERVFAIL, so its exit code alone proves nothing."""
        with open(DOCKERFILE_PATH, "r", encoding="utf-8") as f:
            health = f.read().split("HEALTHCHECK", 1)[1].split("ENTRYPOINT", 1)[0]
        self.assertIn("-p 5335", health)
        self.assertEqual(health.count("grep -qE '^[0-9]+[.]'"), 2)

    def test_root_hints_restored_from_image(self):
        with open(ENTRYPOINT_PATH, "r", encoding="utf-8") as f:
            entrypoint = f.read()
        self.assertIn("cp /usr/share/unbound/root.hints /var/lib/unbound/root.hints", entrypoint)


class TestPublishWorkflow(unittest.TestCase):
    """Validate docker-publish.yml workflow triggers, native ARM64 matrix, and cache optimization."""

    @classmethod
    def setUpClass(cls):
        with open(WORKFLOW_PUBLISH_PATH, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_tag_triggers(self):
        """Verify workflow triggers on both 20* and v* release tag patterns."""
        self.assertIn("'20*'", self.content)
        self.assertIn("'v*'", self.content)

    def test_gha_cache_efficiency(self):
        """Verify local test build does not export cache-to, while digest push exports scoped cache."""
        test_step = re.search(r"name:\s*Build Local Test Image.*?(?=\n\s*-\s*name:)", self.content, re.DOTALL)
        self.assertIsNotNone(test_step, "Build Local Test Image step must exist")
        self.assertNotIn("cache-to:", test_step.group(0), "Test build step should not export cache-to")

        push_step = re.search(r"name:\s*Push Arch Image by Digest.*?(?=\n\s*-\s*name:)", self.content, re.DOTALL)
        self.assertIsNotNone(push_step, "Push Arch Image by Digest step must exist")
        self.assertRegex(push_step.group(0), r"cache-to:\s*type=gha,mode=max,scope=")

    def test_native_arm64_matrix_and_manifest(self):
        """Verify parallel native amd64 + ubuntu-24.04-arm matrix and imagetools manifest merge."""
        self.assertIn("ubuntu-24.04-arm", self.content)
        self.assertIn("linux/amd64", self.content)
        self.assertIn("linux/arm64", self.content)
        self.assertIn("provenance: false", self.content)
        self.assertIn("docker buildx imagetools create", self.content)

    def test_integration_tests_verify_version_and_dnssec(self):
        """Verify integration test asserts Unbound version match, DNSSEC ad flag, and logs on failure."""
        self.assertIn("UNBOUND_VERSION_CLEAN", self.content)
        self.assertIn("+dnssec", self.content)
        self.assertIn("docker logs pihole-test", self.content)


class TestNtpServersConfig(unittest.TestCase):
    """Validate docker/ntp-servers.conf providers and Anycast IP formatting."""

    NTP_CONF_PATH = os.path.join(PROJECT_ROOT, "docker", "ntp-servers.conf")

    @classmethod
    def setUpClass(cls):
        with open(cls.NTP_CONF_PATH, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_tier1_providers_present(self):
        """Verify 5 Tier-1 Anycast NTP providers are present."""
        providers = ["CLOUDFLARE", "GOOGLE", "NIST", "APPLE", "MICROSOFT"]
        for p in providers:
            self.assertIn(p, self.content, f"Provider {p} must be defined in ntp-servers.conf")

    def test_ip_format_validity(self):
        """Verify each provider line has valid IPv4 syntax."""
        ip_regex = re.compile(r"^[A-Z0-9_-]+\|[a-z0-9.-]+\|\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")
        lines = [line.strip() for line in self.content.splitlines() if line.strip() and not line.startswith("#")]
        self.assertGreaterEqual(len(lines), 10, "At least 10 provider lines (2 per provider) expected")
        for line in lines:
            self.assertTrue(ip_regex.match(line), f"Malformed NTP provider entry: {line}")

    def test_dual_ip_redundancy_per_provider(self):
        """Verify each Tier-1 provider has at least 2 distinct IPs configured for high availability."""
        providers = ["CLOUDFLARE", "GOOGLE", "NIST", "APPLE", "MICROSOFT"]
        lines = [line.strip() for line in self.content.splitlines() if line.strip() and not line.startswith("#")]
        for p in providers:
            matching = [line.split("|")[2] for line in lines if line.startswith(f"{p}|")]
            self.assertGreaterEqual(len(matching), 2, f"Provider {p} must have at least 2 IP entries")
            self.assertEqual(len(matching), len(set(matching)), f"Provider {p} must not contain duplicate IPs")

    def test_ntp_workflow_separated_and_weekly(self):
        """Verify NTP verifier runs on dedicated weekly schedule and removed from hourly update checker."""
        with open(WORKFLOW_NTP_PATH, "r", encoding="utf-8") as f:
            ntp_wf = f.read()
        self.assertIn("cron: '0 0 * * 0'", ntp_wf, "NTP verifier must run weekly on Sunday")
        self.assertIn("workflow_dispatch:", ntp_wf)
        self.assertIn("probe_ntp_udp", ntp_wf)
        self.assertIn('grep -q "|${cand}$" "$CONF_FILE"', ntp_wf, "NTP verifier must not duplicate IPs already in CONF_FILE")

        with open(WORKFLOW_CHECKER_PATH, "r", encoding="utf-8") as f:
            checker_wf = f.read()
        self.assertNotIn("Verify and Refresh NTP Fallback IPs", checker_wf, "Update checker must not run hourly NTP updates")


class TestClockResuscitation(unittest.TestCase):
    """Validate how clock recovery is wired. test_clock_sync.py covers its behaviour."""

    @classmethod
    def setUpClass(cls):
        with open(ENTRYPOINT_PATH, "r", encoding="utf-8") as f:
            cls.entrypoint = f.read()
        with open(DOCKERFILE_PATH, "r", encoding="utf-8") as f:
            cls.dockerfile = f.read()
        with open(CLOCK_SYNC_PATH, "r", encoding="utf-8") as f:
            cls.clock_sync = f.read()

    def test_build_epoch_generated_and_used(self):
        """The image build time is the floor for a plausible clock."""
        self.assertIn("date -u +%s > /etc/build_epoch", self.dockerfile)
        self.assertIn("/etc/build_epoch", self.clock_sync)

    def test_clock_sync_installed_and_started(self):
        """The guard runs beside Pi-hole and can be turned off."""
        self.assertIn("COPY clock-sync.sh /usr/local/bin/clock-sync.sh", self.dockerfile)
        self.assertIn("AUTO_TIME_SYNC", self.entrypoint)
        guard = self.entrypoint.find("clock-sync.sh guard &")
        self.assertGreater(guard, 0)
        self.assertGreater(self.entrypoint.find("exec /usr/bin/start.sh"), guard)

    def test_checks_local_router_gateway(self):
        """Verify the default gateway is extracted safely."""
        self.assertIn("ip route", self.clock_sync)
        self.assertIn("/^default via /", self.clock_sync)

    def test_ntp_timeout_and_http_guards(self):
        """Verify NTP probe is bounded by timeout and HTTP probe avoids HTTPS redirect loops and CRs."""
        self.assertIn("timeout 5 busybox ntpd", self.clock_sync)
        self.assertIn("--max-redirect=0", self.clock_sync)
        self.assertIn("tr -d '\\r'", self.clock_sync)


class TestWorkflowSafetyAndCI(unittest.TestCase):
    """Validate CI workflow concurrency, rebase safety, shared scripts, and YAML validity."""

    def test_workflows_have_concurrency_and_autostash(self):
        for path in (WORKFLOW_PUBLISH_PATH, WORKFLOW_CHECKER_PATH, WORKFLOW_NTP_PATH, WORKFLOW_CI_TESTS_PATH):
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("concurrency:", content, f"Missing concurrency group in {path}")

        for git_writer in (WORKFLOW_CHECKER_PATH, WORKFLOW_NTP_PATH):
            with open(git_writer, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("--autostash", content, f"Missing --autostash rebase safety in {git_writer}")

    def test_update_checker_uses_shared_lib_and_no_timestamp_spam(self):
        self.assertTrue(os.path.exists(UPDATE_LIB_PATH), "Shared update_lib.sh must exist")
        with open(WORKFLOW_CHECKER_PATH, "r", encoding="utf-8") as f:
            checker = f.read()
        self.assertIn("source .github/scripts/update_lib.sh", checker)
        self.assertNotIn("_Last checked:", checker, "Volatile timestamp should not spam hourly commits")

    def test_ci_tests_workflow_runs_all_suites(self):
        with open(WORKFLOW_CI_TESTS_PATH, "r", encoding="utf-8") as f:
            ci = f.read()
        self.assertIn("test_container_config.py", ci)
        self.assertIn("test_security_eval.py", ci)
        self.assertIn("test_security_eval.sh", ci)
        self.assertIn("test_clock_sync.py", ci)
        self.assertIn("test_autoupdate_scripts.py", ci)

    def test_only_master_and_tags_publish(self):
        """A manual run on a feature branch must not move :latest."""
        with open(WORKFLOW_PUBLISH_PATH, "r", encoding="utf-8") as f:
            job = f.read().split("  publish-manifest:", 1)[1]
        self.assertIn("if: github.ref == 'refs/heads/master' || startsWith(github.ref, 'refs/tags/')", job)

    def test_unpublished_version_is_rebuilt(self):
        """VERSION is committed before the build, so a failed build needs a retry path."""
        with open(WORKFLOW_CHECKER_PATH, "r", encoding="utf-8") as f:
            checker = f.read()
        self.assertIn("ghcr_manifest_status", checker)
        self.assertIn("needs.check-versions.outputs.rebuild == 'true'", checker)

    def test_yaml_files_parse_cleanly(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed")
        yaml_files = [
            WORKFLOW_PUBLISH_PATH,
            WORKFLOW_CHECKER_PATH,
            WORKFLOW_NTP_PATH,
            WORKFLOW_CI_TESTS_PATH,
        ]
        compose = os.path.join(PROJECT_ROOT, "local-deploy", "docker-compose.yml")
        if os.path.exists(compose):
            yaml_files.append(compose)
        for yf in yaml_files:
            with open(yf, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            self.assertIsInstance(data, dict, f"Invalid YAML mapping in {yf}")


class TestPublishedQuickStart(unittest.TestCase):
    """The public README is the contract for how the two daemons are wired."""

    @classmethod
    def setUpClass(cls):
        readme = os.path.join(PROJECT_ROOT, "README.md")
        with open(readme, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_quick_start_uses_v6_upstream_and_sys_time(self):
        self.assertIn("FTLCONF_dns_upstreams: '127.0.0.1#5335'", self.content)
        self.assertNotIn("PIHOLE_DNS_:", self.content)
        self.assertIn("SYS_TIME", self.content)

    def test_hardened_capability_block_is_complete(self):
        """Without these, the container exits at startup or Unbound cannot be restarted."""
        block = re.search(r"cap_drop:\s*\n\s*- ALL.*?```", self.content, re.DOTALL)
        self.assertIsNotNone(block)
        for cap in ("NET_BIND_SERVICE", "CHOWN", "SETUID", "SETGID", "DAC_OVERRIDE", "FOWNER", "SETFCAP", "KILL", "SYS_TIME"):
            self.assertRegex(block.group(0), rf"- {cap}\b")

    def test_readme_has_no_emojis(self):
        """Keep emojis out of README.md."""
        emoji_re = re.compile(
            r"[\U0001F1E6-\U0001FAFF\u2600-\u27BF\u231A-\u23FF\u2B50\u2B55\uFE0F\u200D]"
        )
        matches = []
        for lineno, line in enumerate(self.content.splitlines(), 1):
            found = emoji_re.findall(line)
            if found:
                matches.append(f"line {lineno}: {''.join(found)}")
        self.assertEqual(matches, [], f"README.md must not contain emojis: {matches}")

    def test_readme_has_no_leading_dash_emoji_anchors(self):
        """Internal heading anchors must not have a leading '-' left over from removed emojis."""
        self.assertNotRegex(self.content, r"\]\(#-[a-z0-9]")


if __name__ == "__main__":
    unittest.main(verbosity=2)
