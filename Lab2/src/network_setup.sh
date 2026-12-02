#!/bin/bash
# Два "комп'ютери" PC1 і PC2 у окремих мережевих просторах імен,
# з'єднані віртуальним Ethernet-кабелем (veth-пара).
set -e

PC1_IP=192.168.0.18
PC2_IP=192.168.0.52

for ns in pc1 pc2; do
    ip netns del "$ns" 2>/dev/null || true
    ip netns add "$ns"
done

ip link add eth0 netns pc1 type veth peer name eth0 netns pc2

ip -n pc1 addr add "$PC1_IP/24" dev eth0
ip -n pc2 addr add "$PC2_IP/24" dev eth0

for ns in pc1 pc2; do
    ip -n "$ns" link set lo up
    ip -n "$ns" link set eth0 up
done

for ns in pc1 pc2; do
    echo "== ${ns^^} =="
    ip -n "$ns" -br link show eth0
    ip -n "$ns" -br addr show eth0
done
