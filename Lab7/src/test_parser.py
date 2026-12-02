"""Модульні тести парсера на рядках, отриманих зі стенду."""
import parser

TCP_100M = """\
[ ID] Interval           Transfer     Bitrate         Retr  Cwnd
[  5]   0.00-1.00   sec  12.9 MBytes   108 Mbits/sec    0    286 KBytes
[  5]   1.00-2.00   sec  11.2 MBytes  94.4 Mbits/sec    0    286 KBytes
- - - - - - - - - - - - - - - - - - - - - - - - -
[ ID] Interval           Transfer     Bitrate         Retr
[  5]   0.00-2.00   sec  24.1 MBytes   101 Mbits/sec    0             sender
[  5]   0.00-2.01   sec  23.4 MBytes  97.5 Mbits/sec                  receiver
"""
TCP_UNLIMITED = "[  5]   0.00-1.00   sec   913 MBytes  7.64 Gbits/sec    0    701 KBytes       \n"
TCP_1M = "[  5]   0.00-1.00   sec   384 KBytes  3.14 Mbits/sec    0   36.8 KBytes       \n"
TCP_REVERSE = "[  5]   0.00-1.02   sec  11.6 MBytes  96.1 Mbits/sec                  \n"
UDP = """\
[  5]   0.00-1.00   sec  1.19 MBytes  10.0 Mbits/sec  863
[ ID] Interval           Transfer     Bitrate         Jitter    Lost/Total Datagrams
[  5]   0.00-3.00   sec  3.58 MBytes  10.0 Mbits/sec  0.000 ms  0/2590 (0%)  sender
[  5]   0.00-3.00   sec  3.58 MBytes  10.0 Mbits/sec  0.013 ms  0/2590 (0%)  receiver
"""
REFUSED = ("iperf3: error - unable to connect to server - server may have stopped running or use "
           "a different port, firewall issue, etc.: Connection refused\n")


def test_intervals_without_summary():
    assert parser.parser(TCP_100M) == [
        {"Interval": "0.00-1.00", "Transfer": 12.9, "Bitrate": 108.0, "Retr": 0.0, "Cwnd": 286.0},
        {"Interval": "1.00-2.00", "Transfer": 11.2, "Bitrate": 94.4, "Retr": 0.0, "Cwnd": 286.0},
    ]


def test_gbits_converted_to_mbits():
    value = parser.parser(TCP_UNLIMITED)[0]
    assert value["Bitrate"] == 7640.0 and value["Transfer"] == 913.0


def test_kbytes_converted_to_mbytes():
    value = parser.parser(TCP_1M)[0]
    assert value["Transfer"] == 0.375 and value["Cwnd"] == 36.8


def test_receiver_side_without_retr_cwnd():
    value = parser.parser(TCP_REVERSE)[0]
    assert value["Bitrate"] == 96.1 and value["Retr"] is None


def test_udp_summary():
    assert parser.parser(UDP) == []
    s = parser.udp_summary(UDP)
    assert (s["Lost"], s["Total"], s["Loss"], s["Jitter"]) == (0, 2590, 0.0, 0.013)


def test_error_output_gives_nothing():
    assert parser.parser(REFUSED) == [] and parser.udp_summary(REFUSED) is None
