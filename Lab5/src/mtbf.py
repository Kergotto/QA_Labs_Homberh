#!/usr/bin/env python3
"""Аналіз тривалого TCP-тесту (вивід iperf -i N): середня швидкість, відмови, MTBF.
Відмова - інтервал зі швидкістю нижче порогу (за замовчуванням 50% від 100 Мбіт/с) або розрив з'єднання.
Запуск: python3 mtbf.py tcp_mtbf_1h.txt [поріг_Мбіт/с]"""
import re
import sys

UNITS = {"Kbits/sec": 1e-3, "Mbits/sec": 1.0, "Gbits/sec": 1e3, "bits/sec": 1e-6}
path = sys.argv[1]
limit = float(sys.argv[2]) if len(sys.argv) > 2 else 50.0

rows = []
for line in open(path):
    m = re.search(r"\]\s+([\d.]+)-([\d.]+) sec\s+[\d.]+ \w*Bytes\s+([\d.]+) (\w*bits/sec)", line)
    if m:
        t0, t1, v, u = float(m[1]), float(m[2]), float(m[3]), m[4]
        rows.append((t0, t1, v * UNITS[u]))
step = rows[0][1] - rows[0][0]
data = [r for r in rows if abs(r[1] - r[0] - step) < 0.01]  # без підсумку і неповного хвоста
total = data[-1][1]
fails = [r for r in data if r[2] < limit]
bw = [r[2] for r in data]

print(f"Файл: {path}, інтервалів: {len(data)} по {step:g} с, тривалість {total / 60:.1f} хв")
print(f"Швидкість: середня {sum(bw) / len(bw):.1f}, мін. {min(bw):.1f}, макс. {max(bw):.1f} Мбіт/с")
print(f"Поріг відмови: < {limit:g} Мбіт/с; відмов: {len(fails)}")
for r in fails:
    print(f"  відмова {r[0]:g}-{r[1]:g} с: {r[2]:.1f} Мбіт/с")
if fails:
    print(f"MTBF = {total:g} с / {len(fails)} = {total / len(fails) / 60:.1f} хв")
else:
    print(f"MTBF > {total / 60:.0f} хв (жодної відмови за час тесту, оцінка знизу)")
