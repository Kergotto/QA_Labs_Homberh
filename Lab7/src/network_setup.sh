#!/bin/bash
# Стенд ЛР7: PC1 (ця Ubuntu: iperf3-клієнт, Python, pytest) – канал Fast Ethernet 100 Мбіт/с –
# SRV (окремий вузол: iperf3-сервер, керування по SSH).
set -e
cd "$(dirname "$0")"
U=${SUDO_USER:-$USER}
H=$(getent passwd "$U" | cut -d: -f6)

./network_teardown.sh >/dev/null 2>&1 || true
ip netns add srv
ip link add eth1 type veth peer name eth0 netns srv
ip addr add 10.0.0.1/24 dev eth1
ip link set eth1 up
ip -n srv link set lo up
ip -n srv addr add 10.0.0.2/24 dev eth0
ip -n srv link set eth0 up
ethtool -K eth1 tso off gso off gro off >/dev/null
ip netns exec srv ethtool -K eth0 tso off gso off gro off >/dev/null
./link.sh rate "${RATE:-100mbit}"

# ключ SSH для paramiko (вхід без пароля)
if [ ! -f "$H/.ssh/lab7_ed25519" ]; then
    sudo -u "$U" mkdir -p "$H/.ssh"
    sudo -u "$U" ssh-keygen -q -t ed25519 -N '' -C lab7 -f "$H/.ssh/lab7_ed25519"
fi
grep -q ' lab7$' "$H/.ssh/authorized_keys" 2>/dev/null || cat "$H/.ssh/lab7_ed25519.pub" >> "$H/.ssh/authorized_keys"
chown "$U:" "$H/.ssh/authorized_keys"; chmod 600 "$H/.ssh/authorized_keys"

# sshd на SRV: власне ім'я хоста, лише 10.0.0.2, вхід лише за ключем
mkdir -p /run/sshd
ip netns exec srv unshare --uts sh -c 'hostname srv; exec /usr/sbin/sshd -o ListenAddress=10.0.0.2 -o PidFile=/run/sshd-srv.pid -o PasswordAuthentication=no'

echo "== PC1 =="; ip -br addr show eth1
echo "== SRV =="; ip -n srv -br addr show eth0
echo "== канал =="; ./link.sh show
echo "== sshd на SRV =="; ip netns exec srv ss -ltn | grep ':22 '
