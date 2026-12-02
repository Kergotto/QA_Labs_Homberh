"""Частина 1: підключення iperf3-клієнта до сервера через subprocess і розбір результату.
Сервер піднімається вручну: iperf3 -s
Запуск: python3 iperf_client.py [IP сервера] [тривалість, с]
"""
import subprocess
import sys

import parser

server_ip = "10.0.0.2"


def client(server_ip, duration=3, *options):
    """Запускає iperf3-клієнт і повертає (вивід, помилка)."""
    cmd = ["iperf3", "-c", server_ip, "-t", str(duration), "-i", "1", *options]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = proc.communicate(timeout=duration + 15)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        err += "timeout: iperf3 не завершився\n"
    return out, err


if __name__ == "__main__":
    ip = sys.argv[1] if len(sys.argv) > 1 else server_ip
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    result, error = client(ip, duration)
    if error:
        print(error, end="")
        sys.exit(1)
    result_list = parser.parser(result)
    print(f"Інтервалів у виводі: {len(result_list)}")
    for value in result_list:
        if value["Transfer"] > 2 and value["Bitrate"] > 20:
            print(value)
