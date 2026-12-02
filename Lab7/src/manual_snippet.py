"""Фрагмент коду з методичних вказівок (ЛР8, ч. 1, п. 6.2.1) дослівно; додано лише імпорти."""
from iperf_client import client
import manual_template as parser

server_ip = '10.0.0.2'

result, error = client(server_ip)
result_list = parser.parser(result)

if error:
    print(error)
else:
    for value in result_dict:
        if value['Transfer'] > 2 and value['Bitrate'] > 20:
            print(value)
