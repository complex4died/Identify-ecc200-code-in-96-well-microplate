#!/usr/bin/env python3
"""Start/inspect/stop the project's background Gunicorn service using stdlib only."""
import argparse
from contextlib import contextmanager
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
INSTANCE = ROOT / 'instance'
PID_FILE = INSTANCE / 'web.pid'
APP = 'web_demo.app:app'
LOCAL = '127.0.0.1'
LAN_RANGES = tuple(ipaddress.ip_network(net) for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def command(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=10)
    return result.stdout.strip() if result.returncode == 0 else ''


def local_ip():
    """Find the Mac's active LAN address without contacting an Internet service."""
    interfaces = []
    if sys.platform == 'darwin':
        route = command(['/sbin/route', '-n', 'get', 'default'])
        match = re.search(r'interface:\s*(\S+)', route)
        if match and match.group(1).startswith('en'):
            interfaces.append(match.group(1))
        for interface in dict.fromkeys(interfaces + ['en0', 'en1']):
            value = command(['/usr/sbin/ipconfig', 'getifaddr', interface])
            try:
                ip = ipaddress.IPv4Address(value)
                if any(ip in net for net in LAN_RANGES):
                    return str(ip)
            except ipaddress.AddressValueError:
                pass
    return None


def lsof(pid, *args):
    executable = shutil.which('lsof') or '/usr/sbin/lsof'
    return command([executable, '-nP', '-a', '-p', str(pid), *args])


def service_pid():
    """Refuse to signal a stale PID belonging to an unrelated process."""
    try:
        pid = int(PID_FILE.read_text().strip())
        if not 1 < pid <= 2**31-1:
            raise ValueError
    except FileNotFoundError:
        return None
    except ValueError:
        raise RuntimeError(f'PID 文件内容异常，请检查：{PID_FILE}')
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError as exc:
        raise RuntimeError(f'无权核实 PID {pid}，未对该进程执行操作。') from exc
    args = command(['/bin/ps', '-ww', '-p', str(pid), '-o', 'command='])
    cwd = [line[1:] for line in lsof(pid, '-d', 'cwd', '-Fn').splitlines() if line.startswith('n')]
    if ((' -m gunicorn ' not in args and 'gunicorn: master' not in args) or APP not in args
            or not cwd or Path(cwd[0]).resolve() != ROOT):
        if not PID_FILE.exists():
            return None  # Gunicorn finished exiting while we checked the PID.
        raise RuntimeError(f'PID {pid} 不属于本项目的 Gunicorn，未停止或覆盖该进程。请检查 {PID_FILE}。')
    return pid


def addresses(pid):
    found = []
    for line in lsof(pid, '-iTCP', '-sTCP:LISTEN', '-Fn').splitlines():
        if line.startswith('n'):
            found.append(line[1:])
    return found


def ready(port):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://{LOCAL}:{port}/api/health', timeout=1) as response:
            data = json.load(response)
            return response.status == 200 and data == {'service': 'MatrixMap', 'status': 'ok'}
    except (OSError, ValueError):
        return False


def show_status(pid, open_browser=False):
    listeners = addresses(pid)
    print(f'MatrixMap 正在后台运行（PID {pid}），可以关闭终端。')
    for address in listeners:
        label = '本机' if address.startswith(LOCAL + ':') else '局域网'
        print(f'{label}访问  http://{address}/')
    print(f'日志  {INSTANCE / "error.log"}')
    if open_browser:
        local = next((a for a in listeners if a.startswith(LOCAL + ':')), None)
        if local:
            webbrowser.open(f'http://{local}/')


def worker_env(host):
    # The launcher can run under macOS Python without activating Conda.
    env = os.environ.copy()
    env.pop('GUNICORN_CMD_ARGS', None)
    env['MATRIXMAP_LAN_IP'] = host or ''
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    deps = ROOT / 'web_demo/.deps'
    if deps.is_dir():
        env['PYTHONPATH'] = str(deps)
    return env


def worker_python(env):
    home = Path.home()
    candidates = [
        ROOT / '.venv/bin/python', ROOT / 'web_demo/.venv/bin/python',
        Path('/opt/homebrew/Caskroom/miniconda/base/envs/ecc200/bin/python'),
        home / 'miniconda3/envs/ecc200/bin/python', home / 'anaconda3/envs/ecc200/bin/python',
        Path(sys.executable),
    ]
    failures = []
    for python in dict.fromkeys(candidates):
        if not python.is_file():
            continue
        check = subprocess.run(
            [str(python), '-B', '-c', 'import gunicorn, packaging; from web_demo.app import app'],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=25)
        if check.returncode == 0:
            return str(python)
        failures.append(f"{python}  {(check.stderr.strip() or '导入失败').splitlines()[-1]}")
    raise RuntimeError('请在项目环境执行 python -m pip install -r web_demo/requirements.txt\n'
                       + '\n'.join(failures))


def start(host, port, open_browser=False):
    pid = service_pid()
    if pid:
        print('服务已启动，无需重复运行。')
        show_status(pid, open_browser)
        return
    if not (ROOT / 'web_demo/dist/index.html').is_file():
        raise RuntimeError('缺少前端资源，请先在 web_demo 目录运行 npm ci 和 npm run build。')
    lan = host or local_ip()
    hosts = [LOCAL] + ([lan] if lan and lan != LOCAL else [])
    for address in hosts:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((address, port))
                probe.listen(1)
        except OSError as exc:
            raise RuntimeError(f'无法监听 {address}:{port}，地址不可用或端口已被占用。未停止其他程序。') from exc
    env = worker_env(lan)
    python = worker_python(env)
    if PID_FILE.exists():
        PID_FILE.unlink()  # Verified dead process, never an unrelated live PID.
    args = [python, '-B', '-m', 'gunicorn', '-c', str(ROOT / 'gunicorn.conf.py')]
    for address in hosts:
        args.extend(['--bind', f'{address}:{port}'])
    args.extend(['--daemon', '--pid', str(PID_FILE), '--access-logfile', str(INSTANCE / 'access.log'),
                 '--error-logfile', str(INSTANCE / 'error.log'), APP])
    result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise RuntimeError(f'启动失败：{result.stderr.strip()}\n请查看 {INSTANCE / "error.log"}')
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        pid = service_pid()
        if pid and ready(port):
            print('启动成功。')
            show_status(pid, open_browser)
            if not lan:
                print('未检测到内网地址，当前仅本机可访问。可使用 --host 指定 Mac 的内网 IPv4。')
            return
        time.sleep(.25)
    raise RuntimeError(f'服务未在 20 秒内就绪，请检查 {INSTANCE / "error.log"}，再运行 python run_web.py status。')


def stop():
    pid = service_pid()
    if not pid:
        print('服务未运行。')
        return
    print(f'正在停止服务（PID {pid}），等待当前识别任务结束…', flush=True)
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        print('服务已停止。')
        return
    deadline = time.monotonic() + 160  # Gunicorn's graceful timeout is 150s.
    while time.monotonic() < deadline:
        if service_pid() != pid:
            print('服务已停止。')
            return
        time.sleep(.25)
    raise RuntimeError('服务仍在退出中，未强制终止。请稍后运行 python run_web.py status。')


@contextmanager
def operation_lock():
    import fcntl
    INSTANCE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (INSTANCE / 'run_web.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('已有启动或停止操作正在执行，请稍后再试。')
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def ipv4(value):
    try:
        ip = ipaddress.IPv4Address(value)
        if str(ip) != LOCAL and not any(ip in net for net in LAN_RANGES):
            raise argparse.ArgumentTypeError('请选择本机内网 IPv4 或 127.0.0.1。')
        return str(ip)
    except ipaddress.AddressValueError:
        raise argparse.ArgumentTypeError('请填写有效的 IPv4 地址。')


def port_number(value):
    try:
        port = int(value)
        if 1 <= port <= 65535:
            return port
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('端口必须为 1–65535。')


def main():
    parser = argparse.ArgumentParser(
        description='在 Mac 上后台运行 MatrixMap，无需手动激活环境或启动 Vue。',
        formatter_class=argparse.RawTextHelpFormatter,
        epilog='示例：\n'
               '  python run_web.py          后台启动（等同于 start）\n'
               '  python run_web.py status   查看当前服务状态\n'
               '  python run_web.py stop     停止当前服务\n'
               '  python run_web.py restart  停止后重新启动\n\n'
               '启动后可以关闭终端，Mac 重启后需再次启动。\n'
               '      --host 和 --port 仅用于启动/重启，不保存为下次默认配置。')
    parser.add_argument(
        'action', nargs='?', default='start', choices=['start', 'status', 'stop', 'restart'],
        help='start    后台启动，已运行时提示，不重复启动（默认操作）\n'
             'status   查看是否运行、进程 PID、访问地址和日志位置\n'
             'stop     停止服务，等待当前识别任务结束\n'
             'restart  先停止再启动，默认重新检测内网 IP，使用 8765 端口')
    parser.add_argument('--host', type=ipv4, help='默认自动检测内网 IPv4，指定 127.0.0.1 时仅本机可用')
    parser.add_argument('--port', type=port_number, default=8765, help='启动端口，默认 8765')
    parser.add_argument('--open', action='store_true', help='启动后打开本机浏览器')
    args = parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('此后台启动器用于 macOS。其他系统可用 python web_demo/app.py --open 在本机运行。')
    try:
        with operation_lock():
            if args.action == 'status':
                pid = service_pid()
                show_status(pid) if pid else print('服务未运行。')
            elif args.action == 'stop':
                stop()
            else:
                if args.action == 'restart':
                    stop()
                start(args.host, args.port, args.open)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'错误：{exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
