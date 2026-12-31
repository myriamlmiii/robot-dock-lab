import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest

from docklab.replay import dataset
from docklab.vision import DockCamera, MARKER_ID

ROOT = Path(__file__).resolve().parents[1]


def requires(*dependencies):
    return unittest.skipUnless(all(importlib.util.find_spec(d) for d in dependencies),
                               "Install " + ", ".join(dependencies))


class Adapters(unittest.TestCase):
    @requires("pyarrow")
    def test_sharded_parquet(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "meta").mkdir()
            chunk = root / "data/chunk-000"
            chunk.mkdir(parents=True)
            names = ["dock_contact", "motor", "dock_range_m", "dock_marker"]
            info = {"features": {"observation.state": {"names": names}}}
            (root / "meta/info.json").write_text(json.dumps(info))
            for i in range(2):
                table = pa.table({"episode_index": [i], "frame_index": [0], "timestamp": [0.],
                                  "observation.state": [[i, 42., .08, 1.]]})
                pq.write_table(table, chunk / f"file-{i:03}.parquet")
            self.assertEqual(list(dataset(root)), [(0, 0, 0., "nearby"), (1, 0, 0., "docked")])

    @requires("cv2", "numpy")
    def test_camera(self):
        import cv2
        import numpy as np

        camera = DockCamera()
        msg = NS(header=NS(stamp=NS(sec=1, nanosec=2)), height=160, width=160)
        for number in (MARKER_ID, MARKER_ID + 1):
            marker = cv2.aruco.generateImageMarker(camera.dictionary, number, 120)
            gray = np.pad(marker, 20, constant_values=255)
            for encoding in ("mono8", "bgr8", "rgb8"):
                msg.encoding = encoding
                pixels = gray if encoding == "mono8" else np.repeat(gray[:, :, None], 3, axis=2)
                rows = np.pad(pixels.reshape(160, -1), ((0, 0), (0, 5)))
                msg.step = rows.shape[1]
                msg.data = rows.tobytes()
                result = camera.read(msg)
                self.assertIs(result.value, number == MARKER_ID)
                self.assertEqual(result.stamp_ns, 1_000_000_002)
        msg.data = b""
        self.assertIsNone(camera.read(msg).value)

    @requires("yaml", "hassil", "jinja2")
    def test_sentences_and_responses(self):
        from hassil import Intents, recognize_best
        from jinja2 import Environment, StrictUndefined
        import yaml

        config = ROOT / "home_assistant"
        package = yaml.safe_load((config / "dock.yaml").read_text(encoding="utf-8"))
        self.assertEqual(package["mqtt"]["sensor"][0]["state_topic"], "docklab/status")
        for lang in ("ar", "fr", "en"):
            path = config / "custom_sentences" / lang / "dock.yaml"
            source = yaml.safe_load(path.read_text(encoding="utf-8"))
            intents = Intents.from_dict(source)
            for name, data in source["intents"].items():
                for sentence in data["data"][0]["sentences"]:
                    self.assertEqual(recognize_best(sentence, intents).intent.name, name)
                template = Environment(undefined=StrictUndefined).from_string(
                    package["intent_script"][name]["speech"]["text"])
                output = {}
                for state in ("docked", "nearby", "undocked", "conflict", "unknown", "unavailable"):
                    output[state] = template.render(states=lambda entity: state).strip()
                self.assertEqual(output["unknown"], output["unavailable"])
                self.assertEqual(len(set(output.values())), 5)
                self.assertTrue(all(output.values()))
