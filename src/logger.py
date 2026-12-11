import json
import logging
import time
from monitor import get_cpu_usage, get_memory_usage, get_disk_usage, get_network_usage
from pathlib import Path

LOG_FILE = Path(__file__).parent.parent / 'logs' / 'sysguard.log'
LOG_FILE.parent.mkdir(exist_ok=True)


class JSONFormatter(logging.Formatter):
    def format(self, record):
        message = record.getMessage()
        try:
            data = json.loads(message)
        except (json.JSONDecodeError, TypeError):
            data = {"message": message}

        log_data = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            **data
        }
        return json.dumps(log_data)


logger = logging.getLogger("sysguard")
logger.setLevel(logging.INFO)

handler = logging.FileHandler(str(LOG_FILE))
handler.setFormatter(JSONFormatter())
logger.addHandler(handler)

# psutil's network counters are running totals since boot, so they only grow.
# The model needs traffic per minute instead, computed from the previous reading.
_previous_net = None


def _network_per_minute(net):
    global _previous_net
    now = time.monotonic()
    if _previous_net is None:
        rates = (0.0, 0.0)
    else:
        prev_time, prev_sent, prev_recv = _previous_net
        minutes = max(now - prev_time, 1e-6) / 60
        # max(..., 0) handles a counter reset after reboot or interface change
        rates = (max(net['bytes_sent'] - prev_sent, 0) / minutes,
                 max(net['bytes_recv'] - prev_recv, 0) / minutes)
    _previous_net = (now, net['bytes_sent'], net['bytes_recv'])
    return round(rates[0], 3), round(rates[1], 3)


def read_metrics():
    cpu = get_cpu_usage()
    memory = get_memory_usage()
    disk = get_disk_usage()
    net = get_network_usage()
    sent_rate, recv_rate = _network_per_minute(net)

    return {
        "cpu": cpu,
        "memory_percent": memory['percent'],
        "disk_percent": disk['percent'],
        "net_sent_mb_min": sent_rate,
        "net_recv_mb_min": recv_rate,
    }


def log_reading(metrics, severity=None):
    """Log one reading. The severity tag lets training skip unusual readings."""
    entry = dict(metrics)
    if severity:
        entry["severity"] = severity
    logger.info(json.dumps(entry))


def log_metrics():
    metrics = read_metrics()
    log_reading(metrics)
    return metrics


def log_event(event):
    logger.info(json.dumps(event))


if __name__ == "__main__":
    print(log_metrics())