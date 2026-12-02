#!/bin/bash
# Видалення стенду ЛР5
pkill -x iperf
ip link del eth1 2>/dev/null
for ns in pc2 pc3 sw; do ip netns del "$ns" 2>/dev/null && echo "$ns видалено"; rm -rf "/etc/netns/$ns"; done
iptables -t nat -D POSTROUTING -s 10.0.0.0/8 -o eth0 -j MASQUERADE 2>/dev/null
sysctl -qw net.ipv4.ip_forward=0
ip netns list; ip -br link show eth1 2>/dev/null || echo "eth1 видалено"
