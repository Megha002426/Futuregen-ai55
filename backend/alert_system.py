import json
import os
import time
from datetime import datetime
from typing import Optional

INCIDENT_LOG = os.path.join(os.path.dirname(__file__), "..", "incidents.json")

SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
COOLDOWNS = {}   # event_type -> last_fired_time


def compute_threat_level(events: list) -> str:
    """Return overall threat level from a list of events."""
    if not events:
        return "SAFE"
    max_sev = max(SEVERITY_RANK.get(e.get("severity", "LOW"), 1) for e in events)
    return ["LOW", "MEDIUM", "HIGH", "CRITICAL"][max_sev - 1]


def should_fire(event_type: str, cooldown_secs: float = 10.0) -> bool:
    """Rate-limit repeated identical alerts."""
    now = time.time()
    last = COOLDOWNS.get(event_type, 0)
    if now - last >= cooldown_secs:
        COOLDOWNS[event_type] = now
        return True
    return False


def log_incident(event: dict):
    """Append an event to incidents.json."""
    try:
        incidents = []
        if os.path.exists(INCIDENT_LOG):
            with open(INCIDENT_LOG, "r") as f:
                incidents = json.load(f)
    except Exception:
        incidents = []

    incident = {
        "id": len(incidents) + 1,
        "timestamp": datetime.now().isoformat(),
        "type": event.get("type"),
        "severity": event.get("severity"),
        "message": event.get("message"),
    }
    incidents.append(incident)
    # Keep only last 500
    incidents = incidents[-500:]
    with open(INCIDENT_LOG, "w") as f:
        json.dump(incidents, f, indent=2)


def get_incidents(limit: int = 50) -> list:
    try:
        if os.path.exists(INCIDENT_LOG):
            with open(INCIDENT_LOG, "r") as f:
                data = json.load(f)
            return list(reversed(data[-limit:]))
    except Exception:
        pass
    return []


def clear_incidents():
    if os.path.exists(INCIDENT_LOG):
        os.remove(INCIDENT_LOG)
