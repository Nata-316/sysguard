import os
import sys
import time
import threading
from datetime import datetime, timedelta
from logger import read_metrics, log_reading, log_event
from alerts import check_alerts
from anomaly import load_data, train_model, build_profile, score, MIN_READINGS
from assessment import assess
import assessment
from emailer import send_alert
from api import app

INTERVAL = int(os.getenv("SYSGUARD_INTERVAL", "60"))     # seconds between readings
RETRAIN_EVERY = 60                                       # readings between retrains
EMAIL_COOLDOWN = timedelta(minutes=float(os.getenv("SYSGUARD_EMAIL_COOLDOWN", "30"))) # Localhost by default so the API isn't exposed on shared networks (e.g. campus wifi).
API_HOST = os.getenv("SYSGUARD_API_HOST", "127.0.0.1")

COLOR = sys.stdout.isatty()
COLORS = {"LOW": "\033[32m", "MEDIUM": "\033[33m", "HIGH": "\033[31m"}
RESET = "\033[0m"


def paint(text, severity):
    return f"{COLORS[severity]}{text}{RESET}" if COLOR else text


def run_api():
    try:
        app.run(host=API_HOST, port=5000)
    except (OSError, SystemExit):
        print("API not started: port 5000 is busy. Is another SysGuard already running? "
              "Monitoring continues without the API.")


def train():
    data = load_data()
    if len(data) < MIN_READINGS:
        return None, None, None, len(data)
    model = train_model(data)
    high_cutoff, baseline = build_profile(model, data)
    return model, high_cutoff, baseline, len(data)


def status_line(metrics, result=None):
    line = (f"[{datetime.now():%H:%M:%S}] CPU {metrics['cpu']:5.1f}% | "
            f"MEM {metrics['memory_percent']:5.1f}% | DISK {metrics['disk_percent']:5.1f}% | "
            f"NET up {metrics['net_sent_mb_min']:.2f} down {metrics['net_recv_mb_min']:.2f} MB/min")
    if result:
        line += " | " + paint(f"{result['severity']} -> {result['response']}", result['severity'])
    return line


def report(result):
    bar = "-" * 72
    print(paint(bar, result["severity"]))
    print(paint(f"UNUSUAL ACTIVITY  [{result['time']}]", result["severity"]))
    print(f"  What happened:   {result['explanation']}")
    print(f"  Severity:        {paint(result['severity'], result['severity'])}")
    print(f"  Confidence:      {result['confidence']} ({result['confidence_reason']})")
    print(f"  Recommended:     {paint(result['response'], result['severity'])}")
    print(f"  Why:             {result['response_reason']}")
    print(f"  Checks:          ML pattern check {result['model_severity']} "
          f"(score {result['anomaly_score']}), range check {result['range_severity']} "
          f"({result['distance_from_normal']} spreads from normal)")
    print(paint(bar, result["severity"]))


if __name__ == "__main__":
    print(f"SysGuard started (reading every {INTERVAL}s)")
    print("Human-on-Demand mode: routine activity is handled automatically; "
          "a person is asked only when risk and uncertainty require judgment.")

    model, high_cutoff, baseline, count = train()
    if model:
        print(f"Normal-behavior model trained on {count} readings")
    else:
        print(f"Learning normal behavior: {count}/{MIN_READINGS} readings collected")

    api_thread = threading.Thread(target=run_api, daemon=True)
    api_thread.start()

    retrain_counter = 0
    streak = 0                 # unusual readings in a row
    last_email_time = None
    last_reported = None       # print the full report only when the situation changes

    while True:
        metrics = read_metrics()
        check_alerts(metrics)

        result = None
        if model:
            result = assess(score(model, metrics), high_cutoff, metrics, baseline, streak)
            streak = result["streak"]
            assessment.LATEST = result

        log_reading(metrics, result["severity"] if result else None)
        print(status_line(metrics, result))

        situation = (result["severity"], result["confidence"], result["response"]) if result else None
        if result and result["severity"] != "LOW" and situation != last_reported:
            report(result)
        elif result and result["severity"] == "LOW" and last_reported and last_reported[0] != "LOW":
            print(paint("Back to normal behavior. SysGuard resumes automatic monitoring.", "LOW"))
        last_reported = situation

        if result and result["severity"] != "LOW":
            log_event({"event": "assessment", **result})

            # Human-on-Demand: only interrupt a person when their judgment is needed.
            if result["response"] == "HUMAN REVIEW":
                now = datetime.now()
                if last_email_time is None or now - last_email_time > EMAIL_COOLDOWN:
                    body = (f"{result['explanation']}\n\n"
                            f"Severity: {result['severity']}\n"
                            f"Confidence: {result['confidence']} ({result['confidence_reason']})\n"
                            f"Recommended response: {result['response']}\n"
                            f"{result['response_reason']}\n\n"
                            f"Readings: {metrics}")
                    if send_alert(f"SysGuard: {result['severity']} - human review needed", body):
                        last_email_time = now

        retrain_counter += 1
        if retrain_counter >= RETRAIN_EVERY or (model is None and retrain_counter % 5 == 0):
            new_model, new_cutoff, new_baseline, count = train()
            if new_model:
                model, high_cutoff, baseline = new_model, new_cutoff, new_baseline
                print(f"Normal-behavior model trained on {count} readings")
            else:
                print(f"Learning normal behavior: {count}/{MIN_READINGS} readings collected")
            if retrain_counter >= RETRAIN_EVERY:
                retrain_counter = 0

        time.sleep(INTERVAL)