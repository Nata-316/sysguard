"""Human-on-Demand assessment.

Turns one reading into something a non-expert can act on:
severity, confidence, a recommended response, and a plain-English explanation.

Two independent checks decide severity:
  1. ML pattern check (Isolation Forest): is this *combination* of metrics unusual?
  2. Range check: is any single metric far outside its usual range?

  range far out (HIGH)                    -> HIGH
  range somewhat out + ML also flags it   -> HIGH   (two signals agree)
  range somewhat out alone                -> MEDIUM
  ML flags it alone                       -> MEDIUM (weak signal: by design the model
                                                     flags ~5% of normal readings)
  neither                                 -> LOW

The range check exists because Isolation Forest can't tell how far a value is
beyond anything it saw in training: 100% CPU looks about as unusual as the
highest value in the training data. And one weak signal alone never pulls in a human.

An anomaly here means "unusual for this machine", never "confirmed attack".
"""

from datetime import datetime

FEATURES = ["cpu", "memory_percent", "disk_percent", "net_sent_mb_min", "net_recv_mb_min"]

LABELS = {
    "cpu": ("CPU usage", "%"),
    "memory_percent": ("Memory usage", "%"),
    "disk_percent": ("Disk usage", "%"),
    "net_sent_mb_min": ("Outgoing network traffic", " MB/min"),
    "net_recv_mb_min": ("Incoming network traffic", " MB/min"),
}

# Smallest "normal spread" allowed per metric, so a metric that barely moved in
# training (disk %, idle network) doesn't make a tiny change look extreme.
MIN_SPREAD = {
    "cpu": 5.0,
    "memory_percent": 5.0,
    "disk_percent": 5.0,
    "net_sent_mb_min": 10.0,
    "net_recv_mb_min": 10.0,
}

# How many normal spreads away from average a metric must be.
MEDIUM_DISTANCE = 3
HIGH_DISTANCE = 6

# Unusual readings in a row before a pattern counts as sustained rather than a blip.
SUSTAINED_READINGS = 3

# Latest assessment, shared with the API.
LATEST = {}


def severity_from_score(score, high_cutoff):
    """Isolation Forest decision_function: below 0 = outside normal behavior.
    high_cutoff is the 1st percentile of scores on this machine's own history."""
    if score >= 0:
        return "LOW"
    if score < high_cutoff:
        return "HIGH"
    return "MEDIUM"


def biggest_deviation(reading, baseline):
    """The metric furthest from its normal average, measured in normal spreads."""
    best = None
    for name in FEATURES:
        mean, spread = baseline[name]
        distance = (reading[name] - mean) / max(spread, MIN_SPREAD[name])
        if best is None or abs(distance) > abs(best[1]):
            best = (name, distance)
    return best


def severity_from_distance(distance):
    if abs(distance) >= HIGH_DISTANCE:
        return "HIGH"
    if abs(distance) >= MEDIUM_DISTANCE:
        return "MEDIUM"
    return "LOW"


def combine(model_severity, range_severity):
    """See the table at the top of this file."""
    model_flags = model_severity != "LOW"
    if range_severity == "HIGH":
        return "HIGH"
    if range_severity == "MEDIUM":
        return "HIGH" if model_flags else "MEDIUM"
    return "MEDIUM" if model_flags else "LOW"


def confidence_from_streak(streak):
    if streak >= SUSTAINED_READINGS:
        return "HIGH", f"sustained: {streak} unusual readings in a row"
    if streak == 2:
        return "MEDIUM", "2 unusual readings in a row"
    if streak == 1:
        return "LOW", "a single unusual reading, could be a brief spike"
    return "-", "behavior is within normal range"


def recommend(severity, confidence):
    """The Human-on-Demand decision table."""
    if severity == "LOW":
        return "MONITOR", "Normal behavior. SysGuard keeps watching automatically."
    if severity == "MEDIUM":
        return "RECOMMEND", "Mildly unusual. Worth a look when convenient; no action needed now."
    if confidence == "HIGH":
        return ("HUMAN REVIEW",
                "Strongly unusual and sustained. A person should check now. "
                "Automatic response is designed for this case but is not enabled.")
    return ("HUMAN REVIEW",
            "Strongly unusual but not yet sustained. Too uncertain to act automatically, "
            "so a person decides.")


def explain(severity, reading, baseline, name, distance):
    if severity == "LOW":
        return "System activity looks consistent with this machine's normal behavior."
    if abs(distance) < MEDIUM_DISTANCE:
        return ("The combination of readings is unusual compared with this machine's "
                "history, although no single metric is far outside its normal range. "
                "It is unusual, not a confirmed attack.")
    label, unit = LABELS[name]
    mean = baseline[name][0]
    direction = "higher" if distance > 0 else "lower"
    strength = "significantly" if severity == "HIGH" else "somewhat"
    return (f"{label} is {reading[name]:.1f}{unit}, {direction} than its normal "
            f"average of {mean:.1f}{unit}. This is {strength} different from this "
            f"machine's normal behavior. It is unusual, not a confirmed attack.")


def assess(score, high_cutoff, reading, baseline, previous_streak):
    name, distance = biggest_deviation(reading, baseline)
    model_severity = severity_from_score(score, high_cutoff)
    range_severity = severity_from_distance(distance)
    severity = combine(model_severity, range_severity)

    streak = previous_streak + 1 if severity != "LOW" else 0
    confidence, confidence_reason = confidence_from_streak(streak)
    response, response_reason = recommend(severity, confidence)

    return {
        "time": datetime.now().strftime("%H:%M:%S"),
        "severity": severity,
        "confidence": confidence,
        "confidence_reason": confidence_reason,
        "response": response,
        "response_reason": response_reason,
        "explanation": explain(severity, reading, baseline, name, distance),
        "streak": streak,
        "model_severity": model_severity,
        "range_severity": range_severity,
        "anomaly_score": round(float(score), 4),
        "high_cutoff": round(float(high_cutoff), 4),
        "furthest_metric": name,
        "distance_from_normal": round(float(distance), 1),
    }