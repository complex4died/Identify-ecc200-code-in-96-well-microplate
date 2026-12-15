"""MatrixMap service defaults. run_web.py supplies the selected listening IPs."""
from pathlib import Path

chdir = str(Path(__file__).resolve().parent)
bind = '127.0.0.1:8765'
workers = 2
worker_class = 'sync'
timeout = 150
graceful_timeout = 150
# Do not record query strings, file contents, or browser headers.
access_log_format = '%(t)s %(h)s %(m)s %(U)s %(s)s %(L)s'
