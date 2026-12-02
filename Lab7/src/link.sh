#!/bin/bash
# Стан каналу PC1 – SRV:
#   ./link.sh rate 100mbit   – обмеження швидкості в обох напрямках
#   ./link.sh unlimited      – без обмеження
#   ./link.sh block|unblock  – SRV відхиляє з'єднання на порт iperf3 (5201)
#   ./link.sh show
case $1 in
  rate)
    tc qdisc replace dev eth1 root tbf rate "$2" burst 64kb latency 50ms
    tc -n srv qdisc replace dev eth0 root tbf rate "$2" burst 64kb latency 50ms ;;
  unlimited)
    tc qdisc del dev eth1 root 2>/dev/null
    tc -n srv qdisc del dev eth0 root 2>/dev/null; true ;;
  block)
    ip netns exec srv iptables -C INPUT -p tcp --dport 5201 -j REJECT --reject-with tcp-reset 2>/dev/null ||
      ip netns exec srv iptables -A INPUT -p tcp --dport 5201 -j REJECT --reject-with tcp-reset ;;
  unblock)
    ip netns exec srv iptables -D INPUT -p tcp --dport 5201 -j REJECT --reject-with tcp-reset 2>/dev/null; true ;;
  show)
    tc qdisc show dev eth1 | grep -E 'tbf|noqueue|fq_codel' | sed 's/^/PC1 eth1: /'
    ip netns exec srv iptables -S INPUT | grep 5201 | sed 's/^/SRV: /'; true ;;
  *) echo "використання: $0 rate R | unlimited | block | unblock | show"; exit 1 ;;
esac
