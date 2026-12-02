#!/bin/bash
# Розбирання стенду ЛР7
U=${SUDO_USER:-$USER}
H=$(getent passwd "$U" | cut -d: -f6)
[ -f /run/sshd-srv.pid ] && kill "$(cat /run/sshd-srv.pid)" 2>/dev/null
rm -f /run/sshd-srv.pid
for p in $(ip netns pids srv 2>/dev/null); do kill "$p" 2>/dev/null; done
ip netns del srv 2>/dev/null
ip link del eth1 2>/dev/null
sed -i '/ lab7$/d' "$H/.ssh/authorized_keys" 2>/dev/null
true
