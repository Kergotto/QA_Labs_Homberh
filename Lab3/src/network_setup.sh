#!/bin/bash
# Стенд ЛР3: PC1 (ця Ubuntu: DHCP-сервер і маршрутизатор, eth1) і PC2 (клієнт)
# з'єднані комутатором sw; RTR - сторонній роутер для тесту конфлікту двох DHCP-серверів.
set -e
WAN=$(ip route show default | awk '{print $5; exit}')

for ns in sw pc2 rtr; do
    ip netns del "$ns" 2>/dev/null || true
    ip netns add "$ns"
done
ip link del eth1 2>/dev/null || true

# ageing_time 0: комутатор розсилає кадри на всі порти, тож Wireshark на PC1 бачить увесь сегмент
ip -n sw link add br0 type bridge ageing_time 0
ip link add eth1 type veth peer name p1 netns sw
ip link add eth0 netns pc2 type veth peer name p2 netns sw
ip link add eth0 netns rtr type veth peer name p3 netns sw
for p in p1 p2 p3; do ip -n sw link set "$p" master br0 up; done
ip -n sw link set br0 up

ip addr add 10.0.0.1/8 broadcast + dev eth1
ip link set eth1 up
ip -n rtr addr add 192.168.1.1/24 broadcast + dev eth0
for ns in pc2 rtr; do
    ip -n "$ns" link set lo up
    ip -n "$ns" link set eth0 up
    mkdir -p "/etc/netns/$ns"
    printf '127.0.0.1 localhost\n127.0.1.1 %s\n' "$ns" > "/etc/netns/$ns/hosts"
    : > "/etc/netns/$ns/resolv.conf"
    # власний /etc/dhcp без хуків systemd-resolved хоста: DNS від DHCP пишеться в resolv.conf самого PC2
    rm -rf "/etc/netns/$ns/dhcp"
    cp -a /etc/dhcp "/etc/netns/$ns/dhcp"
    rm -f /etc/netns/$ns/dhcp/dhclient-*-hooks.d/resolved*
done

# PC1 як маршрутизатор: пересилання пакетів і NAT у мережу хоста
sysctl -qw net.ipv4.ip_forward=1
iptables -t nat -C POSTROUTING -s 10.0.0.0/8 -o "$WAN" -j MASQUERADE 2>/dev/null ||
    iptables -t nat -A POSTROUTING -s 10.0.0.0/8 -o "$WAN" -j MASQUERADE

echo "== PC1 ==";  ip -br addr show eth1
echo "== PC2 ==";  ip -n pc2 -br link show eth0
echo "== RTR ==";  ip -n rtr -br addr show eth0
