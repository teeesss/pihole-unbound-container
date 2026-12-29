# Pi-hole + Unbound Container

[![Build and Publish](https://github.com/teeesss/pihole-unbound-container/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/teeesss/pihole-unbound-container/actions/workflows/docker-publish.yml)
[![Update Checker](https://github.com/teeesss/pihole-unbound-container/actions/workflows/update-checker.yml/badge.svg)](https://github.com/teeesss/pihole-unbound-container/actions/workflows/update-checker.yml)
[![CI Unit Tests](https://github.com/teeesss/pihole-unbound-container/actions/workflows/ci-tests.yml/badge.svg)](https://github.com/teeesss/pihole-unbound-container/actions/workflows/ci-tests.yml)
[![NTP Fallback Verifier](https://github.com/teeesss/pihole-unbound-container/actions/workflows/ntp-verifier.yml/badge.svg)](https://github.com/teeesss/pihole-unbound-container/actions/workflows/ntp-verifier.yml)

A **single-container**, self-updating DNS solution pairing [Pi-hole v6](https://pi-hole.net/) with a source-compiled [Unbound](https://nlnetlabs.nl/projects/unbound/about/) recursive DNSSEC resolver for `linux/amd64` and `linux/arm64`.

> [!NOTE]
> This repository provides an **automated container build and verification pipeline** tracking upstream releases (`VERSION` currently tracks Pi-hole `2026.12.0` + Unbound `release-1.26.3`). For general Pi-hole or Unbound product support, see [Reference & Support](#-reference--support).

---

## Contents

- [What Is This?](#what-is-this)
- [Quick Start](#-quick-start)
- [Verification](#-verification)
- [Configuration Reference](#-configuration-reference)
- [Cold-Boot DNSSEC & Time Recovery](#-cold-boot-dnssec--time-recovery-raspberry-pi--sbcs)
- [Advanced Configuration](#-advanced-configuration)
- [Updating, Pinning & Rollback](#-updating-pinning--rollback)
- [Troubleshooting](#-troubleshooting)
- [Automation Architecture](#-automation-architecture)
- [Contributing & Local Tests](#-contributing--local-tests)
- [Reference & Support](#-reference--support)

---

## What Is This?

Instead of running two separate containers or forwarding your DNS queries to third-party resolvers (`1.1.1.1`, `8.8.8.8`), this image packages both daemons inside one container:

```
LAN Client ─▶ Port 53 (Pi-hole FTL) ─▶ 127.0.0.1#5335 (Unbound) ─▶ Authoritative Root/TLD/NS
               │                         │
         Blocks ads &              Validates DNSSEC,
         trackers locally          minimizes QNAMEs,
                                   caches responses
```

- **Pi-hole (v6)** — Network-wide DNS sinkhole and embedded web admin UI (FTL).
- **Unbound** — Validating recursive resolver **compiled from source** during multi-stage Docker builds (`linux/amd64` and `linux/arm64`) to track exact upstream NLnetLabs tags rather than lagging distro packages.

> [!TIP]
> New to Pi-hole? Start with the [Pi-hole documentation](https://docs.pi-hole.net/). Want background on recursive DNS? Read the [Pi-hole + Unbound guide](https://docs.pi-hole.net/guides/dns/unbound/).

---

## 🚀 Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/install/).
- A host on your local network (Raspberry Pi, x86 VM, NAS, mini PC, etc.).
- Ports **53/tcp**, **53/udp**, and **80/tcp** free on the host.
  - On Ubuntu/Debian hosts running `systemd-resolved`, port 53 is often bound by the local stub listener. If container startup fails on port 53, see [Troubleshooting](#-troubleshooting).

### 1. Create `docker-compose.yml`

```yaml
services:
  pihole:
    image: ghcr.io/teeesss/pihole-unbound-container:latest
    container_name: pihole
    hostname: pihole
    environment:
      TZ: 'America/Chicago'                          # Set to your timezone
      FTLCONF_webserver_api_password: 'changeme'     # Pi-hole v6 admin password
      FTLCONF_dns_upstreams: '127.0.0.1#5335'        # Points Pi-hole at bundled Unbound
      FTLCONF_dns_dnssec: 'true'                     # Enable DNSSEC validation
      FTLCONF_dns_listeningMode: 'ALL'               # Required in bridge mode for LAN clients
      FTLCONF_ntp_ipv4_active: 'false'               # Avoid UDP/123 conflict with host NTP
      FTLCONF_ntp_ipv6_active: 'false'
    ports:
      - "53:53/tcp"                                  # DNS (TCP)
      - "53:53/udp"                                  # DNS (UDP)
      - "80:80/tcp"                                  # Pi-hole web dashboard
    volumes:
      - './etc-pihole:/etc/pihole'                   # Persistent Pi-hole config & gravity DB
      - './etc-dnsmasq.d:/etc/dnsmasq.d'             # Optional custom dnsmasq configs
    cap_add:
      - SYS_TIME                                     # Lets cold-boot recovery fix skewed host clock
    restart: unless-stopped
    healthcheck:
      test: ["CMD-SHELL", "dig @127.0.0.1 -p 5335 google.com +short | grep -qE '^[0-9]+[.]' && dig @127.0.0.1 google.com +short | grep -qE '^[0-9]+[.]' || exit 1"]
      interval: 30s
      timeout: 10s
      retries: 5
      start_period: 60s
```

> [!IMPORTANT]
> **What the healthcheck covers**: both daemons must answer with an IP address, so it also catches `SERVFAIL`. The older command without `grep` reports `healthy` during a DNSSEC failure, because `dig +short` exits 0 on `SERVFAIL`; replace it if your Compose file still has it.
>
> Docker only *reports* `unhealthy`; `restart: unless-stopped` does not restart an unhealthy container. Unbound itself is restarted inside the container if it stops.
>
> Do not point the container's own `dns:` setting at `127.0.0.1` for the first start. Pi-hole waits for working DNS before it downloads its blocklists and starts answering.

> [!WARNING]
> **Pi-hole v6 breaking changes**:
> - `WEBPASSWORD` was replaced by `FTLCONF_webserver_api_password`.
> - `PIHOLE_DNS_` was replaced by `FTLCONF_dns_upstreams`.
> - Setting `FTLCONF_dns_listeningMode: 'ALL'` allows queries arriving across Docker's bridge interface. **Never** forward port 53 through your internet router (do not run an open resolver).

> [!NOTE]
> **Seeing individual client IPs (`network_mode: host`)**: Docker's default bridge NAT can mask LAN client source IPs as the Docker gateway IP. If you want per-device client visibility in Pi-hole's Query Log, replace `ports:` with `network_mode: host` (and optionally set `FTLCONF_dns_listeningMode: 'LOCAL'`).

### 2. Start the Container

```bash
docker compose up -d
```

Watch startup logs if this is your first launch:

```bash
docker compose logs -f pihole
```

### 3. Access the Dashboard

Open `http://<HOST_IP>/admin` in your browser and log in with `FTLCONF_webserver_api_password`.

> [!TIP]
> If port 80 is busy on the host (for example when using `network_mode: host`), Pi-hole FTL automatically falls back to port **8080** (`http://<HOST_IP>:8080/admin`), or map `"8080:80/tcp"` in `ports:`.

### 4. Point Your Network at Pi-hole

Set your **router's DHCP DNS server** to the LAN IP of the Docker host (or point individual devices during testing). See [Pi-hole's post-install guide](https://docs.pi-hole.net/main/post-install/) for router examples.

---

## ✅ Verification

After the container reports `healthy` (`docker ps`), confirm both daemons and DNSSEC validation work end to end:

### 1. Test Unbound Recursive Resolution (Internal Port 5335)

```bash
docker exec pihole dig @127.0.0.1 -p 5335 google.com
```
**Expected**: `status: NOERROR` with an `ANSWER SECTION` IP.

### 2. Test DNSSEC Validation

```bash
# Valid DNSSEC domain — MUST succeed with the 'ad' (Authentic Data) flag
docker exec pihole dig @127.0.0.1 -p 5335 sigok.verteiltesysteme.net +dnssec

# Broken DNSSEC signature — MUST fail with status: SERVFAIL
docker exec pihole dig @127.0.0.1 -p 5335 sigfail.verteiltesysteme.net
```

### 3. Test End-to-End Pi-hole Filtering (Port 53)

```bash
# Valid query routed Pi-hole -> Unbound
docker exec pihole dig @127.0.0.1 cloudflare.com +short

# Blocked ad domain (after gravity lists are active; typically returns 0.0.0.0)
docker exec pihole dig @127.0.0.1 ads.google.com +short
```

---

## ⚙️ Configuration Reference

### Environment Variables

| Variable | Default / Example | Purpose |
|---|---|---|
| `TZ` | `America/Chicago` | Container timezone for logs and scheduled gravity updates |
| `FTLCONF_webserver_api_password` | `'changeme'` | Pi-hole v6 Web UI / API password |
| `FTLCONF_dns_upstreams` | `'127.0.0.1#5335'` | Routes all Pi-hole upstream queries to bundled Unbound |
| `FTLCONF_dns_dnssec` | `'true'` | Enables DNSSEC validation indicator in Pi-hole |
| `FTLCONF_dns_listeningMode` | `'ALL'` | Required in Docker bridge mode (`'LOCAL'` works with `network_mode: host`) |
| `FTLCONF_misc_dnsmasq_lines` | `edns-packet-max=1232` *(baked in image)* | Matches Pi-hole EDNS packet cap to Unbound's `1232` byte cap. Overriding replaces the entire list, so keep `edns-packet-max=1232` if customized |
| `FTLCONF_ntp_ipv4_active` / `ipv6` | `'false'` (recommended) | Disables Pi-hole's built-in NTP server when host runs `systemd-timesyncd` or `chrony` |
| `AUTO_TIME_SYNC` | `'true'` | Enables/disables the clock check and recovery (`false` or `0` opts out) |
| `CUSTOM_NTP_IPS` | unset (e.g. `'192.168.1.1 10.0.0.5'`) | Space- or comma-separated private/LAN NTP IPs for the clock check. Their answer wins over the public servers. Set this to your router's address if it is your time server |
| `PIHOLE_UID` / `PIHOLE_GID` | image default | Optional host UID/GID mapping for `./etc-pihole` volume ownership |

### Pre-Tuned Unbound Defaults (`unbound-pihole.conf`)

The bundled Unbound configuration ([`docker/unbound-pihole.conf`](docker/unbound-pihole.conf)) listens internally on `127.0.0.1:5335` (not exposed outside the container) with these tuned defaults:

- **Resilience (RFC 8767 `serve-expired`)**: `serve-expired: yes`, `serve-expired-ttl: 86400` (24h), `serve-expired-client-timeout: 1800` ms — serves stale cached records if WAN/upstreams temporarily stall.
- **Prefetching**: `prefetch: yes` and `prefetch-key: yes` — refreshes hot records and DNSKEYs proactively before TTL expiration.
- **Cache & Socket Buffers**: `msg-cache-size: 64m`, `rrset-cache-size: 128m`, `so-rcvbuf: 4m`, `so-sndbuf: 4m`, `num-threads: 1`, `num-queries-per-thread: 4096`.
- **DNSSEC & Trust Anchors**: RFC 5011 auto-updating trust anchor (`/var/lib/unbound/root.key` initialized via `unbound-anchor` on startup), `harden-dnssec-stripped: yes`, `harden-glue: yes`, and fresh ICANN `/var/lib/unbound/root.hints` baked at build time (restored from the image if a volume hides it).
- **Privacy & Hardening**: `qname-minimisation: yes`, `hide-identity: yes`, `hide-version: yes`, `harden-below-nxdomain: yes`, `edns-buffer-size: 1232`, `use-caps-for-id: no`, and RFC 1918 / link-local / ULA `private-address` DNS rebinding protection.
- **IPv6**: Disabled by default (`do-ip6: no`, `prefer-ip6: no`) to avoid timeouts on IPv4-only networks. If you have native IPv6, override it with a [custom drop-in](#custom-unbound-settings).

> [!TIP]
> Startup runs `unbound-checkconf` pre-flight validation and checks `/proc/<pid>/stat` so the container exits (`exit 1`) at startup if a custom config is invalid. After startup, Unbound is restarted whenever it stops, waiting 1 to 60 seconds if it keeps failing.

---

## ⏱️ Cold-Boot DNSSEC & Time Recovery (Raspberry Pi & SBCs)

### The Problem: The "Chicken-and-Egg" Deadlock

Single-board computers like the **Raspberry Pi lack a battery-backed hardware Real-Time Clock (RTC)** (Pi 1–4 have no RTC chip; Pi 5 has an RTC header requiring an optional battery).

Raspberry Pi OS and Debian use `fake-hwclock` to save the clock periodically to `/etc/fake-hwclock.data`, which breaks in three common cases:
- **Power cuts**: Abrupt power loss prevents saving shutdown time, reverting the clock to an older save.
- **Extended downtime**: Being unplugged for days or weeks leaves the restored timestamp stale on reboot.
- **Fresh/corrupt SD card**: Clock starts at Unix epoch (`1970-01-01`).

When this happens, DNS breaks permanently until manual intervention:
1. **Shared Kernel Clock**: Containers share the host kernel's `CLOCK_REALTIME`.
2. **DNSSEC Rejects All Signatures**: Unbound validates DNSSEC `RRSIG` windows (typically 7–14 days). A stale or 1970 clock causes Unbound to return `SERVFAIL` on **every DNS query**.
3. **NTP Deadlock**: Host `systemd-timesyncd` or `chrony` tries to resolve `pool.ntp.org` through Pi-hole (`127.0.0.1`), gets `SERVFAIL`, never syncs time, and leaves DNSSEC stuck in `SERVFAIL`.

### The Autonomous Solution

[`clock-sync.sh`](docker/clock-sync.sh) checks the clock against time servers by raw IP, so it does not need DNS:

1. **At startup**: If the clock is earlier than the image build date, which is certainly wrong, one attempt runs before Unbound starts. It takes about 10 seconds at most.
2. **In the background**: The clock is then compared with the time servers on every start, without delaying DNS. If no server answers, it tries again after 30 seconds, then at doubling intervals of up to an hour, until one check succeeds. An error of more than one hour is corrected and Unbound is restarted.
3. **NTP First**: All servers are asked at once over UDP/123 with `busybox ntpd`, for 5 seconds at most:
   - `CUSTOM_NTP_IPS` (if set, space- or comma-separated)
   - The container's default gateway. With `network_mode: host` this is your router. In bridge mode it is the Docker host, so add your router to `CUSTOM_NTP_IPS` if you want it asked
   - Built-in public NTP servers from [`docker/ntp-servers.conf`](docker/ntp-servers.conf):
     - **Cloudflare**: `162.159.200.1`, `162.159.200.123` (`time.cloudflare.com`)
     - **Google**: `216.239.35.0`, `216.239.35.4` (`time.google.com`)
     - **NIST (US Gov Atomic Clock)**: `129.6.15.28`, `132.163.96.1` (`time.nist.gov`)
     - **Apple**: `17.253.2.35`, `17.253.2.37` (`time.apple.com`)
     - **Microsoft**: `40.119.6.228`, `168.61.215.74` (`time.windows.com`)
4. **HTTP `Date` Fallback**: If NTP gives no usable answer, the same addresses are asked for an HTTP `Date` header on port 80.
5. **Which Answer Is Trusted**: A `CUSTOM_NTP_IPS` server wins. Otherwise the time that most servers agree on is used. A clock that looks possible is only changed if at least two servers agree. Times before the image build date are ignored.
6. **Weekly Upstream Audit**: `.github/workflows/ntp-verifier.yml` checks the 10 provider IPs weekly and replaces any that are neither in the provider's DNS records nor answering NTP. The file is the authoritative list; the addresses shown here can lag behind it.

#### Which Settings Do I Need?

| Your setup | What to set |
|---|---|
| Normal internet access | Nothing extra; keep `cap_add: [SYS_TIME]` from the Quick Start |
| Outside NTP is blocked, but your router or a LAN server provides time | `CUSTOM_NTP_IPS` with that server's IP |
| The host keeps its own time and the container must not change it | `AUTO_TIME_SYNC: 'false'`, and remove `SYS_TIME` |
| No time server can be reached at all | Fit a battery-backed clock (RTC) or set the time by hand; the container cannot work out the time by itself |
| Pi-hole installed directly on a Raspberry Pi, without Docker | The [bare-metal config below](#bonus-fix-for-bare-metal-non-container-raspberry-pi-hosts) |

If no time server answers, the container still starts and keeps retrying. DNS works if the host clock is right; if it is badly wrong, DNSSEC-signed domains fail with `SERVFAIL` until the clock is corrected.

#### Limits of Clock Recovery

- **It stops after the first successful check.** A clock that goes wrong later is not noticed until the container restarts. Keep a time service running on the host; the [bare-metal config below](#bonus-fix-for-bare-metal-non-container-raspberry-pi-hosts) also works on Docker hosts that use `systemd-timesyncd`.
- **It needs a reachable time server.** With UDP/123 and port 80 both blocked, set `CUSTOM_NTP_IPS` to a server on your network.
- **Errors under an hour are left alone.** DNSSEC tolerates them.

> [!NOTE]
> `cap_add: [SYS_TIME]` is required for the container to update the shared host kernel clock during cold-boot recovery. If you prefer host-only time management or run air-gapped, omit `SYS_TIME` and set `AUTO_TIME_SYNC=false`.

### Privacy & Opt-Out Controls

By default each container start sends NTP queries to the addresses listed above, and HTTP requests to them if NTP gives no usable answer.

- **Disable recovery completely**:
  ```yaml
  environment:
    AUTO_TIME_SYNC: 'false'
  ```
- **Use internal LAN/corporate NTP servers first**:
  ```yaml
  environment:
    CUSTOM_NTP_IPS: '192.168.1.1 10.0.0.5'
  ```

### Bonus: Fix for Bare-Metal (Non-Container) Raspberry Pi Hosts

If you also run bare-metal Pi-hole or standard Raspberry Pi OS hosts without Docker, drop this config on the host so `systemd-timesyncd` always has fallback servers that do not need DNS:

```bash
sudo mkdir -p /etc/systemd/timesyncd.conf.d && sudo tee /etc/systemd/timesyncd.conf.d/fallback-raw-ips.conf << 'EOF'
[Time]
# Multi-vendor NTP fallback by IP (DNS-free cold-boot time recovery)
# Cloudflare (time.cloudflare.com): 162.159.200.1 162.159.200.123
# Google (time.google.com):         216.239.35.0 216.239.35.4
# NIST Atomic Clock (time.nist.gov): 129.6.15.28 132.163.96.1
# Apple (time.apple.com):           17.253.2.35 17.253.2.37
# Microsoft (time.windows.com):     40.119.6.228 168.61.215.74
FallbackNTP=162.159.200.1 162.159.200.123 216.239.35.0 216.239.35.4 129.6.15.28 132.163.96.1 17.253.2.35 17.253.2.37 40.119.6.228 168.61.215.74
EOF
sudo systemctl restart systemd-timesyncd
```

---

## 💡 Advanced Configuration

### Custom Unbound Settings

Mount a drop-in `.conf` file into `/etc/unbound/unbound.conf.d/` (included automatically by `/etc/unbound/unbound.conf`):

```yaml
volumes:
  - './my-unbound.conf:/etc/unbound/unbound.conf.d/zz-custom.conf:ro'
```

> [!IMPORTANT]
> Keep the `zz-` prefix. Files load in alphabetical order and the last value wins, so a name that sorts before the bundled `pi-hole.conf` (such as `custom.conf`) has its settings overridden without an error. Confirm a setting with `docker exec pihole unbound-checkconf -o num-threads`.

**Multi-core tuning example** (for multi-core x86/ARM servers; also update `do-ip6: yes` here if using native IPv6):

```ini
server:
    num-threads: 4               # Match CPU cores
    msg-cache-slabs: 4           # Power of 2 to reduce lock contention
    rrset-cache-slabs: 4
    infra-cache-slabs: 4
    key-cache-slabs: 4
```

### Capability Hardening

To drop default Docker capabilities and grant only the minimum needed:

```yaml
cap_drop:
  - ALL
cap_add:
  - NET_BIND_SERVICE
  - CHOWN
  - DAC_OVERRIDE
  - FOWNER
  - KILL                         # Restarts Unbound after a clock correction
  - SETFCAP                      # Pi-hole sets file capabilities on pihole-FTL
  - SETGID
  - SETUID
  - SYS_TIME                     # Omit only if AUTO_TIME_SYNC=false
```

> [!CAUTION]
> Required capabilities can change across upstream Pi-hole releases. Always check `docker logs pihole` after upgrading if you restrict capabilities.

---

## ⏪ Updating, Pinning & Rollback

### Available Image Tags

Every build publishes multi-arch images (`linux/amd64`, `linux/arm64`) to [GitHub Container Registry](https://github.com/teeesss/pihole-unbound-container/pkgs/container/pihole-unbound-container):

| Tag Format | Example | Behavior |
|---|---|---|
| `:latest` | `ghcr.io/teeesss/pihole-unbound-container:latest` | Always tracks the latest tested release |
| `:<PIHOLE>-<UNBOUND>` | `ghcr.io/teeesss/pihole-unbound-container:2026.12.0-1.26.3` | **Recommended for pinning**: locks both Pi-hole and Unbound versions |
| `:<PIHOLE>` | `ghcr.io/teeesss/pihole-unbound-container:2026.12.0` | Pins the Pi-hole release |

> [!NOTE]
> Pi-hole image tags use date-based versions from [`pi-hole/docker-pi-hole`](https://github.com/pi-hole/docker-pi-hole/releases) (e.g., `2026.12.0`), not Core/FTL semver tags. Unbound tags track [`NLnetLabs/unbound`](https://github.com/NLnetLabs/unbound/tags) without the `release-` prefix (e.g., `1.26.3`).

### Manual Update & Cleanup

```bash
docker compose pull
docker compose up -d --force-recreate
docker image prune -f            # Reclaims disk space from old images (helpful on SD cards)
```

### Rollback to a Pinned Version

Set the exact tag of an earlier release in `docker-compose.yml`, for example:

```yaml
image: ghcr.io/teeesss/pihole-unbound-container:2026.11.0-1.26.3
```

Then recreate:

```bash
docker compose up -d --force-recreate
```

---

## ❓ Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| Container exits immediately on port 53 | Host `systemd-resolved` or another DNS daemon holds port 53 | Check `sudo ss -tulpn \| grep :53`; disable stub listener via `DNSStubListener=no` in `/etc/systemd/resolved.conf` and restart `systemd-resolved` |
| LAN queries time out or show as refused | Docker bridge NAT needs `listeningMode = ALL` | Set `FTLCONF_dns_listeningMode: 'ALL'` in `environment:` (or switch to `network_mode: host`) |
| `dig` returns `SERVFAIL` for all domains | Skewed host clock after cold boot, or custom Unbound config error | Check `docker logs pihole` for clock recovery or `unbound-checkconf` errors; check the host clock with `date -u`; confirm `cap_add: [SYS_TIME]` on RTC-less hosts |
| Logs show `Not allowed to set the clock` | The container does not have the `SYS_TIME` capability | Add `cap_add: [SYS_TIME]`, or correct the clock on the host |
| Logs show `No usable answer from the time servers` | UDP/123 and port 80 are blocked, or the network is not up yet | It retries by itself. If it persists, set `CUSTOM_NTP_IPS`, or set `AUTO_TIME_SYNC: 'false'` |
| Custom Unbound settings have no effect | The drop-in file loads before `pi-hole.conf` | Name it `zz-custom.conf` (see [Custom Unbound Settings](#custom-unbound-settings)) |
| No `ad` flag on `dig +dnssec` | DNSSEC disabled in Pi-hole (queries on port 53), or querying an unsigned domain | Ensure `FTLCONF_dns_dnssec: 'true'` and test against `sigok.verteiltesysteme.net` or `cloudflare.com` |
| Dashboard unreachable on port 80 | Port 80 conflict on host | FTL falls back to `:8080` (`http://<IP>:8080/admin`), or map `"8080:80/tcp"` in Compose |
| Password rejected after v6 upgrade | Legacy `WEBPASSWORD` variable | Switch to `FTLCONF_webserver_api_password` and recreate container |
| `unhealthy` container status | One of the two daemons did not return an address to the internal `dig` check | Check the clock and `docker logs pihole` first, then restart with `docker restart pihole`; Docker does not do this by itself. Inspect health output: `docker inspect --format='{{json .State.Health}}' pihole` |

---

## 🤖 Automation Architecture

This repository runs an autonomous GitHub Actions pipeline with decoupled release cooling, native multi-arch builds, and automated unit + live container integration checks.

### Adaptive Release Buffers

| Tier | Cooling Window | Trigger Criteria | Target Scenario |
|---|---|---|---|
| 🚨 **Security Fast-Track** | **12 Hours** | Release notes or tag commit message match CVE IDs (`CVE-\d{4}-\d+`) or security indicators (`critical/high severity`, `rce`, `remote code execution`, `denial of service`, `dos`, `dnssec bypass`, `cache poisoning`, `poisoning`, `spoofing`, `buffer overflow`, `memory corruption`, `privilege escalation`, `arbitrary code`, `vulnerability`, `security patch/fix/update/advisory`, `zero-day`/`0-day`) — normalized across line wraps and hyphens | Active vulnerability patches (e.g., Unbound `1.26.2` fixing `CVE-2026-35501`) |
| ⏱️ **Standard Baseline** | **24 Hours** | Routine releases without security flags | Gives upstream 24h to catch regressions before auto-build |
| ⚡ **Emergency Bypass** | **0 Hours** (or custom) | `workflow_dispatch` with `force_immediate: true` or `override_buffer_hours` | Immediate zero-day response |

> [!TIP]
> **Decoupled Promotion**: Pi-hole and Unbound evaluate independently. A cooling Unbound release never delays a ready Pi-hole update (and vice versa). Cooling releases are recorded in `PENDING_RELEASES.md` with static `Ready At (UTC)` timestamps (zero hourly commit noise) and automatically removed once promoted.

### Pipeline Flow

```
GitHub Actions (cron: 0 * * * *; real runs are hours apart)
         │
         ▼
  Single-Fetch API Resolution (.github/scripts/update_lib.sh)
   ├── Pi-hole : GitHub Releases API (+ Docker Hub fallback)
   └── Unbound : GitHub Releases / Tags + /commits/{ref} (date & changelog)
         │
         ▼
  4-Layer Stable Filter + Highest Semver (sort -V) + Downgrade Guard
         │
         ▼
  Adaptive Cooling Check (12h Security / 24h Standard / 0h Override)
   ├── Cooling ──▶ Update PENDING_RELEASES.md (Ready At UTC)
   └── Ready   ──▶ Update VERSION, tag & GitHub Release ──▶ workflow_call
                                                                 │
                                                                 ▼
                                              unit-tests (Python + Bash + sh -n)
                                                                 │
                                        ┌────────────────────────┴────────────────────────┐
                                        ▼                                                 ▼
                           build-arch (linux/amd64)                          build-arch (linux/arm64)
                            runner: ubuntu-latest                             runner: ubuntu-24.04-arm
                            1. Build image (no cache-to)                      1. Build image (no cache-to)
                            2. Boot container & verify:                       2. Boot container & verify:
                               - unbound-checkconf                               - unbound-checkconf
                               - unbound -V == target                            - unbound -V == target
                               - dig :5335 & :53 + DNSSEC ad                     - dig :5335 & :53 + DNSSEC ad
                               - Unbound restarts if killed                      - Unbound restarts if killed
                            3. Push digest + scoped GHA cache                 3. Push digest + scoped GHA cache
                                        └────────────────────────┬────────────────────────┘
                                                                 ▼
                                               publish-manifest (master and tags only)
                                                └── Multi-arch tags pushed to GHCR
```

### Tag Filtering Examples

| Tag | Result | Reason |
|---|---|---|
| `2026.11.0` | ✅ Accepted | Pi-hole date-based release (`YYYY.MM.N`) |
| `v2.1.3` | ✅ Accepted | Standard semver |
| `release-1.26.2` | ✅ Accepted | Unbound official tag format (`release-X.Y.Z`) |
| `v2.1.0-rc1` | ❌ Rejected | Blocklist: `rc` keyword |
| `v2.1.0-hotfix` | ❌ Rejected | Allowlist: non-numeric suffix |
| `nightly-20240601` | ❌ Rejected | Blocklist: `nightly` keyword |
| `vTestTag` | ❌ Rejected | Allowlist: non-numeric content |

> [!NOTE]
> **Complete Blocklist (Case-Insensitive)**:
> `alpha`, `beta`, `canary`, `debug`, `dev`, `devel`, `development`, `edge`, `experimental`, `insiders`, `next`, `nightly`, `pre-`, `pre.`, `preview`, `rc`, `rh`, `snapshot`, `temp`, `test`, `tmp`, `unstable`

### Workflows Summary

| Workflow | Schedule / Trigger | Purpose |
|---|---|---|
| [`update-checker.yml`](.github/workflows/update-checker.yml) | Scheduled hourly (`0 * * * *`) + manual. In practice runs are several hours apart (median about 7h in late 2026), which adds to the cooling windows | Checks upstream Pi-hole & Unbound releases, enforces adaptive buffer, updates `VERSION`, and calls `docker-publish.yml`. Also rebuilds the current version if its image is missing from GHCR |
| [`docker-publish.yml`](.github/workflows/docker-publish.yml) | Tags (`20*`, `v*`), `workflow_call`, manual | Runs unit tests, parallel native `amd64` + `arm64` builds & live DNSSEC integration tests, merges manifests on GHCR. Only `master` and tags can publish; a run from another branch builds, tests and uploads untagged images, but changes no public tag |
| [`ntp-verifier.yml`](.github/workflows/ntp-verifier.yml) | Weekly Sunday `00:00 UTC` + manual | Checks the NTP IPs against the providers' DNS records across multiple resolvers, replaces any that are neither listed nor answering a UDP/123 probe, and avoids duplicates |
| [`ci-tests.yml`](.github/workflows/ci-tests.yml) | PRs and pushes to `master` | Private data check, and a fast regression check running Python, Bash (`update_lib.sh`), YAML, and shell syntax checks |

> [!NOTE]
> A commit to `master` does not publish an image by itself. Changes under `docker/` ship with the next upstream release, or when `docker-publish.yml` is run manually.

---

## 🧪 Contributing & Local Tests

Run all automated suites locally before opening a PR. The JSON filter tests need `jq` and are skipped without it:

```bash
python3 environment/tests/test_container_config.py
python3 environment/tests/test_security_eval.py
python3 environment/tests/test_clock_sync.py
python3 environment/tests/test_autoupdate_scripts.py
python3 environment/tests/test_private_data_guard.py
bash environment/tests/test_security_eval.sh
sh -n docker/custom-entrypoint.sh
sh -n docker/clock-sync.sh
```

Before your first commit, turn on the hooks that stop emails, LAN addresses, tokens and local-only files from being committed or pushed:

```bash
git config core.hooksPath .githooks
```

`test_autoupdate_scripts.py` needs maintainer-only files that are not in the repository, so its tests are skipped on a normal clone.

Build the image locally. Pass both versions: `UNBOUND_VERSION` has no default and the build stops without it, and `PIHOLE_VERSION` otherwise defaults to `latest`:

```bash
. ./VERSION
docker build --build-arg PIHOLE_VERSION="$PIHOLE_VERSION" --build-arg UNBOUND_VERSION="$UNBOUND_VERSION" -t pihole-unbound:local docker
```

---

## 📚 Reference & Support

### Pi-hole
| Resource | Link |
|---|---|
| Documentation | [docs.pi-hole.net](https://docs.pi-hole.net/) |
| Docker Image & v6 Env Vars | [github.com/pi-hole/docker-pi-hole](https://github.com/pi-hole/docker-pi-hole) |
| Pi-hole + Unbound Guide | [docs.pi-hole.net/guides/dns/unbound](https://docs.pi-hole.net/guides/dns/unbound/) |
| Community Forum | [discourse.pi-hole.net](https://discourse.pi-hole.net/) |

### Unbound
| Resource | Link |
|---|---|
| Documentation | [unbound.docs.nlnetlabs.nl](https://unbound.docs.nlnetlabs.nl/) |
| Configuration Reference | [unbound.conf man page](https://unbound.docs.nlnetlabs.nl/en/latest/manpages/unbound.conf.html) |
| Performance Tuning | [Performance Tuning Guide](https://unbound.docs.nlnetlabs.nl/en/latest/topics/core/performance.html) |
| GitHub | [github.com/NLnetLabs/unbound](https://github.com/NLnetLabs/unbound) |

### This Repository
| Resource | Link |
|---|---|
| Container Images | [GHCR Packages](https://github.com/teeesss/pihole-unbound-container/pkgs/container/pihole-unbound-container) |
| Build & Test Logs | [Actions Tab](https://github.com/teeesss/pihole-unbound-container/actions) |
| Original Base Inspiration | [mpgirro/docker-pihole-unbound](https://github.com/mpgirro/docker-pihole-unbound) |

---

*Maintained by the teeesss autonomous pipeline. For Pi-hole or Unbound product questions, please use the official support channels linked above.*
