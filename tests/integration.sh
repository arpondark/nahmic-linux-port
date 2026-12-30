#!/bin/sh
# Runs tests/integration.py in a private PipeWire session. For containers.
#   sh tests/integration.sh            (as root: installs, then drops to a test user)
set -e
cd "$(dirname "$0")/.."
if [ "$(id -u)" = 0 ]; then
    rm -rf /tmp/src && cp -r . /tmp/src && cd /tmp/src && rm -rf build
    make -s && make -s install PREFIX=/usr
    id tester >/dev/null 2>&1 || useradd -m tester
    chown -R tester /tmp/src
    # containers have no logind or Bluetooth; keep WirePlumber from quitting over it
    mkdir -p /run/dbus /etc/wireplumber/bluetooth.lua.d /etc/wireplumber/wireplumber.conf.d
    dbus-daemon --system --fork 2>/dev/null || true
    echo 'bluez_monitor.enabled = false' > /etc/wireplumber/bluetooth.lua.d/80-test.lua
    echo 'wireplumber.profiles = { main = { monitor.bluez = disabled, monitor.bluez-midi = disabled, support.logind = disabled, monitor.v4l2 = disabled, monitor.libcamera = disabled } }' \
        > /etc/wireplumber/wireplumber.conf.d/80-test.conf
    exec su tester -c "sh /tmp/src/tests/integration.sh $*"
fi
export HOME=/home/tester XDG_RUNTIME_DIR=/tmp/run-tester
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
export INNER="$*"
exec dbus-run-session -- sh -c '
  pipewire >/tmp/pw.log 2>&1 & sleep 1
  wireplumber >/tmp/wp.log 2>&1 & sleep 1
  pipewire-pulse >/tmp/pp.log 2>&1 & sleep 2
  python3 ${INNER:-tests/integration.py}; rc=$?
  pkill -u tester pipewire; pkill -u tester wireplumber; sleep 1; exit $rc'
