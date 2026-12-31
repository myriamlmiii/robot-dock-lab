"""The replay and the live bridge share the same docking decision."""
import math
from dataclasses import dataclass
from typing import Any

NEAR_M = 0.14
MAX_AGE_NS = 500_000_000
MAX_SKEW_NS = 150_000_000
CONTACT_TTL_S = 1.5


@dataclass(frozen=True)
class Reading:
    stamp_ns: int
    value: Any


def classify(distance_m, marker, contact) -> str:
    """Use 'unknown' for missing evidence and 'conflict' for contradictions."""
    if (type(distance_m) not in (int, float) or not math.isfinite(distance_m)
            or distance_m <= 0 or type(marker) is not bool or type(contact) is not bool):
        return "unknown"
    near = distance_m <= NEAR_M
    if contact:
        return "docked" if near and marker else "conflict"
    if near and marker:
        return "nearby"
    return "undocked"


def stamp_ns(message) -> int:
    stamp = message.header.stamp
    return stamp.sec * 1_000_000_000 + stamp.nanosec


def range_reading(message) -> Reading:
    """Convert a variable-range sensor_msgs/Range, preserving invalid samples."""
    lo, hi, value = message.min_range, message.max_range, message.range
    if not (all(map(math.isfinite, (lo, hi, value))) and 0 <= lo < hi and lo <= value <= hi):
        value = None
    return Reading(stamp_ns(message), value)


class Monitor:
    def __init__(self):
        self.distance = self.marker = self.contact = None

    def update(self, channel: str, reading: Reading):
        if channel not in ("distance", "marker"):
            raise ValueError(channel)
        old = getattr(self, channel)
        if old is None or reading.stamp_ns >= old.stamp_ns:
            setattr(self, channel, reading)

    def heartbeat(self, payload: bytes, retained: bool, received_s: float):
        # The ESP32 and ROS clocks do not need to share an epoch.
        if retained or payload not in (b"ON", b"OFF"):
            self.contact = None
        else:
            self.contact = (payload == b"ON", received_s)

    def status(self, now_ns: int, monotonic_s: float) -> str:
        if self.contact is None or self.distance is None or self.marker is None:
            return "unknown"
        closed, received_s = self.contact
        if not 0 <= monotonic_s - received_s <= CONTACT_TTL_S:
            return "unknown"
        a, b = self.distance, self.marker
        if any(not 0 <= now_ns - item.stamp_ns <= MAX_AGE_NS for item in (a, b)):
            return "unknown"
        if abs(a.stamp_ns - b.stamp_ns) > MAX_SKEW_NS:
            return "unknown"
        return classify(a.value, b.value, closed)
