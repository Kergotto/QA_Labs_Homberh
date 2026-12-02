#!/bin/bash
# Один і той самий HTTP-запит до (eth1, LAN) і після (eth2, бік роутера) маршрутизатора PC1:
# які поля заголовків змінюються при деінкапсуляції-інкапсуляції на мережному рівні
F=${1:-nat.pcapng}
{
    echo "iface eth.src eth.dst ip.src ip.dst ttl ip.csum sport tcp.csum len"
    tshark -r "$F" -Y http.request -T fields \
        -e frame.interface_name -e eth.src -e eth.dst -e ip.src -e ip.dst \
        -e ip.ttl -e ip.checksum -e tcp.srcport -e tcp.checksum -e frame.len
} | column -t -o ' '
