import importlib.util
import os
import subprocess
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AUTOUPDATE_SH = os.path.join(PROJECT_ROOT, "local-deploy", "pihole-autoupdate.sh")
SENDMAIL_PY = os.path.join(PROJECT_ROOT, "local-deploy", "sendmail.py")


def load_sendmail_module():
    spec = importlib.util.spec_from_file_location("sendmail", SENDMAIL_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HAS_LOCAL_DEPLOY = os.path.exists(AUTOUPDATE_SH) and os.path.exists(SENDMAIL_PY)


@unittest.skipUnless(HAS_LOCAL_DEPLOY, "local-deploy/ is not in the public repository")
class TestSendmail(unittest.TestCase):
    def test_build_message_multipart_html_and_sender_name(self):
        sm = load_sendmail_module()
        msg = sm.build_message(
            "from@example.com",
            "a@example.com, b@example.com",
            "Subject",
            "Plain text",
            html_body="<p>HTML</p>",
            sender_name="Pihole Update",
        )
        self.assertEqual(msg["From"], "Pihole Update <from@example.com>")
        self.assertTrue(msg.is_multipart())
        payloads = msg.get_payload()
        self.assertEqual(len(payloads), 2)
        self.assertEqual(payloads[0].get_content_type(), "text/plain")
        self.assertEqual(payloads[1].get_content_type(), "text/html")

    def test_parse_recipients(self):
        sm = load_sendmail_module()
        self.assertEqual(
            sm.parse_recipients(" a@example.com , b@example.com ,, "),
            ["a@example.com", "b@example.com"],
        )


@unittest.skipUnless(HAS_LOCAL_DEPLOY, "local-deploy/ is not in the public repository")
class TestAutoupdateScript(unittest.TestCase):
    def test_bash_syntax_and_help(self):
        res = subprocess.run(["bash", "-n", AUTOUPDATE_SH], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        help_res = subprocess.run(["bash", AUTOUPDATE_SH, "--help"], capture_output=True, text=True)
        self.assertEqual(help_res.returncode, 0)
        self.assertIn("--check", help_res.stdout)
        self.assertIn("--test-notify", help_res.stdout)

    def test_release_comparison_and_log_dedup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = os.path.join(tmpdir, "test.log")
            script = f"""
                LOG="{log_file}"
                source "{AUTOUPDATE_SH}"
                echo "---SUMMARY---"
                format_pihole_summary "Core version is v6.7 (Latest: v6.7) Web version is v6.6.2 (Latest: v6.6.2) FTL version is v6.9.1 (Latest: v6.9.1)"
                echo "---MATCH---"
                pihole_release_status "Core version is v6.7 Web version is v6.6.2 FTL version is v6.9.1" "v6.7" "v6.6.2" "v6.9.1"
                echo "---BEHIND---"
                pihole_release_status "Core version is v6.6 Web version is v6.6.2 FTL version is v6.9.1" "v6.7" "v6.6.2" "v6.9.1"
                echo "---UNBOUND---"
                unbound_release_status "Version 1.26.3" "1.26.3"
                unbound_release_status "Version 1.26.2" "1.26.3"
                echo "---BADGE---"
                status_badge_html "UP TO DATE (Skipped pihole -up)"
                echo "---LOG_REDIRECT---"
                log "dedup-check-line" >> "{log_file}"
            """
            res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("Core v6.7 | Web v6.6.2 | FTL v6.9.1", res.stdout)
            self.assertIn("UP TO DATE|Matches latest Pi-hole (v6.7 / v6.6.2 / v6.9.1)", res.stdout)
            self.assertIn("BEHIND LATEST|Differs from latest: Core v6.6 -> v6.7", res.stdout)
            self.assertIn("UP TO DATE|Matches latest Unbound (1.26.3)", res.stdout)
            self.assertIn("BEHIND LATEST|Installed 1.26.2 (latest 1.26.3)", res.stdout)
            self.assertIn("#dcfce7", res.stdout)
            with open(log_file, "r", encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if "dedup-check-line" in ln]
            self.assertEqual(len(lines), 1, f"Expected 1 log line, got {lines}")


if __name__ == "__main__":
    unittest.main()
