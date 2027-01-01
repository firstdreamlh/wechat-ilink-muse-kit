#!/usr/bin/env bash
# Presence guard with self-heal (kit v1.2.0).
#
# Problem: a VM replacement wipes /etc, so the ilink-presence systemd
# unit disappears, the keepalive poller dies, and WeChat shows
# "temporarily unable to connect" until a human/agent restores it.
#
# This guard polls every ~15s (wire it as a Muse hook). When the
# presence heartbeat is stale it self-heals first: restore the unit
# from a home-directory backup, daemon-reload, enable + restart the
# service. Restart (not just start) matters: after a VM restart the
# service can be "active" while its heartbeat is stuck.
# Only if self-heal fails does it wake an agent.
#
# Configure via env:
#   ILINK_PRESENCE_UNIT   systemd unit name (default ilink-presence.service)
#   ILINK_UNIT_BACKUP_DIR dir holding the unit backup (default ~/wechat-bridge/deploy-local)
#   ILINK_HOOK_STATE_DIR  hook state dir (default ~/hooks/state)
set -uo pipefail
source "${HATCH_HOOK_RUNTIME:?run inside the Muse hook runtime}"

UNIT="${ILINK_PRESENCE_UNIT:-ilink-presence.service}"
BACKUP_DIR="${ILINK_UNIT_BACKUP_DIR:-$HOME/wechat-bridge/deploy-local}"
STATE_DIR="${ILINK_HOOK_STATE_DIR:-$HOME/hooks/state}"
HB="$STATE_DIR/ilink-presence-heartbeat"

check() {
  local now age active
  now=$(date +%s); age=999999
  if [ -f "$HB" ]; then
    age=$((now - $(stat -c %Y "$HB" 2>/dev/null || echo 0)))
  fi
  active=$(systemctl is-active "$UNIT" 2>/dev/null || echo unknown)
  echo "$active $age"
}

read -r active age <<<"$(check)"
if [ "$active" = "active" ] && [ "$age" -le 90 ]; then
  silent "presence ok age=${age}s"
  exit 0
fi

# Self-heal: restore wiped unit(s) from the home backup and restart.
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
if [ -f "$BACKUP_DIR/$UNIT" ]; then
  $SUDO cp "$BACKUP_DIR/$UNIT" /etc/systemd/system/ 2>/dev/null
fi
$SUDO systemctl daemon-reload 2>/dev/null
$SUDO systemctl enable "$UNIT" 2>/dev/null
$SUDO systemctl restart "$UNIT" 2>/dev/null
sleep 8

read -r active age <<<"$(check)"
if [ "$active" = "active" ] && [ "$age" -le 90 ]; then
  silent "presence self-healed age=${age}s"
else
  unit="present"; [ -f "/etc/systemd/system/$UNIT" ] || unit="missing"
  wake "presence_down" "{\"active\":\"$active\",\"unit\":\"$unit\",\"heartbeat_age_secs\":$age,\"self_heal\":\"failed\"}"
fi
