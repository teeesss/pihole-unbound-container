# Review Brief: Pi-hole + Unbound Container

A brief for a second reviewer (LLM or person) doing an independent deep dive.

- **Written:** 2026-12-29. It describes the working tree on top of `master` at `fa0bc49`. The fixes in section 5 are **uncommitted** and are **not in the published image**.
- **Defect history:** D1-D15 were found at `fa0bc49`, and D16 while fixing them. "Before" text describes that commit.
- **Short starting point:** [`HANDOFF.md`](HANDOFF.md). **Backlog:** `TASKS.md` (see [Pending Items](#8-pending-items)).

Evidence labels used throughout:

| Label | Meaning |
|---|---|
| **Verified** | Run or observed on 2026-12-29; the result is stated |
| **Assumed** | Plausible explanation, not checked |
| **Unknown** | Not determined |

---

## 1. Context

### Purpose

One container that runs Pi-hole v6 (ad-blocking DNS, web UI) and an Unbound recursive DNSSEC resolver compiled from source. A GitHub Actions pipeline follows upstream releases and publishes `linux/amd64` and `linux/arm64` images to `ghcr.io/teeesss/pihole-unbound-container`. A specific goal is surviving cold boots on hosts without a hardware clock (Raspberry Pi), where a wrong clock makes DNSSEC validation, and so all DNS, fail.

### Architecture

```
LAN client -> :53 Pi-hole FTL -> 127.0.0.1:5335 Unbound -> root / TLD / authoritative servers
```

Container start, in `docker/custom-entrypoint.sh`:

1. If the clock is before the image build date: one `clock-sync.sh check` in the foreground (about 10s at most)
2. DNSSEC trust anchor; root hints restored from `/usr/share/unbound/root.hints` if missing
3. `unbound-checkconf`, start Unbound, check it after 1 second
4. In the background: `supervise_unbound` (restarts Unbound) and `clock-sync.sh guard` (checks the clock until one check succeeds)
5. `exec /usr/bin/start.sh`, the stock Pi-hole entrypoint

Release pipeline:

1. `update-checker.yml` (cron `0 * * * *`) finds upstream releases and waits out a cooling buffer: 12h security, 24h standard, 0h forced.
2. It commits `VERSION`, pushes a tag, creates a GitHub Release, then calls `docker-publish.yml`.
3. `docker-publish.yml` runs unit tests, builds and integration-tests each architecture natively, pushes by digest, and merges the manifest (only from `master` or a tag).
4. If the image for the current `VERSION` is missing from GHCR, the next checker run builds it again.

### Key files

| Path | Role |
|---|---|
| `docker/Dockerfile` | Multi-stage build |
| `docker/custom-entrypoint.sh` | Startup, trust anchor, Unbound supervision |
| `docker/clock-sync.sh` | Clock check and recovery: `plausible`, `check`, `guard` |
| `docker/unbound-pihole.conf` | Unbound config, installed as `/etc/unbound/unbound.conf.d/pi-hole.conf` |
| `docker/ntp-servers.conf` | 10 fallback NTP addresses, rewritten weekly by CI |
| `VERSION` | Versions being built (now `2026.12.0` / `release-1.26.3`) |
| `.github/scripts/update_lib.sh` | Release filter, downgrade guard, security classification |
| `.github/workflows/update-checker.yml` | Upstream check and promotion |
| `.github/workflows/docker-publish.yml` | Test, build, publish |
| `.github/workflows/ntp-verifier.yml` | Weekly NTP address audit |
| `.github/workflows/ci-tests.yml` | Unit and syntax checks on push/PR |
| `environment/tests/` | Test suites, see [`TEST_GUIDE.md`](TEST_GUIDE.md) |

`local-deploy/`, `TASKS.md`, `PROJECT_STATUS.md`, `CLAUDE.md`, `GEMINI.md` and `knowledge.md` exist only in the maintainer's working copy (gitignored). A GitHub clone does not contain them.

### Set up, run, test

- **Run:** the Compose file in [`README.md`](README.md#-quick-start).
- **Build:** `UNBOUND_VERSION` is required, and the build stops without it:

  ```bash
  . ./VERSION
  docker build --build-arg PIHOLE_VERSION="$PIHOLE_VERSION" \
    --build-arg UNBOUND_VERSION="$UNBOUND_VERSION" -t pihole-unbound:local docker
  ```
- **Test:** commands and results in [section 7](#7-verification).

---

## 2. Recent Work

| When | Change | Why |
|---|---|---|
| 2026-12-29, uncommitted | Fixes for D1-D5, D7, D8 and D10-D16 (section 5) | Defects found in the first review pass |
| 2026-12-28 `fa0bc49` | Root hints fallback downloads to a temp file, validates, then renames. Adds `test_autoupdate_scripts.py` | A partial download could leave a broken hints file. Never published; now replaced by a copy of the hints inside the image (D14) |
| 2026-12-21 `87fa872` | Bot: Pi-hole 2026.12.0 + Unbound 1.26.3 | Upstream release |
| 2026-12-10 `cf791f0` | Bot: Pi-hole 2026.11.0 + Unbound 1.26.3 | Upstream release |
| 2026-11-01 to 12-20 | Seven `chore(ntp)` commits | Weekly verifier replacing addresses, mostly Apple (D13) |
| 2026-11-26 `51cf164` | Native ARM64 build matrix, `update_lib.sh` extracted, `ci-tests.yml` added, entrypoint and Dockerfile hardened | QEMU ARM64 builds were slow; the tests did not exercise the production shell functions |

Decisions worth knowing before changing anything:

- **NTP before HTTP `Date`.** All servers are asked at once, and the time most of them agree on wins. A clock that looks possible is only changed when two servers agree.
- **The clock is checked against the network on every start**, not only against the build date, because a stale clock can be later than the build date (D3). The cost is a few NTP queries per start; `AUTO_TIME_SYNC=false` turns it off.
- **A dead Unbound is restarted in place** rather than ending the container, so Pi-hole and its web page stay up.
- **Pi-hole and Unbound promote independently**, so one cooling release does not hold back the other.
- **`workflow_call`** links checker to publisher, because pushes made with `GITHUB_TOKEN` do not trigger other workflows.
- **Unbound is compiled from source** so the exact upstream tag is used rather than the distro package.
- **The EDNS cap is set through `FTLCONF_misc_dnsmasq_lines`**, because Pi-hole v6 ignores `/etc/dnsmasq.d` by default.

---

## 3. What to Review, in Priority Order

1. **`docker/clock-sync.sh`.** It can change the *host's* clock. Look at `pick_offset` (who is trusted), the parsing of BusyBox `ntpd` output, and `guard_clock`, which kills Unbound after a correction.
2. **`supervise_unbound` in `docker/custom-entrypoint.sh`.** It keeps running under Pi-hole's PID 1. Look at shutdown and at repeated crashes.
3. **`update-checker.yml`, step `registry` and the build job condition.** New, and never run on GitHub. An image that can never build is retried on every scheduled run.
4. **`docker-publish.yml`: the `publish-manifest` condition, labels, and the new kill test.** Also never run on GitHub.
5. **`.github/scripts/update_lib.sh`.** Decides which upstream releases are trusted and how fast.
6. **`docker/Dockerfile`.** The source tarball is not verified.
7. **`ntp-verifier.yml`.** Commits to `master` unattended.
8. **`environment/tests/test_container_config.py`.** Mostly asserts that text is present. `test_clock_sync.py` tests behavior.

---

## 4. What to Investigate

Open questions, not confirmed defects.

- **Slow hardware:** is the 1-second Unbound start check long enough on an old Pi? The arm64 image passed in an emulated VM, not on a real Pi.
- **Clock trust:** NTP and HTTP `Date` are both unauthenticated. Is a majority of public servers enough, given the clock decides which DNSSEC signatures are valid?
- **Supply chain:** the Unbound tarball has no checksum or signature check, and Actions are pinned by major tag.
- **`update-checker.yml` requests `pull-requests: write`.** No `gh pr` call exists. Is it still needed?
- **`so-rcvbuf`/`so-sndbuf: 4m`** depend on the host's `net.core.rmem_max`/`wmem_max`. Behavior on a host with a lower limit is **unknown**.
- **First start with the container as its own resolver (`dns: 127.0.0.1`) and an empty `/etc/pihole`:** DNS was not up after 240s, on both the old and the new image, because Pi-hole waits for DNS to download its lists. The README warns about it.

---

## 5. Defects and Fixes

"Fixed" means changed and tested in the working tree. None of it is published (D6).

| # | Defect at `fa0bc49` | Severity | Status | Fix, and how it was tested |
|---|---|---|---|---|
| D1 | Healthcheck stays `healthy` while every lookup returns `SERVFAIL`, because `dig +short` exits 0 with no output | High | Fixed | An address is required from both daemons, in the image's `HEALTHCHECK` and the README. Exits 1 with broken DNSSEC, 0 when good |
| D2 | Failed clock recovery blocks startup: 14 min 12 s measured (`wget` without `--tries`) | High | Fixed | All servers asked at once, each with a time limit. Startup delay on total failure: 9s |
| D3 | A clock wrong within the build year is not detected | High | Fixed | Compared with time servers on every start. 60 days back and 40 days ahead corrected in a VM. The published image left the same clock broken (100s) when Pi-hole's own NTP client could not help |
| D4 | Recovery is never retried | Medium | Fixed | `guard` retries after 30s, doubling to 1h. Network enabled at 45s: clock corrected at 58s |
| D5 | Unbound is not restarted if it dies | High | Fixed | `supervise_unbound`. Back about 3s after `kill -9`; crash loop waits 1, 2, 4, 8s; `docker stop` still exits 0 |
| D6 | Changes on `master` do not reach users until the next release or a manual run | Medium | **Open** | A release decision for the maintainer |
| D7 | A promotion that fails after `VERSION` is pushed is never retried | Medium | Fixed, **not run on GitHub** | The checker rebuilds when the image tag is missing. The registry lookup returned 200 for a real tag and 404 for a false one |
| D8 | `test_autoupdate_scripts.py` fails on a clean clone and is not in CI | Medium | Fixed | Skips when `local-deploy/` is absent (4 skipped in a clean copy); added to CI |
| D9 | The "hourly" checker runs every 2.5-26.4h (median 6.8h) | Medium | **Open** | Cause assumed to be GitHub's scheduler. Recommendation: accept it |
| D10 | A build without `UNBOUND_VERSION` hides the real error | Low | Fixed | Stops at once with a clear message |
| D11 | A manual run from any branch can move `:latest`. Confirmed: branch run 45948921527 | Medium | Fixed, **not run on GitHub** | `publish-manifest` runs only for `master` and tags |
| D12 | Image labels say `nightly` and name the commit before the version bump | Low | Fixed, **not run on GitHub** | Explicit version and revision labels |
| D13 | The NTP verifier replaces addresses that still work | Low | Fixed | An address that answers NTP is kept. Script run in a temporary copy: `17.253.2.37` was missing from DNS and was kept; with the probe forced to fail it was replaced |
| D14 | Missing root hints stop the container | Low | Fixed | Restored from a copy in the image. Tested with an empty `/var/lib/unbound` |
| D15 | A failed release-date lookup restarts the cooling period | Low | Fixed, **not run on GitHub** | Reuses the date in `PENDING_RELEASES.md`; the function has unit tests |
| D16 | The README's `cap_drop: ALL` example does not start (exit 1) | Medium | Fixed | Working capability list in the README, tested on both images |

### Reproduce the main cases

Use throwaway containers with no published ports, on a machine that is not serving DNS. With an auto-restart tool such as `autoheal`, add `--no-healthcheck` to tests that are meant to fail.

```bash
IMG=pihole-unbound:local     # built as in section 1; use the published image to see the old behavior

# D1: broken DNSSEC must be reported as unhealthy
printf 'server:\n    val-override-date: "20200101000000"\n' > zz-clock.conf
docker run -d --name review-d1 -e FTLCONF_dns_upstreams='127.0.0.1#5335' \
  -v "$PWD/zz-clock.conf:/etc/unbound/unbound.conf.d/zz-clock.conf:ro" "$IMG"
sleep 180; docker inspect -f '{{.State.Health.Status}}' review-d1     # unhealthy

# D5: Unbound must come back
docker run -d --name review-d5 -e FTLCONF_dns_upstreams='127.0.0.1#5335' "$IMG"
sleep 40; docker exec review-d5 pkill -9 unbound; sleep 5
docker exec review-d5 dig @127.0.0.1 -p 5335 google.com +short        # an address
```

For D2-D4, use a disposable VM: with `SYS_TIME` the container changes the host clock. Stop the VM's own time service, set its clock with `date -s`, and start the container with `--cap-add SYS_TIME`.

### Checked and ruled out

- `is_security_release` failing on very long release notes (SIGPIPE under `pipefail`): classified correctly at 1,000 and 200,000 bytes.
- Starting offline without a trust anchor: `unbound-anchor` exits 1 but writes `root.key`, and the config check passes.
- Rollback after a database migration: `2026.11.0-1.26.3` starts on a volume used by 2026.12.0.

---

## 6. What to Improve (Not Defects)

- **Integration test:** CI now kills Unbound and expects it back. A `SERVFAIL` case that must be `unhealthy` is still missing.
- **Lint:** `shellcheck` covers the two container scripts. `hadolint` and `actionlint` are not in CI; `actionlint` reports only style notes.
- **NTP list:** still repeated in the README, which can lag behind `ntp-servers.conf`.
- **Supply chain:** verify the Unbound tarball; pin Actions by commit.
- **Simplify:** `docker/99-edns.conf` duplicates `FTLCONF_misc_dnsmasq_lines`. The LAN `access-control` entries have no effect while Unbound listens only on 127.0.0.1.

---

## 7. Verification

Suites and commands are in [`TEST_GUIDE.md`](TEST_GUIDE.md), results in [`TEST_RESULTS.md`](TEST_RESULTS.md).

### Not tested

- Any changed workflow on GitHub. `actionlint` and the local tests cover syntax and the shell functions only.
- A **new** arm64 build. The changed scripts and config were tested on top of the published arm64 image, in an emulated VM.
- A real Raspberry Pi.
- Live runs of the maintainer's local deployment scripts.

---

## 8. Pending Items

The backlog is **`TASKS.md`**, under "Active". It is gitignored, so the link only works in the maintainer's working copy: [`TASKS.md`](TASKS.md). Still open:

| Item | Defects | Priority | Waiting for |
|---|---|---|---|
| T5. Commit, push and publish the fixes | D6 | High | Maintainer's approval |
| T1. Strict healthcheck in the maintainer's live Compose file | D1 | High | Maintainer's approval (short DNS interruption) |
| T6. Confirm the workflow changes on GitHub | D7, D11, D12, D15 | Medium | T5 |
| T8. Schedule gaps | D9 | Medium | Maintainer's decision |
| T11. Local deployment leftovers | none | Low | Maintainer's decision |
| T12. Container health telemetry | none | Low | Maintainer's decision |

---

## 9. Reviewer Instructions

1. **Verify every claim here against the code.** Line numbers drift, and items marked "Assumed" or "Unknown" may be wrong.
2. **Look for problems not listed.** Section 3 says where they would hurt most.
3. **Support each finding with evidence:** a command and its output, or a file and line.
4. **Fix in priority order**, one defect at a time. Add a test that fails before the fix and passes after.
5. **Re-test after each fix** with the suites in `TEST_GUIDE.md` and the runtime cases in section 5.
6. **Do not test on a machine that is serving DNS.** Never give a test container `SYS_TIME` there: it changes the host clock.
7. **Update the records:** this file, `TASKS.md`, `README.md`, and `TEST_RESULTS.md`. Remove a defect here only when its fix is tested, and say whether it is in a published image (D6).
8. **Keep private data out.** The repository is public, and this file and `HANDOFF.md` are not gitignored.
