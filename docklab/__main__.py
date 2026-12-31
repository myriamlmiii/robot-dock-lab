"""Print every frame as CSV, suitable for inspection or plotting."""
import argparse
import csv
import sys

from .replay import dataset, demo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", help="LeRobot dataset root. Omit to run the synthetic example.")
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("episode", "frame", "seconds", "status"))
    writer.writerows(demo() if args.root is None else dataset(args.root))


if __name__ == "__main__":
    main()
