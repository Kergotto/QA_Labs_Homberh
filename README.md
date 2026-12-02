# Тестування та контроль якості (QA) вбудованих систем

Лабораторні роботи з дисципліни «Тестування та контроль якості (QA) вбудованих систем», КПІ ім. Ігоря Сікорського, ФІОТ.

Виконав: Гомберг Кирило Вячеславович, група ІО-35.

| № | Тема | Каталог |
|---|------|---------|
| 1 | Linux Introduction. Основні команди ОС Linux | [Lab1](Lab1) |
| 2 | Дослідження засобів канального рівня моделі OSI. Протокол ARP | [Lab2](Lab2) |
| 3 | Дослідження засобів мережного рівня моделі OSI. Статичне та динамічне налаштування IP адресації (DHCP) | [Lab3](Lab3) |

## Lab1

- `ЛР1_Гомберг_ІО-35.docx` – звіт
- `ЛР1_історія_команд_Гомберг_ІО-35.txt` – історія команд обох терміналів
- `screenshots/` – скриншоти виконання

## Lab2

- `ЛР2_Гомберг_ІО-35.docx` – звіт (тестова документація, тест-кейси TC-01 – TC-05)
- `src/network_setup.sh` – стенд PC1–PC2 (network namespaces + veth)
- `src/pc_shell.sh` – термінал на PC1 / PC2
- `src/arp_tests.py` – автоматизовані тест-кейси ARP (tshark + Python)
- `captures/` – файли захоплення трафіку (pcapng) для кожного тест-кейсу
- `test_results.txt` – результат запуску автотестів

Запуск (Ubuntu, потрібні tshark, iputils-arping, net-tools):

```bash
cd Lab2/src
sudo ./network_setup.sh
sudo python3 arp_tests.py
sudo ./network_teardown.sh
```

## Lab3

- `ЛР3_Гомберг_ІО-35.docx` – звіт (тест-кейси TC-01 – TC-06, звіти про дефекти DR-01 – DR-05)
- `src/network_setup.sh` – стенд PC1 (DHCP-сервер і маршрутизатор) – комутатор – PC2, RTR
- `src/pc_shell.sh` – термінал на PC2 / RTR
- `src/dhcp_tests.py` – автоматизовані тест-кейси DHCP для еталонної та дефектних конфігурацій
- `configs/` – еталонний `dhcpd.conf`, дефектні конфігурації `dr01`–`dr04`, сторонній сервер `rogue_router.conf`
- `captures/` – файли захоплення трафіку для кожного сценарію
- `test_results.txt` – результат запуску автотестів

Запуск (Ubuntu, потрібні isc-dhcp-server, isc-dhcp-client, tshark, iptables, traceroute):

```bash
cd Lab3/src
sudo ./network_setup.sh
sudo python3 dhcp_tests.py          # або: sudo python3 dhcp_tests.py dr01
sudo ./network_teardown.sh
```
