import random
import math
import time

class IoTSimulator:
    """Simulates IoT sensor data with realistic fluctuation and random anomaly spikes."""

    def __init__(self):
        self.start_time = time.time()
        self._anomaly_schedule = {}  # sensor -> next anomaly time

    def _fluctuate(self, base, noise=1.5, min_val=0, max_val=100):
        val = base + random.uniform(-noise, noise)
        return round(max(min_val, min(max_val, val)), 1)

    def _spike(self, sensor_name, chance=0.03):
        """Returns True if this sensor should spike now."""
        now = time.time()
        next_spike = self._anomaly_schedule.get(sensor_name, 0)
        if now > next_spike and random.random() < chance:
            self._anomaly_schedule[sensor_name] = now + random.uniform(30, 90)
            return True
        return False

    def get_sensor_data(self):
        t = time.time() - self.start_time

        # Motion Sensor (0-100 PIR sensitivity)
        motion_base = 10 + 5 * math.sin(t / 8)
        motion = self._fluctuate(motion_base, 3, 0, 100)
        motion_spike = self._spike("motion", 0.04)
        if motion_spike:
            motion = round(random.uniform(70, 95), 1)

        # Sound Level (dB, 30-120)
        sound_base = 45 + 8 * math.sin(t / 5)
        sound = self._fluctuate(sound_base, 4, 30, 120)
        sound_spike = self._spike("sound", 0.03)
        if sound_spike:
            sound = round(random.uniform(90, 115), 1)

        # Temperature (°C, 18-45)
        temp_base = 24 + 2 * math.sin(t / 20)
        temp = self._fluctuate(temp_base, 0.3, 18, 45)
        fire_spike = self._spike("fire", 0.015)
        if fire_spike:
            temp = round(random.uniform(55, 80), 1)

        # Smoke / Gas (ppm, 0-500)
        smoke_base = 15 + 3 * math.sin(t / 15)
        smoke = self._fluctuate(smoke_base, 2, 0, 500)
        if fire_spike:
            smoke = round(random.uniform(300, 480), 1)

        # Door/Window sensor (0=closed, 1=open)
        door_open = 1 if self._spike("door", 0.02) else 0

        # Light level (lux, 0-1000)
        light_base = 400 + 200 * math.sin(t / 30)
        light = self._fluctuate(light_base, 10, 0, 1000)

        # Derive events from sensor values
        events = []
        if motion_spike:
            events.append({"type": "IOT_MOTION", "severity": "MEDIUM",
                           "message": f"PIR Motion spike: {motion}%"})
        if sound_spike:
            events.append({"type": "IOT_SOUND", "severity": "HIGH",
                           "message": f"Loud sound detected: {sound} dB"})
        if fire_spike:
            events.append({"type": "IOT_FIRE", "severity": "CRITICAL",
                           "message": f"Fire/Heat anomaly! Temp: {temp}°C, Smoke: {smoke} ppm"})
        if door_open:
            events.append({"type": "IOT_DOOR", "severity": "HIGH",
                           "message": "Door/Window opened unexpectedly"})

        return {
            "motion":    {"value": motion,  "unit": "%",   "label": "Motion Sensor",   "status": _status(motion, 50, 75)},
            "sound":     {"value": sound,   "unit": "dB",  "label": "Sound Level",     "status": _status(sound, 70, 90)},
            "temperature":{"value": temp,   "unit": "°C",  "label": "Temperature",     "status": _status(temp, 40, 55)},
            "smoke":     {"value": smoke,   "unit": "ppm", "label": "Smoke / Gas",     "status": _status(smoke, 100, 300)},
            "door":      {"value": door_open,"unit": "",   "label": "Door Sensor",     "status": "ALERT" if door_open else "OK"},
            "light":     {"value": light,   "unit": "lux", "label": "Ambient Light",   "status": "OK"},
            "events":    events
        }


def _status(val, warn_thresh, crit_thresh):
    if val >= crit_thresh:
        return "CRITICAL"
    if val >= warn_thresh:
        return "WARNING"
    return "OK"
