from datetime import datetime, timedelta
from monitor import get_cpu_usage, get_memory_usage, get_disk_usage

# Fixed-threshold warnings, printed only. Email is reserved for the
# Human-on-Demand assessment, so a person is contacted only when needed.
THRESHOLD = 85
WARN_COOLDOWN = timedelta(minutes=30)
_last_warning = {}


def _warn(kind, text):
    """Warn once per cooldown per metric, not on every reading."""
    now = datetime.now()
    last = _last_warning.get(kind)
    if last is None or now - last > WARN_COOLDOWN:
        print(f"WARNING: {text}")
        _last_warning[kind] = now


def check_alerts(metrics=None):
    """Check the reading that was just taken. If none is passed (running this
    file directly), take a fresh one."""
    if metrics is None:
        metrics = {
            "cpu": get_cpu_usage(),
            "memory_percent": get_memory_usage()['percent'],
            "disk_percent": get_disk_usage()['percent'],
        }

    if metrics["cpu"] > THRESHOLD:
        _warn("CPU", f"CPU usage is high at {metrics['cpu']}%")
    if metrics["memory_percent"] > THRESHOLD:
        _warn("Memory", f"Memory usage is high at {metrics['memory_percent']}%")
    if metrics["disk_percent"] > THRESHOLD:
        _warn("Disk", f"Disk usage is high at {metrics['disk_percent']}%")


if __name__ == "__main__":
    check_alerts()