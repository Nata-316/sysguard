import json
import os
import numpy as np
from sklearn.ensemble import IsolationForest
from pathlib import Path
from assessment import FEATURES

LOG_FILE = Path(__file__).parent.parent / 'logs' / 'sysguard.log'


# Learning period: readings collected before the first model is trained.
# Nothing is flagged during it, so every reading counts as normal. Make it long
# enough to cover real use (SYSGUARD_MIN_READINGS=250 is about 25 min at 5s).
MIN_READINGS = int(os.getenv("SYSGUARD_MIN_READINGS", "30"))

def load_data():
    """Load past readings to learn what normal looks like.
    Skipped: lines logged before the per-minute network change, and readings
    SysGuard already judged unusual, so an anomaly never becomes the new normal."""
    data = []
    if not LOG_FILE.exists():
        return data
    with open(LOG_FILE, 'r') as f:
        for line in f:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("severity") in ("MEDIUM", "HIGH"):
                continue
            if all(name in entry for name in FEATURES):
                data.append([entry[name] for name in FEATURES])
    return data


def train_model(data):
    X = np.array(data)
    model = IsolationForest(contamination=0.05, random_state=42)
    model.fit(X)
    return model


def build_profile(model, data):
    """What 'normal' looks like on this machine, computed from its own history.

    high_cutoff: the anomaly score that only the most unusual 1% of past readings reached.
    baseline:    average and spread of each metric, used to explain alerts.
    """
    X = np.array(data)
    scores = model.decision_function(X)
    high_cutoff = float(np.percentile(scores, 1))
    baseline = {name: (float(X[:, i].mean()), float(X[:, i].std()))
                for i, name in enumerate(FEATURES)}
    return high_cutoff, baseline


def to_row(reading):
    return np.array([[reading[name] for name in FEATURES]])


def score(model, reading):
    """Continuous anomaly score: below 0 is unusual, lower is more unusual."""
    return float(model.decision_function(to_row(reading))[0])


def detect(model, reading):
    prediction = model.predict(to_row(reading))
    return prediction[0] == -1


if __name__ == "__main__":
    data = load_data()
    print(f"Loaded {len(data)} readings")
    if len(data) >= MIN_READINGS:
        model = train_model(data)
        high_cutoff, _ = build_profile(model, data)
        print(f"Model trained successfully (HIGH cutoff {high_cutoff:.4f})")
    else:
        print(f"Not enough data yet — need at least {MIN_READINGS} readings")