#!/bin/ash
set -e

# Ensure Unbound state, run, and log directories exist with correct ownership
mkdir -p /var/log/unbound /var/run/unbound /var/lib/unbound
chown -R unbound:unbound /var/log/unbound /var/run/unbound /var/lib/unbound

# ── Cold-Boot Time Resuscitation (Prevents Raspberry Pi DNSSEC Deadlock) ──
clock_sync=true
if [ "${AUTO_TIME_SYNC:-true}" = "false" ] || [ "${AUTO_TIME_SYNC:-true}" = "0" ]; then
    echo "  [i] AUTO_TIME_SYNC is disabled by user; skipping clock check."
    clock_sync=false
elif ! clock-sync.sh plausible; then
    # Certainly wrong: try once before DNSSEC starts. This takes about 10s at most.
    echo "  [!] WARNING: System clock ($(date -u)) is before the image build date. Asking time servers by raw IP..."
    clock-sync.sh check || true
fi

# Initialize or refresh DNSSEC root trust anchor (RFC 5011)
if [ ! -s /var/lib/unbound/root.key ]; then
    echo "  [i] Initializing DNSSEC root trust anchor..."
    /usr/sbin/unbound-anchor -a /var/lib/unbound/root.key || true
    chown unbound:unbound /var/lib/unbound/root.key 2>/dev/null || true
fi

# An empty volume over /var/lib/unbound hides the root hints; restore the image's copy
if [ ! -s /var/lib/unbound/root.hints ]; then
    echo "  [i] Restoring root hints from the image..."
    cp /usr/share/unbound/root.hints /var/lib/unbound/root.hints
    chown unbound:unbound /var/lib/unbound/root.hints 2>/dev/null || true
fi

# Pre-flight Unbound configuration check
echo "  [i] Validating Unbound configuration..."
if ! /usr/sbin/unbound-checkconf /etc/unbound/unbound.conf; then
    echo "  [!] ERROR: Unbound configuration validation failed!" >&2
    exit 1
fi

start_unbound() {
    /usr/sbin/unbound -d -c /etc/unbound/unbound.conf &
    UNBOUND_PID=$!
}

# True if the process exists and is not a zombie
unbound_alive() {
    UNBOUND_STATE=$(awk '{print $3}' "/proc/$UNBOUND_PID/stat" 2>/dev/null || echo "Z")
    [ "$UNBOUND_STATE" != "Z" ]
}

uptime_seconds() { cut -d. -f1 /proc/uptime; }

# Restart Unbound whenever it exits, waiting longer if it keeps failing. Uptime
# is used because the clock guard can move the system clock.
supervise_unbound() {
    set +e
    local delay=1 started
    started=$(uptime_seconds)
    while :; do
        while unbound_alive; do sleep 2; done
        if [ $(($(uptime_seconds) - started)) -ge 60 ]; then
            delay=1
        fi
        echo "  [!] WARNING: Unbound stopped; restarting it in ${delay}s" >&2
        sleep "$delay"
        delay=$((delay * 2))
        [ "$delay" -gt 60 ] && delay=60
        start_unbound
        started=$(uptime_seconds)
    done
}

# Start Unbound daemon in background
echo "  [i] Starting Unbound daemon"
start_unbound

# Verify Unbound is alive and not a zombie
sleep 1
if unbound_alive; then
    echo "  [i] Unbound started successfully with PID $UNBOUND_PID"
else
    echo "  [!] ERROR: Unbound failed to start. Review container output above for details." >&2
    exit 1
fi

# Both keep running as children of Pi-hole's entrypoint, which replaces this shell
supervise_unbound &
if [ "$clock_sync" = "true" ]; then
    clock-sync.sh guard &
fi

# Hand over to original Pi-hole entrypoint
exec /usr/bin/start.sh
