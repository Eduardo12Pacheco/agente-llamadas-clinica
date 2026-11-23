#!/bin/sh
# Render the clinic Asterisk configuration and run Asterisk in the foreground.
set -eu

: "${HOST_LAN_IP:?HOST_LAN_IP is required; run: clinic-voice sip config --write-env}"
: "${SIP_PASSWORD_100:?SIP_PASSWORD_100 is required}"
: "${SIP_PASSWORD_300:?SIP_PASSWORD_300 is required}"
: "${AMI_SECRET:?AMI_SECRET is required}"
export AMI_PORT="${AMI_PORT:-5038}"

mkdir -p /etc/asterisk /var/run/asterisk /var/log/asterisk
chown -R asterisk:asterisk /var/run/asterisk /var/log/asterisk

envsubst '${HOST_LAN_IP} ${SIP_PASSWORD_100} ${SIP_PASSWORD_300} ${AMI_SECRET}' \
    < /opt/clinic-asterisk/pjsip.conf.template > /etc/asterisk/pjsip.conf
envsubst '${AMI_SECRET} ${AMI_PORT}' \
    < /opt/clinic-asterisk/manager.conf.template > /etc/asterisk/manager.conf
cp /opt/clinic-asterisk/extensions.conf /etc/asterisk/extensions.conf
cp /opt/clinic-asterisk/rtp.conf /etc/asterisk/rtp.conf

exec /usr/sbin/asterisk -f -U asterisk -G asterisk -vvv
