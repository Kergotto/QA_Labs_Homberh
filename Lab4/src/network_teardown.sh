#!/bin/bash
# Видалення стенду ЛР4 і правил NAT
systemctl stop isc-dhcp-server 2>/dev/null
pkill -x dhcpd; pkill -x dhclient
ip link del eth1 2>/dev/null
for ns in pc2 sw; do ip netns del "$ns" 2>/dev/null && echo "$ns видалено"; rm -rf "/etc/netns/$ns"; done
iptables -t nat -F POSTROUTING
iptables -P FORWARD ACCEPT
sysctl -qw net.ipv4.ip_forward=0
sed -i 's/^net.ipv4.conf.all.forwarding=1/#&/' /etc/sysctl.conf
ip netns list; ip -br link show eth1 2>/dev/null || echo "eth1 видалено"
