#!/usr/bin/env python3
"""Автоматизовані тест-кейси ЛР6: стек протоколів OSI для сеансів DHCP, HTTP і FTP,
інкапсуляція на PC2 і деінкапсуляція/повторна інкапсуляція на маршрутизаторі PC1.
Потрібен стенд network_setup.sh. Запуск: sudo python3 encap_tests.py"""
import base64
import hashlib
import ipaddress
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent
LAB = SRC.parent
CONFIGS, CAPTURES = LAB / "configs", LAB / "captures"
CLIENT, LAN_IF, RTR_IF = "pc2", "eth1", "eth2"
GATEWAY, ROUTER, NAT_IP = "10.0.0.1", "192.168.1.1", "192.168.1.2"
POOL = (ipaddress.ip_address("10.0.0.10"), ipaddress.ip_address("10.0.0.20"))
WEB = ("admin", "admin")
FTP = ("student", "qa2026")
FTP_FILE = "config_backup.txt"
LEASES = Path("/tmp/lab6_dhclient.leases")
DHCLIENT = f"dhclient -v -1 -lf {LEASES} -pf /tmp/lab6_dhclient.pid eth0"
DHCP_TYPES = {"1": "Discover", "2": "Offer", "3": "Request", "5": "ACK"}


def run(cmd, ns=None, timeout=60):
    if isinstance(cmd, str):
        cmd = cmd.split()
    if ns:
        cmd = ["ip", "netns", "exec", ns] + cmd
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timeout")


def on_client(cmd, timeout=60):
    """команда на PC2 (з власним hostname, як окремий комп'ютер)"""
    return run(["unshare", "--uts", "sh", "-c", f"hostname {CLIENT}; {cmd}"], CLIENT, timeout)


def mac(iface, ns=None):
    return Path(f"/sys/class/net/{iface}/address").read_text().strip() if not ns else \
        run(f"cat /sys/class/net/{iface}/address", ns).stdout.strip()


def reset_client(keep_lease=False):
    run("pkill -x dhclient")
    run("ip addr flush dev eth0", CLIENT)
    if not keep_lease:
        LEASES.unlink(missing_ok=True)


class Service:
    """фоновий процес на час тестів (dhcpd на PC1, сервіси роутера в netns rtr)"""

    def __init__(self, cmd, ns=None):
        self.cmd = (["ip", "netns", "exec", ns] if ns else []) + cmd

    def __enter__(self):
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        return self

    def __exit__(self, *exc):
        self.proc.terminate()
        self.proc.wait()


class Capture:
    """tshark на інтерфейсі PC1 з перевіркою контрольних сум"""

    def __init__(self, name, iface, flt):
        self.iface, self.flt = iface, flt
        self.tmp = Path(f"/tmp/lab6_{name}.pcapng")
        self.dst = CAPTURES / f"{name}.pcapng"

    def __enter__(self):
        self.tmp.unlink(missing_ok=True)
        self.proc = subprocess.Popen(["tshark", "-q", "-i", self.iface, "-f", self.flt, "-w", str(self.tmp)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        return self

    def __exit__(self, *exc):
        time.sleep(0.5)
        self.proc.terminate()
        self.proc.wait()
        shutil.copy(self.tmp, self.dst)

    def fields(self, display_filter, *fields):
        cmd = ["tshark", "-r", str(self.tmp), "-o", "ip.check_checksum:TRUE", "-o", "tcp.check_checksum:TRUE",
               "-Y", display_filter, "-T", "fields", "-E", "separator=|", "-E", "occurrence=f"]
        for f in fields:
            cmd += ["-e", f]
        return [ln.split("|") for ln in run(cmd).stdout.splitlines()]


class TestCase:
    def __init__(self, tc_id, title):
        self.tc_id, self.title, self.checks = tc_id, title, []

    def check(self, ok, text):
        self.checks.append((bool(ok), text))

    @property
    def status(self):
        return "PASS" if self.checks and all(ok for ok, _ in self.checks) else "FAIL"


def dhcp_session(name, keep_lease):
    reset_client(keep_lease)
    with Capture(name, LAN_IF, "udp port 67 or udp port 68") as cap:
        log = on_client(DHCLIENT, timeout=40).stderr
    rows = cap.fields("dhcp", "dhcp.option.dhcp", "dhcp.id", "eth.dst", "ip.src", "ip.dst", "udp.srcport",
                      "udp.dstport", "dhcp.hw.mac_addr", "dhcp.ip.your", "dhcp.option.requested_ip_address")
    keys = ("type", "xid", "eth_dst", "ip_src", "ip_dst", "sport", "dport", "chaddr", "yiaddr", "req_ip")
    return [dict(zip(keys, r)) for r in rows], log


def curl(args):
    return on_client(f"curl -s -m 5 {args}", timeout=15)


def tests_dhcp():
    out = []
    pc2_mac = mac("eth0", CLIENT)
    msgs, log = dhcp_session("tc01_dhcp_dora", keep_lease=False)
    seq = [DHCP_TYPES.get(m["type"], m["type"]) for m in msgs]
    t = TestCase("TC-01", "Сеанс DHCP: DORA і поля заголовків")
    t.check(seq == ["Discover", "Offer", "Request", "ACK"], f"послідовність: {' -> '.join(seq) or 'немає'}")
    t.check(len({m["xid"] for m in msgs}) == 1, f"Transaction ID однаковий: {', '.join(sorted({m['xid'] for m in msgs}))}")
    d = next((m for m in msgs if m["type"] == "1"), {})
    t.check(d.get("eth_dst") == "ff:ff:ff:ff:ff:ff" and d.get("ip_src") == "0.0.0.0"
            and d.get("ip_dst") == "255.255.255.255",
            f"Discover: MAC {d.get('eth_dst')}, IP {d.get('ip_src')} -> {d.get('ip_dst')} (широкомовний)")
    t.check((d.get("sport"), d.get("dport")) == ("68", "67"), f"Discover: UDP {d.get('sport')} -> {d.get('dport')}")
    t.check(d.get("chaddr") == pc2_mac, f"Discover: апаратна адреса клієнта {d.get('chaddr')} = MAC PC2")
    o = next((m for m in msgs if m["type"] == "2"), {})
    offered = o.get("yiaddr", "")
    t.check(offered and POOL[0] <= ipaddress.ip_address(offered) <= POOL[1], f"Offer: Your IP {offered or '-'} з пулу")
    r = next((m for m in msgs if m["type"] == "3"), {})
    t.check(r.get("req_ip") == offered, f"Request: опція 50 = {r.get('req_ip') or '-'}")
    a = next((m for m in msgs if m["type"] == "5"), {})
    t.check(a.get("yiaddr") == offered, f"ACK: адреса {a.get('yiaddr') or '-'} підтверджена")
    out.append(t)

    t = TestCase("TC-02", "Параметри мережі PC2 після DHCP")
    addr = re.search(r"inet (\S+)", run("ip -4 -o addr show dev eth0", CLIENT).stdout)
    iface = ipaddress.ip_interface(addr.group(1)) if addr else None
    t.check(iface and str(iface.ip) == offered, f"адреса PC2: {iface or 'немає'}")
    t.check(iface and iface.network.prefixlen == 8, "маска 255.0.0.0")
    gw = re.search(r"^0\.0\.0\.0\s+(\S+)", run("route -n", CLIENT).stdout, re.M)
    t.check(gw and gw.group(1) == GATEWAY, f"route -n: шлюз за замовчуванням {gw.group(1) if gw else '-'}")
    out.append(t)

    t = TestCase("TC-03", "ARP і ping PC1 -> PC2")
    run(f"ip neigh flush dev {LAN_IF}")
    with Capture("tc03_arp_icmp", LAN_IF, "arp or icmp") as cap:
        res = run(f"ping -c 3 -i 0.3 -W 1 {offered}")
    m = re.search(r"(\d+)% packet loss", res.stdout)
    t.check(m and m.group(1) == "0", f"ping {offered}: втрати {m.group(1) if m else 100}%")
    arp = cap.fields("arp", "arp.opcode", "arp.dst.proto_ipv4", "arp.src.hw_mac")
    t.check(any(a[0] == "1" and a[1] == offered for a in arp), f"ARP-запит Who has {offered}? Tell {GATEWAY}")
    t.check(any(a[0] == "2" and a[2] == pc2_mac for a in arp), f"ARP-відповідь: {offered} is at {pc2_mac}")
    out.append(t)

    t = TestCase("TC-04", "Скорочений сеанс DHCP (INIT-REBOOT)")
    short, _ = dhcp_session("tc04_dhcp_short", keep_lease=True)
    s1 = [DHCP_TYPES.get(m["type"], m["type"]) for m in short]
    t.check(s1 == ["Request", "ACK"], f"запис є в обох dhcpd.leases і dhclient.leases: {' -> '.join(s1)}")
    full, _ = dhcp_session("tc04_dhcp_server_only", keep_lease=False)
    s2 = [DHCP_TYPES.get(m["type"], m["type"]) for m in full]
    t.check(s2 == ["Discover", "Offer", "Request", "ACK"],
            f"запис лише в dhcpd.leases сервера: {' -> '.join(s2)}")
    out.append(t)

    t = TestCase("TC-05", "Журнал dhclient -v відповідає трафіку")
    wire = msgs[0]["xid"] if msgs else "-"
    for kind, xid in re.findall(r"(DHCP\w+) .*?\(xid=(0x[0-9a-f]+)\)", log):
        t.check(int(xid, 16) == int(wire, 16), f"{kind}: у журналі xid={xid}, у кадрі {wire}")
    out.append(t)
    return out, offered


def tests_http(pc2_ip):
    out = []
    url = f"http://{ROUTER}/"
    t = TestCase("TC-06", "Інкапсуляція HTTP-запиту (PC2)")
    with Capture("tc06_http", LAN_IF, "tcp port 80") as cap:
        res = curl(f"-u {WEB[0]}:{WEB[1]} -o /dev/null -w %{{http_code}} {url}")
    get = cap.fields("http.request", "frame.protocols", "frame.len", "ip.len", "ip.hdr_len", "tcp.hdr_len",
                     "tcp.len", "tcp.stream")
    if get:
        proto, flen, iplen, iph, tcph, tcplen, stream = get[0]
        t.check(proto == "eth:ethertype:ip:tcp:http", f"стек кадру: {proto}")
        t.check(int(flen) - int(iplen) == 14, f"заголовок Ethernet: {int(flen) - int(iplen)} Б")
        t.check(iph == "20", f"заголовок IPv4: {iph} Б")
        t.check(int(tcph) >= 20, f"заголовок TCP: {tcph} Б (20 + опції)")
        total = 14 + int(iph) + int(tcph) + int(tcplen)
        t.check(total == int(flen), f"14 + {iph} + {tcph} + {tcplen} (HTTP) = {total} = довжина кадру {flen}")
        flags = cap.fields(f"tcp.stream == {stream}", "tcp.flags.syn", "tcp.flags.ack", "tcp.flags.fin", "http.request")
        hs = [(f[0], f[1]) for f in flags[:3]]
        t.check(hs == [("True", "False"), ("True", "True"), ("False", "True")] and flags[3][3] == "True",
                "SYN, SYN-ACK, ACK перед GET (транспортний рівень встановлює з'єднання)")
        t.check(sum(f[2] == "True" for f in flags) == 2, "з'єднання закрито FIN з обох боків")
    else:
        t.check(False, "HTTP-запит не перехоплено")
    t.check(res.stdout == "200", f"відповідь сервера: {res.stdout or '-'}")
    out.append(t)

    t = TestCase("TC-07", "Автентифікація веб-інтерфейсу роутера")
    no = curl(f"-o /dev/null -D - {url}").stdout
    t.check(no.startswith("HTTP/1.0 401") and "WWW-Authenticate: Basic" in no, "без облікових даних: 401 + WWW-Authenticate")
    bad = curl(f"-u {WEB[0]}:wrong -o /dev/null -w %{{http_code}} {url}").stdout
    t.check(bad == "401", f"хибний пароль: {bad}")
    page = curl(f"-u {WEB[0]}:{WEB[1]} {url}").stdout
    t.check("Router 192.168.1.1" in page, "правильні облікові дані: сторінка стану роутера")
    out.append(t)

    t = TestCase("TC-08", "Деінкапсуляція і повторна інкапсуляція на PC1 (маршрутизатор, NAT)")
    with Capture("tc08_lan", LAN_IF, "tcp port 80") as lan, Capture("tc08_rtr", RTR_IF, "tcp port 80") as wan:
        curl(f"-u {WEB[0]}:{WEB[1]} -o /dev/null {url}")
    f = ("eth.src", "eth.dst", "ip.src", "ip.ttl", "ip.checksum.status", "tcp.checksum.status", "tcp.payload")
    a, b = lan.fields("http.request", *f), wan.fields("http.request", *f)
    if a and b:
        a, b = a[0], b[0]
        t.check(a[0] == mac("eth0", CLIENT) and a[1] == mac(LAN_IF), f"LAN: MAC {a[0]} -> {a[1]} (PC2 -> PC1)")
        t.check(b[0] == mac(RTR_IF) and b[1] == mac("eth0", "rtr"), f"бік роутера: MAC {b[0]} -> {b[1]} (новий кадр)")
        t.check(a[2] == pc2_ip and b[2] == NAT_IP, f"IP джерела: {a[2]} -> {b[2]} (NAT)")
        t.check(int(b[3]) == int(a[3]) - 1, f"TTL: {a[3]} -> {b[3]}")
        t.check(a[4] == b[4] == "1" and a[5] == b[5] == "1", "контрольні суми IP і TCP коректні в обох кадрах")
        t.check(a[6] == b[6], f"дані HTTP без змін ({len(a[6]) // 2} Б)")
    else:
        t.check(False, "запит не перехоплено на одному з інтерфейсів")
    out.append(t)
    return out, cap


def tests_ftp(http_cap):
    out = []
    t = TestCase("TC-09", "Сеанс FTP: керуюче з'єднання і з'єднання даних")
    local = "/tmp/lab6_ftp_download"
    with Capture("tc09_ftp", LAN_IF, "tcp port 21 or tcp portrange 50000-50009") as cap:
        curl(f"-u {FTP[0]}:{FTP[1]} ftp://{ROUTER}/ -o /tmp/lab6_ftp_list ftp://{ROUTER}/{FTP_FILE} -o {local}")
    src = run(f"cat /tmp/rtr_ftp/{FTP_FILE}", "rtr").stdout.encode()
    got = Path(local).read_bytes() if Path(local).exists() else b""
    t.check(got and hashlib.md5(got).hexdigest() == hashlib.md5(src).hexdigest(),
            f"MD5 завантаженого файлу збігається з оригіналом ({len(got)} Б)")
    syn = cap.fields("tcp.flags.syn == 1 && tcp.flags.ack == 0", "tcp.dstport")
    ports = [p for p, in syn]
    t.check(ports.count("21") == 1, f"одне керуюче з'єднання (порт 21) на весь сеанс: {ports.count('21')}")
    data = [p for p in ports if p != "21"]
    t.check(len(data) == 2, f"окреме з'єднання даних на LIST і RETR: порти {', '.join(data)}")
    cmds = [c.strip() for c, in cap.fields("ftp.request.command", "ftp.request.command")]
    t.check(cmds[:2] == ["USER", "PASS"] and "RETR" in cmds, f"команди: {' '.join(cmds)}")
    codes = [c.strip() for c, in cap.fields("ftp.response.code", "ftp.response.code")]
    t.check("230" in codes and codes.count("226") == 2, "230 Login successful, 226 Transfer complete x2")
    out.append(t)

    t = TestCase("TC-10", "Облікові дані не передаються відкритим текстом")
    http = http_cap.fields("http.authorization", "http.authorization")
    token = http[0][0].split()[-1] if http else ""
    creds = base64.b64decode(token).decode() if token else "-"
    t.check(not token, f"HTTP: заголовок Authorization: Basic {token} = «{creds}»")
    pw = cap.fields('ftp.request.command == "PASS"', "ftp.request.arg")
    t.check(not pw, f"FTP: команда PASS {pw[0][0] if pw else '-'}")
    out.append(t)
    return out


def main():
    CAPTURES.mkdir(exist_ok=True)
    run("pkill -x dhcpd")
    run("sysctl -qw net.ipv4.ip_forward=1")
    nat = f"-t nat -C POSTROUTING -s 10.0.0.0/8 -o {RTR_IF} -j MASQUERADE"
    if run("iptables " + nat).returncode:
        run("iptables " + nat.replace("-C", "-A"))
    router = None if run("pgrep -f router_server.py").returncode == 0 else \
        Service(["python3", str(SRC / "router_server.py")], "rtr")
    srv_leases = Path("/tmp/lab6_dhcpd.leases")
    srv_leases.write_text("")
    tests = []
    try:
        if router:
            router.__enter__()
        with Service(["dhcpd", "-d", "-4", "-cf", str(CONFIGS / "dhcpd.conf"), "-lf", str(srv_leases),
                      "-pf", "/tmp/lab6_dhcpd.pid", LAN_IF]):
            dhcp, pc2_ip = tests_dhcp()
            tests += dhcp
            http, http_cap = tests_http(pc2_ip)
            tests += http
            tests += tests_ftp(http_cap)
    finally:
        if router:
            router.__exit__()
        reset_client()

    for t in tests:
        print(f"[{t.tc_id}] {t.title}: {t.status}")
        for ok, text in t.checks:
            print(f"    {'+' if ok else '-'} {text}")
    print("\nПідсумок: " + ", ".join(f"{t.tc_id} {t.status}" for t in tests))
    return 0 if all(t.status == "PASS" for t in tests) else 1


if __name__ == "__main__":
    sys.exit(main())
