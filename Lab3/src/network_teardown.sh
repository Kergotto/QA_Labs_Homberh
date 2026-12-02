#!/bin/bash
# Видалення стенду ЛР3
WAN=$(ip route show default | awk '{print $5; exit}')
systemctl stop isc-dhcp-server 2>/dev/null
pkill -x dhcpd; pkill -x dhclient
ip link del eth1 2>/dev/null
for ns in pc2 rtr sw; do ip netns del "$ns" 2>/dev/null && echo "$ns видалено"; rm -rf "/etc/netns/$ns"; done
iptables -t nat -D POSTROUTING -s 10.0.0.0/8 -o "$WAN" -j MASQUERADE 2>/dev/null
sysctl -qw net.ipv4.ip_forward=0
ip netns list; ip -br link show eth1 2>/dev/null || echo "eth1 видалено"
