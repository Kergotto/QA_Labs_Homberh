#!/bin/bash
# Видалення стенду ЛР6
pkill -x dhcpd; pkill -x dhclient; pkill -f router_server.py
ip link del eth1 2>/dev/null
ip link del eth2 2>/dev/null
for ns in pc2 rtr sw; do ip netns del "$ns" 2>/dev/null && echo "$ns видалено"; rm -rf "/etc/netns/$ns"; done
iptables -t nat -F POSTROUTING
sysctl -qw net.ipv4.ip_forward=0
ip netns list; ip -br link show eth1 2>/dev/null || echo "eth1 видалено"
