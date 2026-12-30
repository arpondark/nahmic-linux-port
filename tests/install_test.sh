#!/bin/sh
# From the host: installs dist/*.deb on a clean Ubuntu with systemd and logs a user in.
set -e
cd "$(dirname "$0")/.."
SRC=${SRC:-$PWD}
docker rm -f lh-install >/dev/null 2>&1 || true
docker run -d --privileged --name lh-install -v "$SRC:/w:ro" ubuntu:24.04 sh -c \
  'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq systemd systemd-sysv dbus dbus-user-session libpam-systemd python3-numpy >/dev/null 2>&1 && exec /sbin/init' >/dev/null
until docker exec lh-install systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded'; do sleep 3; done
docker exec lh-install sh -c 'cp /w/dist/*.deb /tmp/ && DEBIAN_FRONTEND=noninteractive apt-get install -y /tmp/linhimic_*.deb 2>&1 | tail -4; apt-cache policy firmware-sof-signed | head -2; useradd -m -s /bin/bash tester; loginctl enable-linger tester'
sleep 8
U=$(docker exec lh-install id -u tester | tr -d '\r')
docker exec -u tester -e XDG_RUNTIME_DIR=/run/user/$U -e DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$U/bus -e HOME=/home/tester lh-install python3 /w/tests/install_test.py || true
docker exec lh-install sh -c 'DEBIAN_FRONTEND=noninteractive apt-get remove -y linhimic >/dev/null 2>&1; ls /usr/share/linhimic /usr/bin/linhimic /etc/systemd/user/default.target.wants/linhimic.service 2>&1 | grep -v "No such" || echo "removed cleanly"'
docker rm -f lh-install >/dev/null
