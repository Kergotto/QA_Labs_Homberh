#!/bin/bash
# Стенд ЛР5: PC1 (ця Ubuntu, iperf-сервер і шлюз в Інтернет), PC2 (iperf-клієнт)
# і PC3 (інший пристрій мережі) підключені до комутатора sw з портами 100 Мбіт/с.
set -e
RATE=${RATE:-100mbit}
for ns in sw pc2 pc3; do
    ip netns del "$ns" 2>/dev/null || true
    ip netns add "$ns"
done
ip link del eth1 2>/dev/null || true

ip -n sw link add br0 type bridge
ip -n sw link set br0 up
ip link add eth1 type veth peer name p1 netns sw
ip link add eth0 netns pc2 type veth peer name p2 netns sw
ip link add eth0 netns pc3 type veth peer name p3 netns sw
for p in p1 p2 p3; do
    ip -n sw link set "$p" master br0 up
    # обмеження швидкості порту комутатора (як у Fast Ethernet)
    tc -n sw qdisc add dev "$p" root tbf rate "$RATE" burst 64kb latency 50ms
done

ip addr add 10.0.0.1/8 dev eth1
ip link set eth1 up
for i in 2 3; do
    ip -n pc$i link set lo up
    ip -n pc$i addr add 10.0.0.1$((i + 1))/8 dev eth0
    ip -n pc$i link set eth0 up
    ip -n pc$i route add default via 10.0.0.1
    mkdir -p /etc/netns/pc$i
    printf '127.0.0.1 localhost\n127.0.1.1 pc%s\n' $i > /etc/netns/pc$i/hosts
done
# вимкнення TSO/GSO/GRO: у Wireshark видно реальні кадри до 1514 байт, а не "склеєні" 64 КБ
ethtool -K eth1 tso off gso off gro off >/dev/null
for i in 2 3; do ip netns exec pc$i ethtool -K eth0 tso off gso off gro off >/dev/null; done

# PC1 - маршрутизатор в Інтернет (як у ЛР4)
sysctl -qw net.ipv4.ip_forward=1
iptables -t nat -C POSTROUTING -s 10.0.0.0/8 -o eth0 -j MASQUERADE 2>/dev/null ||
    iptables -t nat -A POSTROUTING -s 10.0.0.0/8 -o eth0 -j MASQUERADE

echo "== PC1 =="; ip -br addr show eth1
for i in 2 3; do echo "== PC$i =="; ip -n pc$i -br addr show eth0; done
echo "== порти комутатора =="; tc -n sw qdisc show | grep tbf
