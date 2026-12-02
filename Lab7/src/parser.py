"""Парсер виводу iperf3-клієнта."""
import re

# рядок інтервалу TCP: [  5]   0.00-1.00   sec  11.2 MBytes  94.1 Mbits/sec    0   63.6 KBytes
# (на стороні, що приймає (-R), стовпців Retr і Cwnd немає; підсумки sender/receiver не беруться)
REGEXP = re.compile(
    r"^\[\s*\d+\]\s+(?P<interval>\d+\.\d+-\d+\.\d+)\s+sec\s+"
    r"(?P<transfer>[\d.]+)\s+(?P<t_unit>[KMGT]?)Bytes\s+"
    r"(?P<bitrate>[\d.]+)\s+(?P<b_unit>[KMGT]?)bits/sec"
    r"(?:\s+(?P<retr>\d+)\s+(?P<cwnd>[\d.]+)\s+(?P<c_unit>[KMGT]?)Bytes)?[ \t]*$",
    re.M)
# підсумок UDP на сервері: ... 10.0 Mbits/sec  0.020 ms  0/2590 (0%)  receiver
UDP_SUMMARY = re.compile(
    r"^\[\s*\d+\]\s+(?P<interval>\d+\.\d+-\d+\.\d+)\s+sec\s+(?P<transfer>[\d.]+)\s+(?P<t_unit>[KMGT]?)Bytes\s+"
    r"(?P<bitrate>[\d.]+)\s+(?P<b_unit>[KMGT]?)bits/sec\s+(?P<jitter>[\d.]+)\s+ms\s+"
    r"(?P<lost>\d+)/(?P<total>\d+)\s+\((?P<loss>[\d.e+-]+)%\)\s+receiver",
    re.M)
KEYS = ("Interval", "Transfer", "Bitrate", "Retr", "Cwnd")

# iperf3: байти – двійкові префікси (1 MByte = 1024 KBytes), біти – десяткові (1 Mbit = 1000 Kbit)
BYTES = {"": 1 / 1024 ** 2, "K": 1 / 1024, "M": 1, "G": 1024, "T": 1024 ** 2}
BITS = {"": 1e-6, "K": 1e-3, "M": 1, "G": 1e3, "T": 1e6}


def parser(output):
    """Список інтервалів: Transfer у MBytes, Bitrate у Mbit/s, Cwnd у KBytes (None, якщо стовпця немає)."""
    result = []
    for m in REGEXP.finditer(output):
        sender = m["retr"] is not None
        values = (
            m["interval"],
            round(float(m["transfer"]) * BYTES[m["t_unit"]], 3),
            round(float(m["bitrate"]) * BITS[m["b_unit"]], 3),
            float(m["retr"]) if sender else None,
            round(float(m["cwnd"]) * BYTES[m["c_unit"]] * 1024, 1) if sender else None,
        )
        result.append(dict(zip(KEYS, values)))
    return result


def udp_summary(output):
    """Підсумок UDP-тесту зі звіту сервера або None."""
    m = UDP_SUMMARY.search(output)
    if not m:
        return None
    return {
        "Interval": m["interval"],
        "Transfer": round(float(m["transfer"]) * BYTES[m["t_unit"]], 3),
        "Bitrate": round(float(m["bitrate"]) * BITS[m["b_unit"]], 3),
        "Jitter": float(m["jitter"]),
        "Lost": int(m["lost"]),
        "Total": int(m["total"]),
        "Loss": float(m["loss"]),
    }
