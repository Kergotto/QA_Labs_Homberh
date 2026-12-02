"""Фікстури pytest: iperf3-сервер на SRV (SSH, paramiko) та iperf3-клієнт на PC1 (subprocess)."""
import os
import subprocess
from pathlib import Path

import paramiko
import pytest

RESULTS = Path(__file__).resolve().parent.parent / "results"


def pytest_addoption(parser):
    g = parser.getgroup("iperf")
    g.addoption("--server-ip", default="10.0.0.2")
    g.addoption("--username", default=os.environ.get("USER", ""))
    g.addoption("--password", default=None, help="пароль SSH, якщо вхід не за ключем")
    g.addoption("--key", default="~/.ssh/lab7_ed25519")
    g.addoption("--duration", type=int, default=3, help="тривалість тесту iperf3, с")
    g.addoption("--min-transfer", type=float, default=2.0, help="мінімум Transfer за інтервал, МБайт")
    g.addoption("--min-bitrate", type=float, default=20.0, help="мінімум Bitrate за інтервал, Мбіт/с")
    g.addoption("--udp-rate", default="10M", help="швидкість UDP-потоку")
    g.addoption("--max-loss", type=float, default=1.0, help="допустимі втрати UDP, %")
    g.addoption("--reverse", action="store_true", help="TCP у зворотному напрямку (-R): передає сервер")
    g.addoption("--tag", default="last", help="підкаталог results/ для збереження виводу")


@pytest.fixture(scope="function")
def server(request):
    """SSH на SRV і запуск iperf3-сервера. Повертає помилку сервера ('' – помилки немає)."""
    opt = request.config.getoption
    key = os.path.expanduser(opt("--key"))
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(opt("--server-ip"), username=opt("--username"), password=opt("--password"),
                key_filename=None if opt("--password") or not os.path.exists(key) else key,
                timeout=5, allow_agent=False, look_for_keys=False)
    # -1: сервер обслуговує один тест і завершується; $$ – PID для очищення;
    # --forceflush: без термінала вивід буферизується і рядок "Server listening" не надходить
    _, stdout, stderr = ssh.exec_command("echo $$; exec iperf3 -s -1 --forceflush")
    stdout.channel.settimeout(5)
    pid = stdout.readline().strip()
    log, error = "", ""
    try:
        while "Server listening" not in log:
            line = stdout.readline()
            if not line:
                error = stderr.read().decode()
                break
            log += line
    except TimeoutError:
        error = "iperf3-сервер не відповів за 5 с\n"

    yield error

    ssh.exec_command(f"kill {pid} 2>/dev/null")
    try:
        log += stdout.read().decode()
    except TimeoutError:
        pass
    ssh.close()
    _save(request, "server", log + error)


def _save(request, side, text):
    d = RESULTS / request.config.getoption("--tag")
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{request.node.name}_{side}.txt").write_text(text)


def _iperf_client(request, *options):
    opt = request.config.getoption
    duration = opt("--duration")
    cmd = ["iperf3", "-c", opt("--server-ip"), "-t", str(duration), "-i", "1", *options]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 15)
        out, err = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        out, err = e.stdout or "", "timeout: iperf3-клієнт не завершився\n"
    _save(request, "client", f"$ {' '.join(cmd)}\n{out}{err}")
    return out, err


@pytest.fixture(scope="function")
def client(server, request):
    """TCP-тест. Повертає (вивід клієнта, помилка клієнта, помилка сервера)."""
    out, err = _iperf_client(request, *(["-R"] if request.config.getoption("--reverse") else []))
    return out, err, server


@pytest.fixture(scope="function")
def udp_client(server, request):
    """UDP-тест із заданою швидкістю."""
    out, err = _iperf_client(request, "-u", "-b", request.config.getoption("--udp-rate"))
    return out, err, server


@pytest.fixture(scope="session")
def limits(request):
    opt = request.config.getoption
    return {"transfer": opt("--min-transfer"), "bitrate": opt("--min-bitrate"), "loss": opt("--max-loss")}
