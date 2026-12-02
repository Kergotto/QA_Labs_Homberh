#!/usr/bin/env python3
"""Автоматизовані тест-кейси DHCP/NAT.
Запуск: sudo python3 nat_tests.py          - еталонна конфігурація і всі дефектні (DR-01..DR-04)
        sudo python3 nat_tests.py dr02     - один сценарій"""
import ipaddress
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
CONFIGS, CAPTURES = LAB / "configs", LAB / "captures"
CLIENT, LAN_IF = "pc2", "eth1"
WAN_IF = subprocess.run(["ip", "route", "show", "default"], capture_output=True,
                        text=True).stdout.split()[4]
LAN_NET, ROUTER = "10.0.0.0/8", "10.0.0.1"
POOL = (ipaddress.ip_address("10.0.0.10"), ipaddress.ip_address("10.0.0.20"))
DNS_SERVERS = ["172.29.64.1", "8.8.8.8"]
PC1_TARGET, PC2_TARGET, NAME = "1.1.1.1", "8.8.8.8", "google.com"
MAX_RESOLVE_S = 3

DHCLIENT = (f"dhclient -cf '{CONFIGS}/dhclient-test.conf' "
            "-lf /tmp/lab4_dhclient.leases -pf /tmp/lab4_dhclient.pid")
NAT_OK = [f"-t nat -A POSTROUTING -s {LAN_NET} -o {WAN_IF} -j MASQUERADE"]

# сценарій: назва, конфігурація DHCP, ip_forward, правила iptables
SCENARIOS = {
    "reference": ("Еталонна конфігурація", "dhcpd.conf", 1, NAT_OK),
    "dr01": ("DR-01 Вимкнено пересилання пакетів", "dhcpd.conf", 0, NAT_OK),
    "dr02": ("DR-02 MASQUERADE на чужому інтерфейсі", "dhcpd.conf", 1,
             ["-t nat -A POSTROUTING -o wlp2s0 -s 10.0.0.0/24 -j MASQUERADE"]),
    "dr03": ("DR-03 Хибний DNS-сервер у DHCP", "dr03_wrong_dns.conf", 1, NAT_OK),
    "dr04": ("DR-04 Політика FORWARD DROP", "dhcpd.conf", 1, NAT_OK + ["-P FORWARD DROP"]),
}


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


def loss(out):
    m = re.search(r"(\d+)% packet loss", out)
    return int(m.group(1)) if m else 100


def ping(ip, ns=None):
    return loss(run(f"ping -c 3 -W 1 -i 0.3 {ip}", ns).stdout)


def apply_router(forward, rules):
    run("iptables -t nat -F POSTROUTING")
    run("iptables -P FORWARD ACCEPT")
    run("conntrack -F")
    run(f"sysctl -qw net.ipv4.ip_forward={forward}")
    for r in rules:
        run("iptables " + r)


def reset_client():
    run("pkill -x dhclient")
    run(f"ip addr flush dev eth0", CLIENT)
    Path(f"/etc/netns/{CLIENT}/resolv.conf").write_text("")
    Path("/tmp/lab4_dhclient.leases").unlink(missing_ok=True)


class Server:
    """dhcpd на PC1 з конфігурацією, що тестується"""

    def __init__(self, conf):
        self.conf, self.leases = conf, Path("/tmp/lab4_pc1.leases")

    def __enter__(self):
        self.leases.write_text("")
        self.proc = subprocess.Popen(
            ["dhcpd", "-d", "-4", "-cf", str(self.conf), "-lf", str(self.leases),
             "-pf", f"{self.leases}.pid", LAN_IF], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        return self

    def __exit__(self, *exc):
        self.proc.terminate()
        self.proc.wait()


class Capture:
    """tshark на інтерфейсі PC1: eth1 (локальна мережа) або eth0 (Інтернет)"""

    def __init__(self, name, iface, flt):
        self.iface, self.flt = iface, flt
        self.tmp = Path(f"/tmp/{name}.pcapng")
        self.dst = CAPTURES / self.tmp.name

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
        cmd = ["tshark", "-r", str(self.tmp), "-Y", display_filter, "-T", "fields", "-E", "separator=|"]
        for f in fields:
            cmd += ["-e", f]
        return [ln.split("|") for ln in run(cmd).stdout.splitlines()]


class TestCase:
    def __init__(self, tc_id, title):
        self.tc_id, self.title, self.checks, self.blocked = tc_id, title, [], False

    def check(self, ok, text):
        self.checks.append((bool(ok), text))

    @property
    def status(self):
        if self.blocked:
            return "BLOCKED"
        return "PASS" if all(ok for ok, _ in self.checks) else "FAIL"


def run_scenario(key):
    title, conf, forward, rules = SCENARIOS[key]
    reset_client()
    apply_router(forward, rules)
    wan_ip = re.search(r"inet (\S+)/", run(f"ip -4 -o addr show dev {WAN_IF}").stdout).group(1)
    r = {}
    with Server(CONFIGS / conf), \
            Capture(f"{key}_lan", LAN_IF, "arp or icmp or udp port 53") as lan, \
            Capture(f"{key}_wan", WAN_IF, f"icmp and host {PC2_TARGET}") as wan:
        r["dhcp"] = on_client(f"{DHCLIENT} -1 eth0", timeout=40).returncode
        addr = re.search(r"inet (\S+)", run("ip -4 -o addr show dev eth0", CLIENT).stdout)
        r["iface"] = ipaddress.ip_interface(addr.group(1)) if addr else None
        gw = re.search(r"default via (\S+)", run("ip route", CLIENT).stdout)
        r["gw"] = gw.group(1) if gw else None
        r["dns"] = re.findall(r"^nameserver (\S+)", Path(f"/etc/netns/{CLIENT}/resolv.conf").read_text(), re.M)
        run(f"ip neigh flush dev {LAN_IF}")
        r["pc1_pc2"] = ping(r["iface"].ip) if r["iface"] else 100
        r["pc2_pc1"] = ping(ROUTER, CLIENT)
        r["pc1_inet"] = ping(PC1_TARGET)
        r["forward"] = run("sysctl -n net.ipv4.ip_forward").stdout.strip()
        r["policy"] = re.search(r"-P FORWARD (\w+)", run("iptables -S FORWARD").stdout).group(1)
        r["nat"] = run("iptables -t nat -S POSTROUTING").stdout
        r["pc2_inet"] = ping(PC2_TARGET, CLIENT)
        r["conntrack"] = run(f"conntrack -L -p icmp -d {PC2_TARGET}").stdout
        t0 = time.time()
        res = run(f"getent ahostsv4 {NAME}", CLIENT, timeout=20)
        r["resolve"] = (res.returncode == 0, time.time() - t0)
        r["pc2_name"] = loss(run(f"ping -c 2 -W 2 {NAME}", CLIENT, timeout=20).stdout)
    reset_client()

    tests, ip = [], r["iface"].ip if r["iface"] else None
    t = TestCase("TC-01", "Отримання мережевих параметрів від DHCP")
    t.check(r["dhcp"] == 0 and ip and POOL[0] <= ip <= POOL[1], f"адреса PC2: {r['iface'] or 'немає'}")
    t.check(r["gw"] == ROUTER, f"шлюз: {r['gw']} (очікується {ROUTER})")
    t.check(r["dns"] == DNS_SERVERS, f"DNS: {', '.join(r['dns']) or '-'} (очікується {', '.join(DNS_SERVERS)})")
    tests.append(t)

    t = TestCase("TC-02", "Локальний зв'язок PC1 - PC2")
    t.blocked = ip is None
    if ip:
        t.check(r["pc1_pc2"] == 0, f"ping PC1 -> {ip}: втрати {r['pc1_pc2']}%")
        t.check(r["pc2_pc1"] == 0, f"ping PC2 -> {ROUTER}: втрати {r['pc2_pc1']}%")
        arp = lan.fields("arp", "arp.opcode")
        t.check(["1"] in arp and ["2"] in arp, "у Wireshark є ARP-запит і ARP-відповідь")
    tests.append(t)

    t = TestCase("TC-03", "Доступ PC1 до Інтернету")
    t.check(r["pc1_inet"] == 0, f"ping {PC1_TARGET} з PC1: втрати {r['pc1_inet']}%")
    tests.append(t)

    t = TestCase("TC-04", "Налаштування маршрутизатора PC1")
    t.check(r["forward"] == "1", f"net.ipv4.ip_forward = {r['forward']}")
    t.check(r["policy"] == "ACCEPT", f"політика ланцюжка FORWARD: {r['policy']}")
    want = f"-s {LAN_NET} -o {WAN_IF} -j MASQUERADE"
    got = [ln[len("-A POSTROUTING "):] for ln in r["nat"].splitlines() if ln.startswith("-A")]
    t.check(want in got, f"правило NAT: {'; '.join(got) or 'немає'}")
    tests.append(t)

    t = TestCase("TC-05", "Доступ PC2 до Інтернету через NAT")
    t.blocked = ip is None
    if ip:
        t.check(r["pc2_inet"] == 0, f"ping {PC2_TARGET} з PC2: втрати {r['pc2_inet']}%")
    tests.append(t)

    t = TestCase("TC-06", "Трансляція адреси PC2 на PC1")
    t.blocked = ip is None
    if ip:
        srcs = [s for s, in wan.fields("icmp.type == 8", "ip.src")]
        t.check(srcs and set(srcs) == {wan_ip},
                f"Echo request на {WAN_IF}: джерело {', '.join(sorted(set(srcs))) or 'пакетів немає'} (очікується {wan_ip})")
        t.check(f"src={PC2_TARGET} dst={wan_ip}" in r["conntrack"], "запис трансляції в conntrack")
    tests.append(t)

    t = TestCase("TC-07", "Розв'язання доменних імен на PC2")
    t.blocked = ip is None
    if ip:
        ok, sec = r["resolve"]
        t.check(ok and sec <= MAX_RESOLVE_S, f"{NAME} розв'язано: {'так' if ok else 'ні'}, {sec:.1f} с")
        t.check(r["pc2_name"] == 0, f"ping {NAME}: втрати {r['pc2_name']}%")
    tests.append(t)
    return title, tests


def main():
    keys = sys.argv[1:] or list(SCENARIOS)
    CAPTURES.mkdir(exist_ok=True)
    was_active = run("systemctl is-active isc-dhcp-server").stdout.strip() == "active"
    run("systemctl stop isc-dhcp-server")
    summary = []
    try:
        for key in keys:
            title, tests = run_scenario(key)
            print(f"=== {title} ===")
            for t in tests:
                print(f"[{t.tc_id}] {t.title}: {t.status}")
                for ok, text in t.checks:
                    print(f"    {'+' if ok else '-'} {text}")
            summary.append((key, tests))
            print()
    finally:
        reset_client()
        apply_router(1, NAT_OK)
        if was_active:
            run("systemctl start isc-dhcp-server")

    print("Підсумок   " + " ".join(f"{t.tc_id:>7}" for t in summary[0][1]))
    for key, tests in summary:
        print(f"{key:<10} " + " ".join(f"{t.status:>7}" for t in tests))
    ref = dict(summary).get("reference")
    return 0 if ref is None or all(t.status == "PASS" for t in ref) else 1


if __name__ == "__main__":
    sys.exit(main())
