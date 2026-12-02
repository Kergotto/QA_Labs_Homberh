#!/bin/bash
# Стенд ЛР4: PC1 (ця Ubuntu: eth0 - вихід в Інтернет, eth1 - локальна мережа 10.0.0.0/8,
# DHCP-сервер) і PC2 (клієнт) з'єднані комутатором sw. NAT на PC1 налаштовується вручну.
set -e
for ns in sw pc2; do
    ip netns del "$ns" 2>/dev/null || true
    ip netns add "$ns"
done
ip link del eth1 2>/dev/null || true

# ageing_time 0: комутатор розсилає кадри на всі порти, тож Wireshark на PC1 бачить увесь сегмент
ip -n sw link add br0 type bridge ageing_time 0
ip link add eth1 type veth peer name p1 netns sw
ip link add eth0 netns pc2 type veth peer name p2 netns sw
for p in p1 p2; do ip -n sw link set "$p" master br0 up; done
ip -n sw link set br0 up

ip addr add 10.0.0.1/8 broadcast + dev eth1
ip link set eth1 up
ip -n pc2 link set lo up
ip -n pc2 link set eth0 up
mkdir -p /etc/netns/pc2
printf '127.0.0.1 localhost\n127.0.1.1 pc2\n' > /etc/netns/pc2/hosts
: > /etc/netns/pc2/resolv.conf
# власний /etc/dhcp без хуків systemd-resolved хоста: DNS від DHCP пишеться в resolv.conf самого PC2
rm -rf /etc/netns/pc2/dhcp
cp -a /etc/dhcp /etc/netns/pc2/dhcp
rm -f /etc/netns/pc2/dhcp/dhclient-*-hooks.d/resolved*

echo "== PC1 =="; ip -br addr show eth0; ip -br addr show eth1
echo "== PC2 =="; ip -n pc2 -br link show eth0
