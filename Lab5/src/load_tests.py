#!/usr/bin/env python3
"""Автоматизовані тести навантаження мережі ЛР5 (iperf 2): TC-01..TC-07.
Запуск (стенд network_setup.sh уже піднятий): sudo python3 load_tests.py [fifo] [fq_codel]"""
import re
import subprocess
import sys
import time

from monitor import Monitor

SERVER, LINK = "10.0.0.1", 100.0  # Мбіт/с - швидкість портів комутатора
FRAG_LIMIT_KB = int(open("/proc/sys/net/ipv4/ipfrag_high_thresh").read()) // 1024 + 64


def sh(cmd, timeout=None):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout


def set_queue(mode):
    """Черга портів комутатора: fifo - лише tbf (як у network_setup.sh), fq_codel - справедлива черга."""
    for p in ("p1", "p2", "p3"):
        sh(f"tc -n sw qdisc del dev {p} root")
        sh(f"tc -n sw qdisc add dev {p} root handle 1: tbf rate 100mbit burst 64kb latency 50ms")
        if mode == "fq_codel":
            sh(f"tc -n sw qdisc add dev {p} parent 1:1 fq_codel")


class Server:
    """iperf-сервер на PC1 з поінтервальним CSV (підсумок під перевантаженням може не прийти)."""
    def __init__(self, udp):
        cmd = ["iperf", "-s", "-i", "1", "-y", "C"] + (["-u"] if udp else [])
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        time.sleep(1)

    def stop(self):
        self.p.terminate()
        return [l.split(",") for l in self.p.communicate()[0].splitlines() if l.count(",") >= 8]


def intervals(rows, step=1.0):
    """Лише повні інтервали тривалістю step (без підсумку та неповного хвоста)."""
    out = []
    for r in rows:
        a, b = map(float, r[6].split("-"))
        if abs(b - a - step) < 0.05:
            out.append(r)
    return out


def tcp_run(t):
    srv = Server(udp=False)
    out = sh(f"ip netns exec pc2 iperf -c {SERVER} -y C -i 1 -t {t}", timeout=t + 60)
    srv.stop()
    rows = intervals([l.split(",") for l in out.splitlines() if l.count(",") >= 8])
    return [int(r[8]) / 1e6 for r in rows]


def udp_run(args, t, ping=False, responsive=False):
    """UDP-потік PC2 -> PC1; паралельно - моніторинг PC1, ping з PC3 і перевірка консолі PC1."""
    srv, mon = Server(udp=True), Monitor()
    mon.start()
    pinger = subprocess.Popen(f"ip netns exec pc3 ping -i 0.2 -c {int((t - 4) * 5)} -q 8.8.8.8", shell=True,
                              stdout=subprocess.PIPE, text=True) if ping else None
    cl = subprocess.Popen(f"ip netns exec pc2 iperf -c {SERVER} -u -t {t} {args}", shell=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    lat = []
    while responsive and cl.poll() is None:
        t0 = time.time()
        sh("ls /etc > /dev/null; ip -br addr show eth1 > /dev/null")
        lat.append(time.time() - t0)
        time.sleep(1)
    sent = int(re.search(r"Sent (\d+) datagrams", cl.communicate(timeout=t + 60)[0]).group(1))
    ping_out = pinger.communicate()[0] if pinger else ""
    time.sleep(2)
    all_rows, stat = srv.stop(), mon.stop()
    rows = intervals(all_rows)
    parts = [r for r in all_rows if not (r[6].startswith("0.0-") and float(r[6].split("-")[1]) > 1.05)]
    lost, total = sum(int(r[10]) for r in parts), sum(int(r[11]) for r in parts)
    # iperf рахує втрати лише за пропусками між отриманими датаграмами, тому фактичні - від "Sent N"
    res = {"recv_mbit": sum(int(r[7]) for r in rows) * 8 / 1e6 / max(len(rows), 1),
           "sent": sent, "recv": total - lost, "iperf_loss": f"{lost}/{total}",
           "loss_pct": 100 * lost / total if total else 100.0,
           "real_loss": 100 * (1 - (total - lost) / sent),
           "jitter_ms": max((float(r[9]) for r in parts), default=0.0),
           "cpu_max": max(r[1] for r in stat), "mem_max": max(r[3] for r in stat) - stat[0][3],
           "frag_max": max(r[4] for r in stat), "lat_max": max(lat, default=0.0)}
    if ping:
        m = re.search(r"(\d+)% packet loss", ping_out)
        a = re.search(r"= [\d.]+/([\d.]+)/", ping_out)
        res["ping_loss"] = int(m.group(1)) if m else 100
        res["ping_avg"] = float(a.group(1)) if a else float("nan")
    return res


def tc01():
    bw = tcp_run(10)
    mean = sum(bw) / len(bw)
    return mean >= 0.9 * LINK, f"середня {mean:.1f} Мбіт/с (очік. ≥ {0.9 * LINK:.0f})"


def tc02():
    bw = tcp_run(30)
    fails = sum(1 for x in bw if x < 0.5 * LINK)
    return fails == 0 and min(bw) >= 0.8 * LINK, f"мін. {min(bw):.1f} Мбіт/с, відмов (<50 Мбіт/с): {fails} за {len(bw)} с"


def tc03():
    r = udp_run("", 10)
    return r["loss_pct"] == 0 and r["jitter_ms"] < 1, \
        f"{r['recv_mbit']:.2f} Мбіт/с, втрати {r['loss_pct']:.2f}%, джитер {r['jitter_ms']:.3f} мс"


def tc04(rate="95M"):
    r = udp_run(f"-b {rate}", 10)
    return r["loss_pct"] <= 1, f"-b {rate}: {r['recv_mbit']:.1f} Мбіт/с, втрати {r['loss_pct']:.2f}%"


def tc04r():
    return tc04("95m")  # повтор після DR-02: у iperf 2 суфікс M = 2^20, m = 10^6


def overload(args):
    r = udp_run(args, 20, responsive=True)
    bw = tcp_run(5)
    rec = sum(bw) / len(bw)
    ok = r["lat_max"] <= 1 and r["frag_max"] <= FRAG_LIMIT_KB and rec >= 0.9 * LINK
    return ok, (f"прийнято {r['recv_mbit']:.1f} Мбіт/с, датаграм {r['recv']} з {r['sent']} (втрати {r['real_loss']:.2f}%, "
                f"iperf: {r['iperf_loss']} = {r['loss_pct']:.1f}%), CPU max {r['cpu_max']:.0f}%, "
                f"FRAG max {r['frag_max']} КБ, ΔRAM {r['mem_max']} МБ, консоль ≤ {r['lat_max']:.2f} с, "
                f"TCP після {rec:.1f} Мбіт/с")


def tc05():
    return overload("-b 70G -l 65000")


def tc06():
    return overload("-b 3G -l 1000")


def tc07():
    base = re.search(r"= [\d.]+/([\d.]+)/", sh("ip netns exec pc3 ping -i 0.2 -c 25 -q 8.8.8.8"))
    ok, info = True, [f"ping 8.8.8.8 з PC3 без навантаження: {float(base.group(1)) if base else float('nan'):.1f} мс"]
    for args, name in (("-b 70G -l 65000", "65000 Б"), ("-b 3G -l 1000", "1000 Б")):
        r = udp_run(args, 20, ping=True)
        ok &= r["ping_loss"] <= 5 and r["ping_avg"] <= 100
        info.append(f"під потоком {name}: втрати {r['ping_loss']}%, RTT {r['ping_avg']:.1f} мс")
    return ok, "; ".join(info)


TESTS = [("TC-01", "Пропускна здатність TCP", tc01), ("TC-02", "Стабільність TCP 30 с (MTBF)", tc02),
         ("TC-03", "UDP 1,05 Мбіт/с за замовчуванням", tc03), ("TC-04", "UDP 95 Мбіт/с", tc04),
         ("TC-04R", "UDP 95 Мбіт/с, повтор", tc04r),
         ("TC-05", "UDP-перевантаження, 65000 Б (RAM)", tc05), ("TC-06", "UDP-перевантаження, 1000 Б (CPU)", tc06),
         ("TC-07", "Інтернет на PC3 під час перевантаження", tc07)]

if __name__ == "__main__":
    sh("pkill -x iperf")
    modes, matrix = sys.argv[1:] or ["fifo"], {}
    for mode in modes:
        set_queue(mode)
        print(f"\n=== Черга портів комутатора: {mode} ===")
        for tid, name, fn in TESTS:
            ok, info = fn()
            matrix.setdefault(tid, []).append("PASS" if ok else "FAIL")
            print(f"{tid} {'PASS' if ok else 'FAIL'}  {name}: {info}", flush=True)
    set_queue("fifo")
    if len(modes) > 1:
        print("\nМатриця:    " + "  ".join(f"{m:<8}" for m in modes))
        for tid, res in matrix.items():
            print(f"{tid:<12}" + "  ".join(f"{x:<8}" for x in res))
