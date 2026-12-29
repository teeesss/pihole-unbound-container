#!/bin/ash
# Compares the system clock with time servers reached by raw IP (no DNS), and
# steps it when the error would make DNSSEC validation fail.
#
#   clock-sync.sh plausible   exit 0 if the clock is not before the image build
#   clock-sync.sh check       one attempt; exit 0 if the clock is right or was
#                             corrected, 1 if it could not be checked or set
#   clock-sync.sh guard       repeat "check" until it succeeds, then restart
#                             Unbound if the clock was corrected

BUILD_EPOCH_FILE="${BUILD_EPOCH_FILE:-/etc/build_epoch}"
NTP_SERVERS_FILE="${NTP_SERVERS_FILE:-/etc/unbound/ntp-servers.conf}"
MAX_EPOCH=2145916800 # 2038-01-01
MAX_SKEW=3600        # Unbound accepts signatures at least 1h outside their dates
CORRECTED=false

build_epoch=$(cat "$BUILD_EPOCH_FILE" 2>/dev/null)
case "$build_epoch" in
    '' | *[!0-9]*) build_epoch=1767225600 ;; # 2026-01-01
esac
MIN_EPOCH=$((build_epoch - 86400))

now() { date -u +%s; }

clock_plausible() {
    [ "$(now)" -ge "$MIN_EPOCH" ] && [ "$(now)" -lt "$MAX_EPOCH" ]
}

load_sources() {
    custom_ips=$(printf '%s' "${CUSTOM_NTP_IPS:-}" | tr ',' ' ')
    router_ip=$(ip route 2>/dev/null | awk '/^default via / {print $3; exit}')
    anycast_ips=$(awk -F'|' '!/^#/ && $3 {print $3}' "$NTP_SERVERS_FILE" 2>/dev/null | tr '\n' ' ')
}

# Both functions print "IP OFFSET_SECONDS" for each server that answers. They
# ask all servers at once, so a silent server does not delay the others.
ntp_offsets() {
    set --
    for ip in $custom_ips $router_ip $anycast_ips; do
        set -- "$@" -p "$ip"
    done
    # -w only queries; it never sets the clock
    timeout 5 busybox ntpd -w -n -d "$@" 2>&1 |
        sed -n 's/^.*reply from \([^ ]*\): offset:\([+-][0-9]*\).*/\1 \2/p'
}

http_offsets() {
    for ip in $custom_ips $anycast_ips $router_ip; do
        (
            http_date=$(timeout 5 wget -S --spider --tries=1 --timeout=4 --max-redirect=0 "http://$ip" 2>&1 |
                tr -d '\r' | sed -n 's/^[[:space:]]*[Dd]ate:[[:space:]]*//p' | head -n1)
            [ -n "$http_date" ] || exit 0
            epoch=$(date -u -d "$http_date" +%s 2>/dev/null) || exit 0
            echo "$ip $((epoch - $(now)))"
        ) &
    done
    wait
}

# Reads "IP OFFSET" lines and prints the offset to trust. Times before the image
# build are ignored. A custom server wins; otherwise the offset that most servers
# agree on (within 120s) is used if at least $1 servers agree.
pick_offset() {
    awk -v custom=" $custom_ips " -v need="$1" -v now="$(now)" \
        -v min="$MIN_EPOCH" -v max="$MAX_EPOCH" '
        seen[$1]++ || now + $2 < min || now + $2 >= max { next }
        index(custom, " " $1 " ") && !have_custom { have_custom = 1; chosen = $2 }
        { off[++n] = $2 }
        END {
            if (have_custom) { printf "%d\n", chosen; exit }
            for (i = 1; i <= n; i++) {
                votes = 0
                for (j = 1; j <= n; j++) {
                    d = off[i] - off[j]
                    if (d <= 120 && d >= -120) votes++
                }
                if (votes > best) { best = votes; chosen = off[i] }
            }
            if (n && best >= need) printf "%d\n", chosen
        }'
}

check_clock() {
    local need=1 method offset

    # A clock that looks possible is only changed when two servers agree.
    clock_plausible && need=2
    load_sources

    for method in ntp http; do
        offset=$("${method}_offsets" | pick_offset "$need")
        [ -n "$offset" ] && break
    done
    if [ -z "$offset" ]; then
        echo "  [!] WARNING: No usable answer from the time servers; the clock ($(date -u)) is not verified."
        return 1
    fi

    if [ "$offset" -le "$MAX_SKEW" ] && [ "$offset" -ge "-$MAX_SKEW" ]; then
        return 0
    fi

    echo "  [!] WARNING: System clock ($(date -u)) is wrong by ${offset}s according to $method. DNSSEC validation will fail."
    if ! date -u -s "@$(($(now) + offset))" >/dev/null 2>&1; then
        echo "  [!] WARNING: Not allowed to set the clock. Add the SYS_TIME capability or fix the clock on the host."
        return 1
    fi
    CORRECTED=true
    echo "  [✓] System clock corrected via $method: $(date -u)"
}

guard_clock() {
    local delay=30
    until check_clock; do
        sleep "$delay"
        delay=$((delay * 2))
        [ "$delay" -gt 3600 ] && delay=3600
    done
    if [ "$CORRECTED" = "true" ]; then
        # The entrypoint starts it again, without answers cached under the wrong time
        echo "  [i] Restarting Unbound after the clock correction"
        killall unbound 2>/dev/null
    fi
}

case "${1:-}" in
    plausible) clock_plausible ;;
    check) check_clock ;;
    guard) guard_clock ;;
    *)
        echo "Usage: $0 plausible|check|guard" >&2
        exit 2
        ;;
esac
