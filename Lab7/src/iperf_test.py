import parser


class TestSuite:

    def test_iperf3_client_connection(self, client, limits):
        """TC-01: TCP-тест без помилок, у кожному інтервалі Transfer і Bitrate вищі за пороги."""
        stdout, error, error_serv = client
        print("    > Received from fixture client is: {}".format(stdout))
        assert not error_serv
        assert not error
        intervals = parser.parser(stdout)
        assert intervals, "у виводі iperf3 немає жодного інтервалу"
        for value in intervals:
            assert value["Transfer"] > limits["transfer"] and value["Bitrate"] > limits["bitrate"], value

    def test_iperf3_udp_loss(self, udp_client, limits):
        """TC-02: UDP-потік без помилок, втрати датаграм не перевищують допустимі."""
        stdout, error, error_serv = udp_client
        print("    > Received from fixture udp_client is: {}".format(stdout))
        assert not error_serv
        assert not error
        summary = parser.udp_summary(stdout)
        assert summary is not None, "немає звіту сервера (receiver)"
        assert summary["Loss"] <= limits["loss"], summary
