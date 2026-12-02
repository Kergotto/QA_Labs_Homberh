#!/usr/bin/env python3
"""Автоматизовані тест-кейси протоколу ARP. Запуск: sudo python3 arp_tests.py"""
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

PC1, PC2 = "pc1", "pc2"
IP1, IP2 = "192.168.0.18", "192.168.0.52"
IP_ABSENT = "192.168.0.99"
NEW_MAC = "02:00:00:00:52:52"
FAKE_MAC = "02:00:00:00:00:99"
BROADCAST = "ff:ff:ff:ff:ff:ff"
CAPTURES = Path(__file__).resolve().parent.parent / "captures"
FIELDS = ["frame.number", "eth.src", "eth.dst", "arp.opcode", "arp.src.proto_ipv4",
          "arp.src.hw_mac", "arp.dst.proto_ipv4", "icmp.type"]


def sh(ns, cmd):
    return subprocess.run(["ip", "netns", "exec", ns, "sh", "-c", cmd],
                          capture_output=True, text=True)


def mac_of(ns):
    return sh(ns, "cat /sys/class/net/eth0/address").stdout.strip()


def neigh(ns, ip):
    words = sh(ns, f"ip neigh show {ip} dev eth0").stdout.split()
    mac = words[words.index("lladdr") + 1] if "lladdr" in words else None
    return mac, (words[-1] if words else "NONE")


def ping(ns, ip, count=3):
    out = sh(ns, f"ping -c {count} -W 1 -i 0.3 {ip}").stdout
    m = re.search(r"(\d+)% packet loss", out)
    return int(m.group(1)) if m else 100


def flush():
    for ns in (PC1, PC2):
        sh(ns, "ip neigh flush dev eth0")


class Capture:
    """tshark на інтерфейсі eth0 комп'ютера PC1"""

    def __init__(self, name):
        self.tmp = Path(f"/tmp/{name}.pcapng")
        self.dst = CAPTURES / self.tmp.name
        self.packets = []

    def __enter__(self):
        self.tmp.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            ["ip", "netns", "exec", PC1, "tshark", "-q", "-i", "eth0", "-f", "arp or icmp",
             "-w", str(self.tmp)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        return self

    def __exit__(self, *exc):
        time.sleep(0.5)
        self.proc.terminate()
        self.proc.wait()
        shutil.copy(self.tmp, self.dst)
        cmd = ["tshark", "-r", str(self.tmp), "-T", "fields", "-E", "separator=,"]
        for f in FIELDS:
            cmd += ["-e", f]
        lines = subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()
        self.packets = [dict(zip(FIELDS, ln.split(","))) for ln in lines]

    def arp(self, opcode, where=None):
        res = [p for p in self.packets if p["arp.opcode"] == str(opcode)]
        return [p for p in res if all(p[k] == v for k, v in (where or {}).items())]

    def icmp_requests(self):
        return [p for p in self.packets if p["icmp.type"] == "8"]


class TestCase:
    def __init__(self, tc_id, title):
        self.tc_id, self.title, self.checks = tc_id, title, []

    def check(self, ok, text):
        self.checks.append((bool(ok), text))

    @property
    def passed(self):
        return all(ok for ok, _ in self.checks)


def tc01():
    t = TestCase("TC-01", "Отримання MAC-адреси за відомою IP-адресою (варіант 0)")
    flush()
    t.check(neigh(PC1, IP2)[1] == "NONE", "ARP-таблиця PC1 порожня перед тестом")
    with Capture("tc01_mac_by_ip") as cap:
        lost = ping(PC1, IP2)
    req = cap.arp(1, {"eth.dst": BROADCAST, "arp.dst.proto_ipv4": IP2})
    rep = cap.arp(2, {"arp.src.proto_ipv4": IP2})
    mac2 = mac_of(PC2)
    t.check(req, f"PC1 надіслав широкомовний ARP-запит 'Who has {IP2}?'")
    t.check(rep and rep[0]["arp.src.hw_mac"] == mac2, f"ARP-відповідь містить MAC PC2 ({mac2})")
    t.check(neigh(PC1, IP2)[0] == mac2, f"у таблиці PC1: {IP2} -> {neigh(PC1, IP2)[0]}")
    t.check(lost == 0, f"ping PC1 -> PC2: втрати {lost}%")
    return t


def tc02():
    t = TestCase("TC-02", "Оновлення ARP-таблиці при отриманні ARP-reply (варіант 1)")
    flush()
    ping(PC1, IP2, 1)
    old_mac = mac_of(PC2)
    t.check(neigh(PC1, IP2)[0] == old_mac, f"до тесту в таблиці PC1 стара MAC {old_mac}")
    sh(PC2, f"ip link set dev eth0 address {NEW_MAC}")
    time.sleep(1.5)
    with Capture("tc02_arp_reply_update") as cap:
        sh(PC2, f"arping -A -c 2 -I eth0 {IP2}")
    rep = cap.arp(2, {"arp.src.proto_ipv4": IP2, "arp.src.hw_mac": NEW_MAC})
    new_entry = neigh(PC1, IP2)
    t.check(rep, f"PC1 отримав ARP-reply '{IP2} is at {NEW_MAC}'")
    t.check(new_entry[0] == NEW_MAC, f"запис оновився: {IP2} -> {new_entry[0]} ({new_entry[1]})")
    t.check(ping(PC1, IP2) == 0, "після оновлення ping працює без втрат")
    sh(PC2, f"ip link set dev eth0 address {old_mac}")
    flush()
    return t


def tc03():
    t = TestCase("TC-03", "Статичний запис у ARP-таблиці (варіант 2)")
    flush()
    mac2 = mac_of(PC2)
    sh(PC1, f"arp -s {IP2} {mac2}")
    t.check(neigh(PC1, IP2) == (mac2, "PERMANENT"), f"статичний запис {IP2} -> {mac2} (PERMANENT)")
    with Capture("tc03_static_entry") as cap:
        lost = ping(PC1, IP2)
    asked = cap.arp(1, {"eth.src": mac_of(PC1), "arp.dst.proto_ipv4": IP2})
    t.check(not asked, "PC1 не надсилав ARP-запитів про PC2")
    t.check(all(p["eth.dst"] == mac2 for p in cap.icmp_requests()) and cap.icmp_requests(),
            f"ICMP-запити адресовано на {mac2}")
    t.check(lost == 0, f"ping PC1 -> PC2: втрати {lost}%")
    t.check(neigh(PC1, IP2)[1] == "PERMANENT", "запис лишився PERMANENT після обміну")
    sh(PC1, f"arp -d {IP2}")
    return t


def tc04():
    t = TestCase("TC-04", "ARP-запит до неіснуючого вузла (власний)")
    flush()
    with Capture("tc04_absent_host") as cap:
        lost = ping(PC1, IP_ABSENT)
    req = cap.arp(1, {"eth.dst": BROADCAST, "arp.dst.proto_ipv4": IP_ABSENT})
    t.check(len(req) >= 2, f"PC1 повторював ARP-запит 'Who has {IP_ABSENT}?' ({len(req)} шт.)")
    t.check(not cap.arp(2, {"arp.src.proto_ipv4": IP_ABSENT}), "ARP-відповіді немає")
    t.check(lost == 100, f"ping до {IP_ABSENT}: втрати {lost}%")
    state = neigh(PC1, IP_ABSENT)[1]
    t.check(state in ("INCOMPLETE", "FAILED"), f"стан запису: {state}")
    return t


def tc05():
    t = TestCase("TC-05", "Хибний статичний запис і відновлення (власний)")
    flush()
    sh(PC1, f"arp -s {IP2} {FAKE_MAC}")
    with Capture("tc05_wrong_static_mac") as cap:
        lost = ping(PC1, IP2)
    reqs = cap.icmp_requests()
    t.check(reqs and all(p["eth.dst"] == FAKE_MAC for p in reqs), f"кадри йдуть на хибну MAC {FAKE_MAC}")
    t.check(not cap.arp(1, {"eth.src": mac_of(PC1), "arp.dst.proto_ipv4": IP2}), "ARP-запитів від PC1 немає")
    t.check(lost == 100, f"зв'язку немає: втрати {lost}%")
    sh(PC1, f"arp -d {IP2}")
    lost = ping(PC1, IP2)
    t.check(lost == 0 and neigh(PC1, IP2)[0] == mac_of(PC2), "після arp -d зв'язок відновився")
    return t


def main():
    CAPTURES.mkdir(exist_ok=True)
    print(f"PC1 {IP1} {mac_of(PC1)}   PC2 {IP2} {mac_of(PC2)}\n")
    results = []
    for test in (tc01, tc02, tc03, tc04, tc05):
        t = test()
        results.append(t)
        print(f"[{t.tc_id}] {t.title}: {'PASS' if t.passed else 'FAIL'}")
        for ok, text in t.checks:
            print(f"    {'+' if ok else '-'} {text}")
    flush()
    passed = sum(t.passed for t in results)
    print(f"\nПройдено {passed} з {len(results)} тест-кейсів")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
