"""Replay aligned, named state features in LeRobot data shards."""
import json
import math
from pathlib import Path

from .core import classify

FEATURES = ("dock_range_m", "dock_marker", "dock_contact")
COLUMNS = ("episode_index", "frame_index", "timestamp", "observation.state")


def as_bit(value):
    return bool(value) if value in (0, 1) else None


def replay(rows, names):
    if any(names.count(key) != 1 for key in FEATURES):
        raise ValueError(f"Expected exactly one of each state feature: {FEATURES}")
    i, j, k = (names.index(key) for key in FEATURES)
    previous = None
    for row in rows:
        ep, frame, seconds, state = (row[column] for column in COLUMNS)
        if (type(ep) is not int or ep < 0 or type(frame) is not int or frame < 0
                or not math.isfinite(seconds) or seconds < 0):
            raise ValueError("Invalid episode, frame or timestamp")
        if previous is not None:
            last_ep, last_frame, last_seconds = previous
            if ep < last_ep or (ep == last_ep and (frame <= last_frame or seconds < last_seconds)):
                raise ValueError(f"Out of order at episode {ep}, frame {frame}")
        previous = ep, frame, seconds
        if state is None or len(state) != len(names):
            raise ValueError(f"State length mismatch at episode {ep}, frame {frame}")
        status = classify(state[i], as_bit(state[j]), as_bit(state[k]))
        yield ep, frame, seconds, status


def dataset(root):
    import pyarrow.parquet as pq

    root = Path(root)
    meta = json.loads((root / "meta/info.json").read_text(encoding="utf-8"))
    names = meta["features"]["observation.state"].get("names")
    if not isinstance(names, list):
        raise ValueError("Provide the ordered observation.state names in meta/info.json")
    paths = sorted(root.glob("data/chunk-*/file-*.parquet"))
    if not paths:
        raise ValueError("No LeRobot v3 data shards found")

    def rows():
        for path in paths:
            with pq.ParquetFile(path) as shard:
                for batch in shard.iter_batches(columns=list(COLUMNS), batch_size=1024):
                    yield from batch.to_pylist()

    yield from replay(rows(), names)


def demo():
    # Last sample represents a missing measurement, not a zero range.
    states = [(0.64, 0, 0), (0.12, 1, 0), (0.08, 1, 1), (0.38, 1, 1), (None, 1, 1)]
    rows = (dict(zip(COLUMNS, (0, i, i / 2, values))) for i, values in enumerate(states))
    yield from replay(rows, FEATURES)
