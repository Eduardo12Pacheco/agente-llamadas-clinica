# Asterisk 22.8-cert5 with the AudioSocket modules (D14 fallback, T15).
#
# D14 pinned andrius/asterisk:22.8-cert5_debian-trixie, but that image ships
# without app_audiosocket/chan_audiosocket/res_audiosocket (verified 2026-11-23)
# and Debian trixie no longer packages Asterisk, so the documented
# "apt-get install asterisk" fallback is not available either. We build the
# exact pinned Certified Asterisk release from the official tarball instead.
FROM ubuntu@sha256:9c7f200c07e3d4a03e7249d2c16bf66a51120fb876aa2242cf31451412543289

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential pkg-config libssl-dev libncurses-dev libxml2-dev uuid-dev \
        libsqlite3-dev libjansson-dev libedit-dev libspandsp-dev libsrtp2-dev \
        curl ca-certificates gettext-base wget \
    && rm -rf /var/lib/apt/lists/*

ARG ASTERISK_TARBALL=https://downloads.asterisk.org/pub/telephony/certified-asterisk/asterisk-certified-22.8-cert5.tar.gz
ARG ASTERISK_TARBALL_SHA256=f4aaae8028b3c20220022f4ae515ae813f62f295b790ccc038a25d81e9f96404
RUN curl -fsSL "$ASTERISK_TARBALL" -o /tmp/asterisk.tar.gz \
    && echo "$ASTERISK_TARBALL_SHA256  /tmp/asterisk.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/asterisk.tar.gz -C /tmp \
    && cd /tmp/asterisk-certified-22.8-cert5 \
    && ./configure --with-pjproject-bundled --prefix=/usr > /tmp/configure.log 2>&1 \
    && make menuselect.makeopts > /dev/null \
    && menuselect/menuselect \
        --enable app_audiosocket \
        --enable chan_audiosocket \
        --enable res_audiosocket \
        --enable func_uuid \
        menuselect.makeopts \
    && make -j"$(nproc)" > /tmp/make.log 2>&1 \
    && make install > /tmp/install.log 2>&1 \
    && cd / \
    && rm -rf /tmp/asterisk* \
    && (getent group asterisk >/dev/null || groupadd --system asterisk) \
    && (getent passwd asterisk >/dev/null || useradd --system --gid asterisk \
        --home-dir /var/lib/asterisk --shell /usr/sbin/nologin asterisk) \
    && mkdir -p /etc/asterisk /var/run/asterisk /var/log/asterisk \
        /var/lib/asterisk /var/spool/asterisk \
    && chown -R asterisk:asterisk /var/run/asterisk /var/log/asterisk \
        /var/lib/asterisk /var/spool/asterisk

COPY asterisk.conf modules.conf /etc/asterisk/
COPY pjsip.conf.template manager.conf.template extensions.conf rtp.conf /opt/clinic-asterisk/
COPY entrypoint.sh /opt/clinic-asterisk/entrypoint.sh
RUN chmod 0755 /opt/clinic-asterisk/entrypoint.sh

EXPOSE 22060/udp 22060/tcp 22070-22099/udp 5038

ENTRYPOINT ["/opt/clinic-asterisk/entrypoint.sh"]
