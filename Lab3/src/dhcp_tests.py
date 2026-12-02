#!/usr/bin/env python3
"""Автоматизовані тест-кейси DHCP.
Запуск: sudo python3 dhcp_tests.py            - еталонна конфігурація і всі дефектні (DR-01..DR-05)
        sudo python3 dhcp_tests.py dr01       - один сценарій"""
import ipaddress
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
CONFIGS, CAPTURES = LAB / "configs", LAB / "captures"
CLIENT, ROGUE = "pc2", "rtr"
SERVER_IP, EXTERNAL_IP = "10.0.0.1", "8.8.8.8"
# вимоги до мережі (очікувані результати)
POOL = (ipaddress.ip_address("10.0.0.10"), ipaddress.ip_address("10.0.0.20"))
PREFIX, ROUTER, DOMAIN, LEASE_TIME = 8, "10.0.0.1", "mydomain.example", "600"
REPEATS = 4

DHCLIENT = (f"dhclient -cf '{CONFIGS}/dhclient-test.conf' "
            "-lf /tmp/lab3_dhclient.leases -pf /tmp/lab3_dhclient.pid")
FIELDS = ["frame.number", "ip.src", "dhcp.option.dhcp", "dhcp.id", "dhcp.ip.your",
          "dhcp.option.dhcp_server_id", "dhcp.option.ip_address_lease_time"]
DISCOVER, OFFER, REQUEST, ACK, RELEASE = "1", "2", "3", "5", "7"

SCENARIOS = {
    "reference": ("Еталонна конфігурація", "dhcpd.conf", None),
    "dr01": ("DR-01 Хибний маршрутизатор (варіант 0)", "dr01_wrong_router.conf", None),
    "dr02": ("DR-02 Хибна маска мережі", "dr02_wrong_mask.conf", None),
    "dr03": ("DR-03 Не вказано діапазон адрес", "dr03_no_range.conf", None),
    "dr04": ("DR-04 Синтаксична помилка в dhcpd.conf", "dr04_syntax_error.conf", None),
    "dr05": ("DR-05 Другий DHCP-сервер у мережі", "dhcpd.conf", "rogue_router.conf"),
}


def run(cmd, ns=None, timeout=60):
    if ns:
        cmd = ["ip", "netns", "exec", ns] + cmd
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timeout")


def on_client(cmd, timeout=60):
    """команда на PC2 (з власним hostname, як окремий комп'ютер)"""
    return run(["unshare", "--uts", "sh", "-c", f"hostname {CLIENT}; {cmd}"], CLIENT, timeout)


def client_state():
    out = run(["ip", "-4", "-o", "addr", "show", "dev", "eth0"], CLIENT).stdout
    m = re.search(r"inet (\S+)", out)
    gw = re.search(r"default via (\S+)", run(["ip", "route"], CLIENT).stdout)
    return {"iface": ipaddress.ip_interface(m.group(1)) if m else None,
            "gw": gw.group(1) if gw else None,
            "resolv": Path(f"/etc/netns/{CLIENT}/resolv.conf").read_text()}


def ping(ip):
    out = run(["ping", "-c", "2", "-W", "1", "-i", "0.3", ip], CLIENT).stdout
    m = re.search(r"(\d+)% packet loss", out)
    return int(m.group(1)) if m else 100


def acquire():
    Path("/tmp/lab3_dhclient.leases").unlink(missing_ok=True)
    return on_client(f"{DHCLIENT} -1 -v eth0", timeout=40)


def release():
    return on_client(f"{DHCLIENT} -r -v eth0")


def reset_client():
    run(["pkill", "-x", "dhclient"])
    run(["ip", "addr", "flush", "dev", "eth0"], CLIENT)
    Path(f"/etc/netns/{CLIENT}/resolv.conf").write_text("")


class Server:
    """dhcpd з конфігурацією, що тестується (на PC1 або на RTR)"""

    def __init__(self, conf, ns=None, iface="eth1", name="pc1"):
        self.conf, self.ns, self.iface = conf, ns, iface
        self.leases = Path(f"/tmp/lab3_{name}.leases")
        self.log = Path(f"/tmp/lab3_{name}.log")

    def __enter__(self):
        self.leases.write_text("")
        cmd = ["dhcpd", "-d", "-4", "-cf", str(self.conf), "-lf", str(self.leases),
               "-pf", f"{self.leases}.pid", self.iface]
        if self.ns:
            cmd = ["ip", "netns", "exec", self.ns] + cmd
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=self.log.open("w"))
        time.sleep(1.5)
        self.failed = self.proc.poll() is not None
        return self

    def __exit__(self, *exc):
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait()

    def error(self):
        lines = self.log.read_text().replace(f"{CONFIGS}/", "").splitlines()
        return next((ln for ln in lines if " line " in ln), lines[-1] if lines else "")


class Capture:
    """tshark на інтерфейсі eth1 комп'ютера PC1"""

    def __init__(self, name):
        self.tmp = Path(f"/tmp/{name}.pcapng")
        self.dst = CAPTURES / self.tmp.name
        self.packets = []

    def __enter__(self):
        self.tmp.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            ["tshark", "-q", "-i", "eth1", "-f", "udp port 67 or udp port 68 or arp or icmp",
             "-w", str(self.tmp)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        return self

    def __exit__(self, *exc):
        time.sleep(0.5)
        self.proc.terminate()
        self.proc.wait()
        shutil.copy(self.tmp, self.dst)
        cmd = ["tshark", "-r", str(self.tmp), "-Y", "dhcp", "-T", "fields", "-E", "separator=|"]
        for f in FIELDS:
            cmd += ["-e", f]
        lines = run(cmd).stdout.splitlines()
        self.packets = [dict(zip(FIELDS, ln.split("|"))) for ln in lines]

    def dhcp(self, msg_type):
        return [p for p in self.packets if p["dhcp.option.dhcp"] == msg_type]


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


def lease_block(text, ip):
    blocks = re.findall(rf"lease {re.escape(ip)} \{{(.*?)\}}", text, re.S)
    return blocks[-1] if blocks else ""


def binding_state(block):
    m = re.search(r"^\s*binding state (\w+);", block, re.M)
    return m.group(1) if m else None


def run_scenario(key):
    title, conf, rogue = SCENARIOS[key]
    reset_client()
    srv = Server(CONFIGS / conf)
    rogue_srv = Server(CONFIGS / rogue, ROGUE, "eth0", "rogue") if rogue else None
    with srv:
        if rogue_srv:
            rogue_srv.__enter__()
        with Capture(f"{key}") as cap:
            got = acquire()
            st = client_state()
            mac = run(["cat", "/sys/class/net/eth0/address"], CLIENT).stdout.strip()
            loss_gw, loss_ext = ping(ROUTER), ping(EXTERNAL_IP)
            time.sleep(0.5)
            lease_text = srv.leases.read_text()
            release()
            time.sleep(1)
            after = client_state()
            released_text = srv.leases.read_text()
        winners = []
        if st["iface"]:
            for _ in range(REPEATS):
                acquire()
                ip = client_state()["iface"]
                winners.append(str(ip.ip) if ip else "-")
                release()
        if rogue_srv:
            rogue_srv.__exit__()
    reset_client()

    ip = st["iface"].ip if st["iface"] else None
    ack = cap.dhcp(ACK)
    tests = []

    t = TestCase("TC-01", "Отримання IP-адреси за DHCP (DORA)")
    t.check(not srv.failed, "DHCP-сервер запустився" + (f" (помилка: {srv.error()})" if srv.failed else ""))
    xid = cap.dhcp(DISCOVER)[0]["dhcp.id"] if cap.dhcp(DISCOVER) else None
    seq = [m for m in (DISCOVER, OFFER, REQUEST, ACK) if any(p["dhcp.id"] == xid for p in cap.dhcp(m))]
    t.check(len(seq) == 4, f"обмін Discover/Offer/Request/ACK з одним xid ({len(seq)} з 4 типів)")
    t.check(got.returncode == 0 and ip, f"dhclient отримав адресу: {st['iface'] or 'немає'}")
    t.check(ip and POOL[0] <= ip <= POOL[1], f"адреса з діапазону {POOL[0]}-{POOL[1]}")
    tests.append(t)
    lease_ok = got.returncode == 0 and ip is not None

    t = TestCase("TC-02", "Мережеві параметри клієнта")
    t.blocked = not lease_ok
    if lease_ok:
        t.check(st["iface"].network.prefixlen == PREFIX, f"маска /{st['iface'].network.prefixlen} (очікується /{PREFIX})")
        t.check(st["gw"] == ROUTER, f"шлюз за замовчуванням: {st['gw']} (очікується {ROUTER})")
        t.check(f"search {DOMAIN}" in st["resolv"] and "nameserver" in st["resolv"],
                "resolv.conf: домен і DNS-сервери з DHCP")
        lt = ack[-1]["dhcp.option.ip_address_lease_time"] if ack else ""
        t.check(lt == LEASE_TIME, f"час оренди в ACK: {lt} с")
    tests.append(t)

    t = TestCase("TC-03", "Запис оренди в dhcpd.leases")
    t.blocked = not lease_ok
    if lease_ok:
        block = lease_block(lease_text, str(ip))
        t.check(block, f"є запис lease {ip}")
        t.check(f"hardware ethernet {mac}" in block, f"MAC клієнта {mac}")
        t.check(binding_state(block) == "active" and f'client-hostname "{CLIENT}"' in block,
                f'binding state active, client-hostname "{CLIENT}"')
    tests.append(t)

    t = TestCase("TC-04", "Доступ до шлюзу і зовнішньої мережі")
    t.blocked = not lease_ok
    if lease_ok:
        t.check(loss_gw == 0, f"ping {ROUTER}: втрати {loss_gw}%")
        t.check(loss_ext == 0, f"ping {EXTERNAL_IP}: втрати {loss_ext}%")
    tests.append(t)

    t = TestCase("TC-05", "Звільнення адреси (DHCPRELEASE)")
    t.blocked = not lease_ok
    if lease_ok:
        t.check(cap.dhcp(RELEASE), "клієнт надіслав DHCPRELEASE")
        state = binding_state(lease_block(released_text, str(ip)))
        t.check(state == "free", f"на сервері binding state {state} (очікується free)")
        t.check(after["iface"] is None, "адресу з інтерфейсу клієнта знято")
    tests.append(t)

    t = TestCase("TC-06", "Єдиний DHCP-сервер у мережі")
    servers = sorted({p["dhcp.option.dhcp_server_id"] for p in cap.dhcp(OFFER)})
    t.blocked = not servers
    if servers:
        t.check(servers == [SERVER_IP], f"OFFER надходять від: {', '.join(servers)}")
        good = sum(1 for w in winners if w != "-" and POOL[0] <= ipaddress.ip_address(w) <= POOL[1])
        t.check(winners and good == len(winners),
                f"повторні отримання адреси ({REPEATS}): {', '.join(winners) or '-'}")
    tests.append(t)
    return title, tests


def main():
    keys = sys.argv[1:] or list(SCENARIOS)
    CAPTURES.mkdir(exist_ok=True)
    was_active = run(["systemctl", "is-active", "isc-dhcp-server"]).stdout.strip() == "active"
    run(["systemctl", "stop", "isc-dhcp-server"])
    summary = []
    try:
        for key in keys:
            title, tests = run_scenario(key)
            print(f"=== {title} ({SCENARIOS[key][1]}) ===")
            for t in tests:
                print(f"[{t.tc_id}] {t.title}: {t.status}")
                for ok, text in t.checks:
                    print(f"    {'+' if ok else '-'} {text}")
            summary.append((key, tests))
            print()
    finally:
        reset_client()
        if was_active:
            run(["systemctl", "start", "isc-dhcp-server"])

    print("Підсумок        " + " ".join(f"{t.tc_id:>7}" for t in summary[0][1]))
    for key, tests in summary:
        print(f"{key:<15} " + " ".join(f"{t.status:>7}" for t in tests))
    ref = dict(summary).get("reference")
    return 0 if ref is None or all(t.status == "PASS" for t in ref) else 1


if __name__ == "__main__":
    sys.exit(main())
