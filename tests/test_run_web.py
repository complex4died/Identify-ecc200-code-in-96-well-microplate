"""The MatrixMap launcher should not interfere with foreground jobs or Report2web."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_web


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.instance = self.root / "instance"
        self.instance.mkdir()
        self.pid = self.instance / "web.pid"
        for key, value in [("ROOT", self.root), ("INSTANCE", self.instance), ("PID_FILE", self.pid)]:
            context = patch.object(run_web, key, value)
            context.start()
            self.addCleanup(context.stop)
        index = self.root / "web_demo/dist/index.html"
        index.parent.mkdir(parents=True)
        index.write_text("ready")

    def test_stale_pid_is_distinct_from_unrelated_live_process(self):
        self.pid.write_text("1234")
        with patch("run_web.os.kill", side_effect=ProcessLookupError):
            self.assertIsNone(run_web.service_pid())
        with patch("run_web.os.kill"), patch("run_web.command", return_value="other-server"), \
                patch("run_web.lsof", return_value=f"n{self.root}"):
            with self.assertRaisesRegex(RuntimeError, "不属于"):
                run_web.service_pid()
        self.assertEqual(self.pid.read_text(), "1234")

    def test_other_project_or_different_app_is_rejected(self):
        self.pid.write_text("1234")
        for app, root in [("web_demo.app:app", "/other/project"), ("main:app", self.root)]:
            with patch("run_web.os.kill"), patch("run_web.command", return_value=f"python -m gunicorn {app}"), \
                    patch("run_web.lsof", return_value=f"n{root}"):
                with self.assertRaises(RuntimeError):
                    run_web.service_pid()

    def test_current_service_is_recognized_and_repeated_start_is_noop(self):
        self.pid.write_text("1234")
        with patch("run_web.os.kill"), patch("run_web.command", return_value="python -m gunicorn web_demo.app:app"), \
                patch("run_web.lsof", return_value=f"n{self.root}"):
            self.assertEqual(run_web.service_pid(), 1234)
        with patch("run_web.service_pid", return_value=1234), patch("run_web.show_status") as show, \
                patch("run_web.subprocess.run") as launch, redirect_stdout(StringIO()):
            run_web.start(None, 8765, True)
            show.assert_called_once_with(1234, True)
            launch.assert_not_called()

    def test_stop_never_signals_unverified_pid(self):
        with patch("run_web.service_pid", side_effect=RuntimeError("unrelated")), patch("run_web.os.kill") as kill:
            with self.assertRaises(RuntimeError):
                run_web.stop()
            kill.assert_not_called()

    def test_invalid_pid_and_network_arguments(self):
        for value in ("garbage", "0", "-5", "1", "2147483648"):
            self.pid.write_text(value)
            with self.assertRaises(RuntimeError):
                run_web.service_pid()
        for value in ("0", "65536", "text"):
            with self.assertRaises(argparse.ArgumentTypeError):
                run_web.port_number(value)
        for host in ("host.example", "0.0.0.0", "203.0.113.1"):
            with self.assertRaises(argparse.ArgumentTypeError):
                run_web.ipv4(host)
        self.assertEqual(run_web.port_number("8765"), 8765)
        for host in ("127.0.0.1", "192.168.1.5", "172.20.0.2", "10.0.0.1"):
            self.assertEqual(run_web.ipv4(host), host)

    def test_mac_detection_prefers_active_ethernet_and_skips_vpn_and_public_addresses(self):
        with patch("run_web.sys.platform", "darwin"):
            with patch("run_web.command", side_effect=["interface: en4", "192.168.12.1"]) as cmd:
                self.assertEqual(run_web.local_ip(), "192.168.12.1")
                self.assertEqual(cmd.call_args.args[0][-1], "en4")
            with patch("run_web.command", side_effect=["interface: utun0", "", "192.168.1.20"]):
                self.assertEqual(run_web.local_ip(), "192.168.1.20")
            with patch("run_web.command", side_effect=["", "203.0.113.1", ""]):
                self.assertIsNone(run_web.local_ip())

    def test_lock_prevents_overlapping_start_stop(self):
        with run_web.operation_lock():
            with self.assertRaisesRegex(RuntimeError, "已有"):
                with run_web.operation_lock():
                    pass
        with run_web.operation_lock():
            pass

    def test_occupied_port_does_not_launch_or_stop_other_service(self):
        with patch("run_web.socket.socket") as sock, patch("run_web.subprocess.run") as launch:
            sock.return_value.__enter__.return_value.bind.side_effect = OSError("occupied")
            with self.assertRaisesRegex(RuntimeError, "端口已被占用"):
                run_web.start("127.0.0.1", 8765)
            launch.assert_not_called()

    def test_default_lan_and_local_only_launch(self):
        for host in (None, "127.0.0.1"):
            with patch("run_web.local_ip", return_value="192.168.1.20"), patch("run_web.socket.socket"), \
                    patch("run_web.worker_python", return_value="python"), patch("run_web.ready", return_value=True), \
                    patch("run_web.service_pid", side_effect=[None, 1234]), patch("run_web.show_status"), \
                    patch("run_web.subprocess.run") as launch, redirect_stdout(StringIO()):
                launch.return_value.returncode = 0
                run_web.start(host, 8765)
                argv = launch.call_args.args[0]
                self.assertIn("127.0.0.1:8765", argv)
                self.assertEqual("192.168.1.20:8765" in argv, host is None)
                self.assertIn("--daemon", argv)
                self.assertEqual(argv[-1], "web_demo.app:app")
                self.assertEqual(launch.call_args.kwargs["env"]["MATRIXMAP_LAN_IP"], host or "192.168.1.20")

    def test_open_uses_running_port(self):
        with patch("run_web.addresses", return_value=["10.1.2.3:8877", "127.0.0.1:8877"]), \
                patch("run_web.webbrowser.open") as browser, redirect_stdout(StringIO()):
            run_web.show_status(1234, True)
            browser.assert_called_once_with("http://127.0.0.1:8877/")


if __name__ == "__main__":
    unittest.main()
