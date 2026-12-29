#!/usr/bin/env python3
"""
Behaviour tests for docker/clock-sync.sh. The script runs unchanged; the clock,
the time servers and the network are replaced by stub commands on PATH.
"""

import os
import shutil
import subprocess
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLOCK_SYNC = os.path.join(PROJECT_ROOT, "docker", "clock-sync.sh")

BUILD = 1790000000
TRUE_TIME = BUILD + 30 * 86400
DAY = 86400

STUBS = {
    # The clock is a file. FAKE_NO_SYS_TIME makes setting it fail.
    "date": """
for a in "$@"; do case "$a" in @*) value=${a#@} ;; esac; done
case "$*" in
    *"-s "*) [ -z "$FAKE_NO_SYS_TIME" ] || exit 1; echo "$value" > "$STATE/clock" ;;
    *"-d "*) exec REAL_DATE "$@" ;;
    *+%s*) cat "$STATE/clock" ;;
    *) echo "fake date" ;;
esac
""",
    # NTP_SERVERS holds "IP=TIME" words; only servers that were asked reply
    "busybox": """
[ ! -e "$STATE/offline" ] || exit 1
for pair in $NTP_SERVERS; do
    case " $* " in
        *" ${pair%=*} "*) printf 'ntpd: reply from %s: offset:%+d.250000 delay:0.01\\n' "${pair%=*}" $((${pair#*=} - $(cat "$STATE/clock"))) ;;
    esac
done
""",
    "wget": """
for url in "$@"; do :; done
for pair in $HTTP_SERVERS; do
    if [ "http://${pair%=*}" = "$url" ]; then
        printf '  Date: %s\\r\\n' "$(LC_ALL=C REAL_DATE -u -d "@${pair#*=}" '+%a, %d %b %Y %H:%M:%S GMT')" >&2
    fi
done
exit 8
""",
    "ip": 'echo "default via 192.0.2.1 dev eth0"\n',
    "killall": 'echo "$*" >> "$STATE/killed"\n',
    # The network comes up during the first wait
    "sleep": 'echo "$1" >> "$STATE/sleeps"; rm -f "$STATE/offline"\n',
}


class TestClockSync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = tmp.name
        self.bin = os.path.join(tmp.name, "bin")
        os.mkdir(self.bin)
        for name, body in STUBS.items():
            path = os.path.join(self.bin, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\n" + body.replace("REAL_DATE", shutil.which("date")))
            os.chmod(path, 0o755)
        self.write("build_epoch", str(BUILD))
        self.write("servers", "# comment\nA|a.example|198.51.100.1\nB|b.example|198.51.100.2\nC|c.example|198.51.100.3\n")

    def write(self, name, text):
        with open(os.path.join(self.state, name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name):
        path = os.path.join(self.state, name)
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def run_script(self, command, clock, **env):
        """Runs the script and returns (exit code, clock afterwards, output)."""
        self.write("clock", str(clock))
        res = subprocess.run(
            ["sh", CLOCK_SYNC, command],
            capture_output=True, text=True, timeout=30,
            env={
                "PATH": self.bin + os.pathsep + os.environ["PATH"],
                "STATE": self.state,
                "BUILD_EPOCH_FILE": os.path.join(self.state, "build_epoch"),
                "NTP_SERVERS_FILE": os.path.join(self.state, "servers"),
                **env,
            },
        )
        return res.returncode, int(self.read("clock")), res.stdout + res.stderr

    @staticmethod
    def servers(*times):
        return " ".join(f"198.51.100.{i}={t}" for i, t in enumerate(times, 1))

    def test_plausible(self):
        for clock, code in ((0, 1), (BUILD - 2 * DAY, 1), (BUILD, 0), (TRUE_TIME, 0), (2145916800, 1)):
            with self.subTest(clock=clock):
                self.assertEqual(self.run_script("plausible", clock)[0], code)

    def test_missing_build_epoch_still_rejects_1970(self):
        os.remove(os.path.join(self.state, "build_epoch"))
        self.assertEqual(self.run_script("plausible", 0)[0], 1)

    def test_correct_clock_is_left_alone(self):
        result = self.run_script("check", TRUE_TIME + 600, NTP_SERVERS=self.servers(TRUE_TIME, TRUE_TIME))
        self.assertEqual(result, (0, TRUE_TIME + 600, ""))

    def test_wrong_clock_is_corrected(self):
        for clock in (0, TRUE_TIME - 20 * DAY, TRUE_TIME + 40 * DAY):
            for source in ("NTP_SERVERS", "HTTP_SERVERS"):
                with self.subTest(clock=clock, source=source):
                    code, after, out = self.run_script("check", clock, **{source: self.servers(TRUE_TIME, TRUE_TIME)})
                    self.assertEqual(code, 0, out)
                    self.assertAlmostEqual(after, TRUE_TIME, delta=1)
                    self.assertIn(source[:4].strip("_").lower(), out)

    def test_one_server_is_enough_only_for_an_impossible_clock(self):
        one = self.servers(TRUE_TIME)
        self.assertAlmostEqual(self.run_script("check", 0, NTP_SERVERS=one)[1], TRUE_TIME, delta=1)
        code, after, _ = self.run_script("check", TRUE_TIME - 20 * DAY, NTP_SERVERS=one)
        self.assertEqual((code, after), (1, TRUE_TIME - 20 * DAY))

    def test_majority_wins_over_one_wrong_server(self):
        times = self.servers(TRUE_TIME + 90 * DAY, TRUE_TIME, TRUE_TIME)
        self.assertAlmostEqual(self.run_script("check", 0, NTP_SERVERS=times)[1], TRUE_TIME, delta=1)

    def test_server_times_before_the_build_are_ignored(self):
        times = self.servers(5, 5, TRUE_TIME)
        self.assertAlmostEqual(self.run_script("check", 0, NTP_SERVERS=times)[1], TRUE_TIME, delta=1)

    def test_custom_server_wins(self):
        servers = f"203.0.113.9={TRUE_TIME} " + self.servers(TRUE_TIME + 90 * DAY, TRUE_TIME + 90 * DAY)
        _, after, _ = self.run_script("check", 0, NTP_SERVERS=servers, CUSTOM_NTP_IPS="203.0.113.8,203.0.113.9")
        self.assertAlmostEqual(after, TRUE_TIME, delta=1)

    def test_missing_sys_time_is_reported(self):
        code, after, out = self.run_script(
            "check", 0, NTP_SERVERS=self.servers(TRUE_TIME), FAKE_NO_SYS_TIME="1")
        self.assertEqual((code, after), (1, 0))
        self.assertIn("SYS_TIME", out)

    def test_guard_retries_then_restarts_unbound(self):
        self.write("offline", "")
        code, after, out = self.run_script("guard", 0, NTP_SERVERS=self.servers(TRUE_TIME, TRUE_TIME))
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(after, TRUE_TIME, delta=1)
        self.assertEqual(self.read("sleeps").split(), ["30"])
        self.assertEqual(self.read("killed").split(), ["unbound"])

    def test_guard_does_not_restart_unbound_when_the_clock_was_right(self):
        self.assertEqual(self.run_script("guard", TRUE_TIME, NTP_SERVERS=self.servers(TRUE_TIME, TRUE_TIME))[0], 0)
        self.assertEqual(self.read("killed"), "")

    def test_unknown_command(self):
        self.assertEqual(self.run_script("nonsense", TRUE_TIME)[0], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
