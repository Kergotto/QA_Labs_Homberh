"""Парсер і перевірка за шаблоном методичних вказівок (ЛР8, ч. 2, parser.py та iperf_test.py).
REGEXP і KEYS – дослівно; значення – числа без одиниць, як у прикладі шаблону
{'Interval': '1.00-2.00', 'Transfer': 3.91, 'Bitrate': 32.8, 'Retr': 0.0, 'Cwnd': 320.0}.
Запуск: python3 manual_template.py <файл з виводом iperf3-клієнта>
"""
import re
import sys

REGEXP = '\[\s*[0-9]*\]\s*[0-9\.-]*\s*(sec)\s*[0-9\.]*\s*[A-Z]?(Bytes)\s*[0-9\.]*\s*[A-Z]?(bits/sec)\s*[0-9]*\s*[0-9\.]*\s*[A-Z]?(Bytes)'
KEYS = ('Interval', 'Transfer', 'Bitrate', 'Retr', 'Cwnd')


def parser(output):
    result = []
    for m in re.finditer(REGEXP, output):
        nums = re.findall(r'[0-9.]+-[0-9.]+|[0-9.]+', m.group(0))[1:]  # без ID потоку
        result.append(dict(zip(KEYS, [nums[0]] + [float(x) for x in nums[1:]])))
    return result


if __name__ == '__main__':
    out = open(sys.argv[1]).read()
    print('re.findall(REGEXP):', re.findall(REGEXP, out)[:1])
    intervals = parser(out)
    print('інтервалів:', len(intervals))
    verdict = 'PASS'
    for value in intervals:
        print(value)
        if not (value['Transfer'] > 2 and value['Bitrate'] > 20):
            verdict = 'FAIL'
    print('вердикт шаблону (Transfer > 2 і Bitrate > 20):', verdict)
