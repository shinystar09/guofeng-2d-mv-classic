"""Copy the bundled scene to a fresh directory, render it and run media checks."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
SCENE = KIT.parent / "assets" / "demo"


def run(folder, script, *args):
    subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(KIT / script), *args], cwd=folder, check=True
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path, help="new directory for an editable copy")
    p.add_argument("--view", default="wide", choices=["draft", "wide", "full", "long", "turn"])
    p.add_argument(
        "--prepare", action="store_true", help="copy the scene without running the encoder"
    )
    p.add_argument("--preset", choices=["veryfast", "fast", "medium", "slow"], default="fast")
    args = p.parse_args()
    dest = args.output.resolve()
    if dest.exists() or dest.is_relative_to(SCENE):
        p.error("Choose a new directory outside the source scene")
    shutil.copytree(SCENE, dest)
    if args.prepare:
        print(dest)
        return
    run(
        dest,
        "classic.py",
        "edit.json",
        "demo.mp4",
        "--view",
        args.view,
        "--preset",
        args.preset,
        "--csv",
        "exposures.csv",
        "--srt",
        "captions.srt",
    )
    run(dest, "qa.py", "edit.json", "demo.mp4", "--view", args.view, "--report", "check.json")
    print(dest / "demo.mp4")


if __name__ == "__main__":
    main()
