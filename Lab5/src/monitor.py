#!/usr/bin/env python3
"""Моніторинг PC1 під час навантаження: CPU, RAM, пам'ять збирання IP-фрагментів, помилки UDP.
Окремий запуск: sudo python3 monitor.py файл.csv  (зупинка Ctrl+C)."""
import sys
import threading
import time


def cpu_times():
    with open("/proc/stat") as f:
        v = list(map(int, f.readline().split()[1:]))
    return sum(v), v[3] + v[4], v[6]  # усього, простій, softirq


def mem_used_mb():
    d = {}
    for line in open("/proc/meminfo"):
        k, val = line.split(":")
        d[k] = int(val.split()[0])
    return (d["MemTotal"] - d["MemAvailable"]) // 1024


def frag_kb():
    for line in open("/proc/net/sockstat"):
        if line.startswith("FRAG:"):
            return int(line.split()[4]) // 1024
    return 0


def snmp():
    rows = open("/proc/net/snmp").read().splitlines()
    out = {}
    for head, vals in zip(rows[::2], rows[1::2]):
        proto = head.split(":")[0]
        out.update({f"{proto}.{k}": int(v) for k, v in zip(head.split()[1:], vals.split()[1:])})
    return out


class Monitor(threading.Thread):
    HEADER = "t_s,cpu_pct,softirq_pct,mem_mb,frag_kb,reasm_fails,udp_rcvbuf_err"

    def __init__(self, path=None, echo=False):
        super().__init__(daemon=True)
        self.path, self.echo, self.rows = path, echo, []
        self._stop_ev = threading.Event()

    def run(self):
        t0, prev, s0 = time.time(), cpu_times(), snmp()
        out = open(self.path, "w") if self.path else None
        if out:
            print(self.HEADER, file=out, flush=True)
        if self.echo:
            print(f"{'t,с':>5} {'CPU,%':>6} {'softirq':>7} {'RAM,МБ':>7} {'FRAG,КБ':>8} {'ReasmFails':>10} {'UDPbufErr':>9}")
        while not self._stop_ev.wait(1.0):
            cur, s = cpu_times(), snmp()
            dt = (cur[0] - prev[0]) or 1
            row = (round(time.time() - t0), round(100 * (1 - (cur[1] - prev[1]) / dt), 1),
                   round(100 * (cur[2] - prev[2]) / dt, 1), mem_used_mb(), frag_kb(),
                   s["Ip.ReasmFails"] - s0["Ip.ReasmFails"], s["Udp.RcvbufErrors"] - s0["Udp.RcvbufErrors"])
            prev = cur
            self.rows.append(row)
            if out:
                print(",".join(map(str, row)), file=out, flush=True)
            if self.echo:
                print(f"{row[0]:>5} {row[1]:>6} {row[2]:>7} {row[3]:>7} {row[4]:>8} {row[5]:>10} {row[6]:>9}", flush=True)

    def stop(self):
        self._stop_ev.set()
        self.join()
        return self.rows


if __name__ == "__main__":
    m = Monitor(sys.argv[1] if len(sys.argv) > 1 else None, echo=True)
    m.start()
    try:
        while m.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        m.stop()
