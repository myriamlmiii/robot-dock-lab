# Robot Dock Lab

A robot vacuum touches its base, then rolls back. The switch still says “closed.” Should a voice assistant say the robot is docked?

Robot Dock Lab checks a range sensor, an ArUco marker and a physical switch. It reports a disagreement when the readings conflict. It never commands motors, starts charging or stores images.

![A synthetic docking attempt changes from undocked to nearby, docked, conflict and unknown as the signals change.](docs/replay.svg)

## Try the two-second replay

From the repository root, run these commands with Python 3.10 or newer. The built-in demo needs no hardware, account, network or third-party packages.

```sh
python3 -m docklab
python3 -m unittest discover -s tests -v
```

The output is CSV. At 1.5 seconds the range jumps from 8 to 38 cm while contact stays closed. The result is `conflict`. At 2 seconds the range disappears, so the result becomes `unknown`. Tests for optional adapters skip until their dependencies are installed.

## How the signals fit together

| Source | What it contributes |
| --- | --- |
| ROS 2 | Timestamped range and image topics from the robot |
| OpenCV | Detects ArUco marker 7 in the dock camera view |
| ESPHome | Sends a debounced contact heartbeat over MQTT |
| Home Assistant | Answers a question in Moroccan Darija, English or French |
| LeRobot data | Replays recorded state features through the same decision function |

[Set up a live monitor](docs/live.md) · [Inspect the decision rules](docklab/core.py) · [Read the tests](tests/test_core.py)

## Ask about the dock

| Language | Question | Reply when docked |
| --- | --- | --- |
| Darija | واش الروبو فبلاصتو | الروبو فبلاصتو. |
| English | Is the robot docked? | The robot is at the dock. |
| Français | Le robot est-il sur sa base ? | Le robot est sur sa base. |

The [sentence files](home_assistant/custom_sentences) handle text after recognition. Audio recognition and speech synthesis depend on the Home Assistant pipeline.

## Replay your own data

Install PyArrow with `python3 -m pip install pyarrow`. Then run `python3 -m docklab /path/to/dataset > status.csv` on a local [LeRobot v3](https://huggingface.co/docs/lerobot/lerobot-dataset-v3) dataset. The reader streams Parquet batches from `data/chunk-*/file-*.parquet` and uses the ordered `features.observation.state.names` list in `meta/info.json`.

Your recorder must provide **three custom features**. These are not standard robot joint names. The entries can appear in any order alongside other state values.

| Name | Meaning |
| --- | --- |
| `dock_range_m` | Positive distance in metres |
| `dock_marker` | Marker 7 visible, encoded as 1 or 0 |
| `dock_contact` | Switch closed, encoded as 1 or 0 |

Rows also need `episode_index`, `frame_index`, `timestamp` and `observation.state`. The reader rejects ambiguous names, malformed vectors and out-of-order frames. [The fixture](tests/test_adapters.py) shows how to build two synthetic shards. Offline rows represent aligned observations. They cannot reconstruct the age of individual sensors or recover a marker from video.

## Check the adapters

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

The camera test generates marker images in memory. The language test uses Hassil and Jinja. The [workflow](.github/workflows/checks.yml) also validates the ESPHome configuration with dummy credentials. A separate [integration test](integration/loopback.py) drives the actual bridge in a ROS 2 Jazzy container with generated images, range messages and a local Mosquitto broker. It checks each status, contact timeout and recovery.

This is a read-only prototype tested with synthetic inputs. A closed switch does not prove charging current. The 14 cm threshold is an example, and the dock marker must stay visible at contact. Validate geometry and sensor timing on your own rig before relying on the output.

Contributions with reproducible examples are welcome. Please use synthetic data and omit credentials, recordings and home identifiers. Developed with assistance from OpenAI Codex. [MIT license](LICENSE).
