#!/bin/bash
# Стенд ЛР6: PC1 (ця Ubuntu: eth1 - локальна мережа 10.0.0.0/8 з DHCP-сервером, eth2 - мережа роутера)
# і PC2 (клієнт) з'єднані комутатором sw; роутер RTR 192.168.1.1 з веб-інтерфейсом і FTP-сервером.
# DHCP-сервер і NAT запускаються вручну (кроки 2-3 методичних вказівок).
set -e
for ns in sw pc2 rtr; do
    ip netns del "$ns" 2>/dev/null || true
    ip netns add "$ns"
done
ip link del eth1 2>/dev/null || true
ip link del eth2 2>/dev/null || true

# ageing_time 0: комутатор розсилає кадри на всі порти, тож Wireshark на PC1 бачить увесь сегмент
ip -n sw link add br0 type bridge ageing_time 0
ip link add eth1 type veth peer name p1 netns sw
ip link add eth0 netns pc2 type veth peer name p2 netns sw
for p in p1 p2; do ip -n sw link set "$p" master br0 up; done
ip -n sw link set br0 up
ip addr add 10.0.0.1/8 broadcast + dev eth1
ip link set eth1 up

ip link add eth2 type veth peer name eth0 netns rtr
ip addr add 192.168.1.2/24 dev eth2
ip link set eth2 up
ip -n rtr addr add 192.168.1.1/24 dev eth0

for ns in pc2 rtr; do
    ip -n "$ns" link set lo up
    ip -n "$ns" link set eth0 up
    mkdir -p "/etc/netns/$ns"
    printf '127.0.0.1 localhost\n127.0.1.1 %s\n' "$ns" > "/etc/netns/$ns/hosts"
done
: > /etc/netns/pc2/resolv.conf
# власний /etc/dhcp без хуків systemd-resolved хоста: DNS від DHCP пишеться в resolv.conf самого PC2
rm -rf /etc/netns/pc2/dhcp
cp -a /etc/dhcp /etc/netns/pc2/dhcp
rm -f /etc/netns/pc2/dhcp/dhclient-*-hooks.d/resolved*
# вимкнення розвантаження контрольних сум, щоб Wireshark показував справжні значення
for i in eth1 eth2; do ethtool -K "$i" tx off rx off >/dev/null 2>&1 || true; done
ip netns exec pc2 ethtool -K eth0 tx off rx off >/dev/null 2>&1 || true
ip netns exec rtr ethtool -K eth0 tx off rx off >/dev/null 2>&1 || true

echo "== PC1 =="; ip -br addr show eth1; ip -br addr show eth2
echo "== PC2 =="; ip -n pc2 -br link show eth0
echo "== RTR =="; ip -n rtr -br addr show eth0
