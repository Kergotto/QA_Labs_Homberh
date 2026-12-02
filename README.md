# Тестування та контроль якості (QA) вбудованих систем

Лабораторні роботи з дисципліни «Тестування та контроль якості (QA) вбудованих систем», КПІ ім. Ігоря Сікорського, ФІОТ.

Виконав: Гомберг Кирило Вячеславович, група ІО-35.

| № | Тема | Каталог |
|---|------|---------|
| 1 | Linux Introduction. Основні команди ОС Linux | [Lab1](Lab1) |
| 2 | Дослідження засобів канального рівня моделі OSI. Протокол ARP | [Lab2](Lab2) |
| 3 | Дослідження засобів мережного рівня моделі OSI. Статичне та динамічне налаштування IP адресації (DHCP) | [Lab3](Lab3) |
| 4 | Служби DNS та NAT. Підходи до траблшутінгу мережі | [Lab4](Lab4) |
| 5 | Тестування навантаження комп'ютерної мережі (TCP, UDP, iperf) | [Lab5](Lab5) |
| 6 | Інкапсуляція та декапсуляція на прикладі протоколу HTTP (модель OSI) | [Lab6](Lab6) |
| 7 | Основи використання фреймворку Pytest для автоматизації тестування (iperf3, subprocess, paramiko) | [Lab7](Lab7) |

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

## Lab4

- `ЛР4_Гомберг_ІО-35.docx` – звіт (DHCP/NAT Test Plan, тест-кейси TC-01 – TC-08, звіти про дефекти DR-01 – DR-04)
- `src/network_setup.sh` – стенд PC1 (маршрутизатор з NAT, DHCP-сервер) – комутатор – PC2
- `src/pc_shell.sh` – термінал на PC2
- `src/nat_tests.py` – автоматизовані тест-кейси DHCP/NAT для еталонної та дефектних конфігурацій
- `configs/` – еталонний `dhcpd.conf`, дефектний `dr03_wrong_dns.conf`
- `captures/` – файли захоплення трафіку (eth1 і eth0) для кожного сценарію
- `test_results.txt` – результат запуску автотестів

Запуск (Ubuntu, потрібні isc-dhcp-server, isc-dhcp-client, iptables, conntrack, tshark):

```bash
cd Lab4/src
sudo ./network_setup.sh
sudo python3 nat_tests.py          # або: sudo python3 nat_tests.py dr02
sudo ./network_teardown.sh
```

## Lab5

- `ЛР5_Гомберг_ІО-35.docx` – звіт (Load Test Plan, тест-кейси TC-01 – TC-07, звіти про дефекти DR-01 – DR-04)
- `src/network_setup.sh` – стенд PC1 (iperf-сервер, шлюз) – комутатор з портами 100 Мбіт/с – PC2 (iperf-клієнт), PC3
- `src/pc_shell.sh` – термінал на PC2 / PC3
- `src/bashTCP`, `src/plotTCP.gpi` – MTBF-тест і графік з методичних вказівок (без змін)
- `src/plotTCP_fixed.gpi` – графік, виправлений для iperf 2.1.x (DR-01)
- `src/mtbf.py` – аналіз тривалого TCP-тесту: відмови і MTBF
- `src/monitor.py`, `src/plot_monitor.gpi` – моніторинг CPU/RAM/IP-фрагментів PC1 під час навантаження і графіки
- `src/load_tests.py` – автоматизовані тест-кейси навантаження (черга комутатора FIFO і fq_codel)
- `results/` – виводи iperf і CSV моніторингу
- `test_results.txt` – результат запуску автотестів

Запуск (Ubuntu, потрібні iperf (2.1.x), gnuplot, ethtool):

```bash
cd Lab5/src
sudo ./network_setup.sh
sudo python3 load_tests.py fifo fq_codel
sudo ./network_teardown.sh
```

## Lab6

- `ЛР6_Гомберг_ІО-35.docx` – звіт (розподіл стеку OSI для сеансів HTTP і FTP, тест-кейси TC-01 – TC-10, звіти про дефекти DR-01 – DR-04)
- `src/network_setup.sh` – стенд PC2 – комутатор – PC1 (DHCP-сервер, маршрутизатор з NAT) – роутер RTR 192.168.1.1
- `src/router_server.py` – сервіси роутера: веб-інтерфейс з автентифікацією Basic і FTP-сервер
- `src/pc_shell.sh` – термінал на PC2 / RTR
- `src/nat_compare.sh` – порівняння заголовків одного запиту до і після маршрутизатора PC1
- `src/encap_tests.py` – автоматизовані тест-кейси (tshark + Python)
- `configs/dhcpd.conf` – конфігурація DHCP-сервера
- `captures/` – файли захоплення трафіку (pcapng)
- `test_results.txt` – результат запуску автотестів

Запуск (Ubuntu, потрібні isc-dhcp-server, isc-dhcp-client, tshark, curl, python3-pyftpdlib):

```bash
cd Lab6/src
sudo ./network_setup.sh
sudo python3 encap_tests.py
sudo ./network_teardown.sh
```

## Lab7

- `ЛР7_Гомберг_ІО-35.docx` – звіт (тест-кейси TC-01 – TC-03, матриця позитивних і негативних прогонів, звіти про дефекти DR-01 – DR-04)
- `src/network_setup.sh` – стенд PC1 (pytest, iperf3-клієнт) – канал 100 Мбіт/с – SRV (iperf3-сервер, SSH)
- `src/link.sh` – швидкість каналу, блокування порту 5201 для негативних сценаріїв
- `src/iperf_client.py` – частина 1: функція client() на subprocess і фільтр інтервалів
- `src/parser.py` – парсер виводу iperf3 (одиниці зведено до МБайт і Мбіт/с)
- `src/conftest.py` – фікстури server (paramiko, SSH) і client (subprocess), опції порогів
- `src/iperf_test.py`, `src/test_parser.py` – тести pytest
- `src/manual_template.py`, `src/manual_snippet.py` – шаблони з методичних вказівок для відтворення DR-02 – DR-04
- `results/` – збережений вивід клієнта і сервера для кожного прогону
- `test_results.txt` – протокол прогону pytest

Запуск (Ubuntu, потрібні iperf3, openssh-server; pytest і paramiko – у venv):

```bash
cd Lab7/src
sudo ./network_setup.sh
python3 -m venv ~/.venvs/lab7 && source ~/.venvs/lab7/bin/activate && pip install -U pytest paramiko
pytest -v                                   # пороги: --min-transfer 2 --min-bitrate 20
sudo ./link.sh rate 10mbit && pytest -v     # негативний сценарій
sudo ./network_teardown.sh
```
