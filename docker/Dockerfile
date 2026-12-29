ARG PIHOLE_VERSION=latest
FROM pihole/pihole:${PIHOLE_VERSION} AS builder

# Required: an Unbound source tag such as release-1.26.3. There is no "latest" tag.
ARG UNBOUND_VERSION

# Install build dependencies for Unbound
RUN apk add --no-cache \
    build-base \
    openssl-dev \
    libevent-dev \
    expat-dev \
    wget \
    tar \
    bison \
    flex

# Download and compile Unbound from source
RUN test -n "${UNBOUND_VERSION}" || { echo 'Set --build-arg UNBOUND_VERSION=release-X.Y.Z' >&2; exit 1; } && \
    mkdir -p /tmp/unbound-src && \
    wget -q --timeout=30 --tries=3 -O /tmp/unbound.tar.gz https://github.com/NLnetLabs/unbound/archive/refs/tags/${UNBOUND_VERSION}.tar.gz && \
    tar -xzf /tmp/unbound.tar.gz -C /tmp/unbound-src --strip-components=1 && \
    cd /tmp/unbound-src && \
    ./configure \
        --prefix=/usr \
        --sysconfdir=/etc \
        --localstatedir=/var \
        --with-conf-file=/etc/unbound/unbound.conf \
        --with-run-dir=/var/run/unbound \
        --with-chrootdir="" \
        --with-username=unbound \
        --with-ssl \
        --with-libevent \
        --disable-dependency-tracking && \
    make -j$(nproc) && \
    make install && \
    { strip /usr/sbin/unbound* 2>/dev/null || true; } && \
    { strip --strip-unneeded /usr/lib/libunbound*.so* 2>/dev/null || true; }

FROM pihole/pihole:${PIHOLE_VERSION}

# Install runtime dependencies for Unbound and bind-tools for DNS testing / healthcheck
RUN apk add --no-cache \
    wget \
    bind-tools \
    libevent \
    openssl \
    expat \
    libgcc \
    libstdc++

# Copy compiled Unbound binaries, shared libraries, and tools from builder
COPY --from=builder /usr/lib/libunbound* /usr/lib/
COPY --from=builder /usr/sbin/unbound /usr/sbin/unbound
COPY --from=builder /usr/sbin/unbound-checkconf /usr/sbin/unbound-checkconf
COPY --from=builder /usr/sbin/unbound-control /usr/sbin/unbound-control
COPY --from=builder /usr/sbin/unbound-control-setup /usr/sbin/unbound-control-setup
COPY --from=builder /usr/sbin/unbound-host /usr/sbin/unbound-host
COPY --from=builder /usr/sbin/unbound-anchor /usr/sbin/unbound-anchor

# Create unbound user, group, and directories if they don't exist
RUN getent group unbound || addgroup -S unbound && \
    getent passwd unbound || adduser -S -G unbound -h /var/run/unbound -s /sbin/nologin -D unbound && \
    mkdir -p /var/run/unbound /etc/unbound /etc/unbound/unbound.conf.d /var/lib/unbound && \
    echo 'include: "/etc/unbound/unbound.conf.d/*.conf"' > /etc/unbound/unbound.conf && \
    date -u +%s > /etc/build_epoch && \
    chown -R unbound:unbound /var/run/unbound /etc/unbound /var/lib/unbound

# Download latest root hints for Unbound recursion with validation. The second copy
# replaces them at startup if a volume hides /var/lib/unbound.
RUN wget --timeout=15 --tries=3 -O /var/lib/unbound/root.hints https://www.internic.net/domain/named.root && \
    [ -s /var/lib/unbound/root.hints ] && \
    grep -q 'ROOT-SERVERS.NET' /var/lib/unbound/root.hints && \
    install -D -m 644 /var/lib/unbound/root.hints /usr/share/unbound/root.hints && \
    chown -R unbound:unbound /var/lib/unbound

# Copy configuration files
COPY unbound-pihole.conf /etc/unbound/unbound.conf.d/pi-hole.conf
COPY 99-edns.conf /etc/dnsmasq.d/99-edns.conf
COPY ntp-servers.conf /etc/unbound/ntp-servers.conf

# Pi-hole v6 does not read /etc/dnsmasq.d unless misc.etc_dnsmasq_d is on, and
# the documented compose file bind-mounts over that directory. FTL applies this
# line itself, so the EDNS cap still matches Unbound when the file is hidden.
ENV FTLCONF_misc_dnsmasq_lines=edns-packet-max=1232

# Entrypoint setup
COPY custom-entrypoint.sh /custom-entrypoint.sh
COPY clock-sync.sh /usr/local/bin/clock-sync.sh
RUN chmod +x /custom-entrypoint.sh /usr/local/bin/clock-sync.sh

# Both daemons must return an address. "dig +short" alone exits 0 on SERVFAIL.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD dig @127.0.0.1 -p 5335 google.com +short +time=4 +tries=1 | grep -qE '^[0-9]+[.]' && \
        dig @127.0.0.1 google.com +short +time=4 +tries=1 | grep -qE '^[0-9]+[.]' || exit 1

ENTRYPOINT ["/custom-entrypoint.sh"]
