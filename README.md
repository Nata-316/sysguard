# SysGuard

A production-grade Linux system monitoring daemon built in Python. SysGuard continuously monitors CPU, memory, disk, and network metrics, detects anomalies using machine learning, and sends real-time email alerts — all running as a systemd service in the background.

## Features

- **Real-time monitoring** — CPU, memory, disk, and network metrics collected every 60 seconds
- **ML anomaly detection** — Isolation Forest algorithm learns your system's normal behavior and flags deviations
- **Email alerts** — automated Gmail alerts when anomalies are detected, rate-limited to prevent spam
- **Structured JSON logging** — all metrics logged as JSON for compatibility with log aggregation pipelines
- **REST API** — live metrics exposed via Flask at `/metrics` and `/health`
- **systemd service** — runs on boot, restarts automatically on failure, survives reboots
- **Docker support** — fully containerized for deployment on any Linux server
- **Periodic retraining** — ML model retrains every hour on accumulated data

## Tech Stack

- **Python 3.12** — core application
- **psutil** — Linux kernel metric collection
- **scikit-learn** — Isolation Forest anomaly detection
- **Flask** — REST API
- **Docker** — containerization
- **systemd** — Linux service management
- **Gmail SMTP** — email alerting
- **python-dotenv** — secure credential management

## How to Run

### As a systemd service
```bash
sudo systemctl start sysguard
sudo systemctl status sysguard
```

### With Docker
```bash
docker build -t sysguard .
docker run --network host sysguard
```

### Environment Variables
Create a `.env` file in the project root:

EMAIL_SENDER=your_gmail@gmail.com
EMAIL_PASSWORD=your_app_password
EMAIL_RECEIVER=your_email@gmail.com


## API Endpoints

### GET /metrics
Returns current system metrics:
```json
{
  "cpu": 7.3,
  "disk": {"percent": 19.7, "total": 467.35, "used": 87.34},
  "memory": {"percent": 31.3, "total": 15.31, "used": 4.8},
  "network": {"bytes_recv": 1115.94, "bytes_sent": 432.5}
}
```

### GET /health
```json
{"status": "ok"}
```