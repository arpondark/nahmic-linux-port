#!/bin/sh
# From the host: installs the package from dist/ on a clean system with systemd
# and logs a user in.   sh tests/install_test.sh [ubuntu|fedora]
set -e
cd "$(dirname "$0")/.."
SRC=${SRC:-$PWD}
C=lh-install
case "${1:-ubuntu}" in
fedora) IMAGE=fedora:latest
    PREP='dnf -q -y install systemd dbus-daemon python3-numpy procps-ng >/dev/null 2>&1'
    ADD='dnf -y install /w/dist/linhimic-*.rpm 2>&1 | tail -4'; DEL='dnf -y remove linhimic' ;;
*) IMAGE=ubuntu:24.04; export DEBIAN_FRONTEND=noninteractive
    PREP='apt-get update -qq && apt-get install -y -qq systemd systemd-sysv dbus dbus-user-session libpam-systemd python3-numpy >/dev/null 2>&1'
    ADD='cp /w/dist/*.deb /tmp/ && apt-get install -y /tmp/linhimic_*.deb 2>&1 | tail -4'; DEL='apt-get remove -y linhimic' ;;
esac
docker rm -f $C >/dev/null 2>&1 || true
docker run -d --privileged --name $C -e DEBIAN_FRONTEND=noninteractive -v "$SRC:/w:ro" $IMAGE sh -c "$PREP && exec /sbin/init" >/dev/null
n=0
until docker exec $C systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded'; do
    n=$((n + 1)); [ $n -lt 100 ] || { docker logs $C | tail; exit 1; }; sleep 3
done
docker exec $C sh -c "$ADD; useradd -m -s /bin/bash tester; loginctl enable-linger tester"
sleep 8
U=$(docker exec $C id -u tester | tr -d '\r')
docker exec -u tester -e XDG_RUNTIME_DIR=/run/user/$U -e DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$U/bus -e HOME=/home/tester $C python3 /w/tests/install_test.py || true
docker exec $C sh -c "$DEL >/dev/null 2>&1; ls /usr/share/linhimic /usr/bin/linhimic /etc/systemd/user/default.target.wants/linhimic.service 2>&1 | grep -v 'No such' || echo 'removed cleanly'"
docker rm -f $C >/dev/null
