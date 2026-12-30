"""Convert a local Mesh20 clip list and prepared RGB root into the site release."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("clips", type=Path)
parser.add_argument("dataset", type=Path)
parser.add_argument("--release", required=True)
args = parser.parse_args()
if Path(args.release).name != args.release or args.release in ("", ".", ".."):
    parser.error("Supply a fresh release directory name")
release = "experiments/" + args.release
dest = ROOT / "r2_assets" / release
dest.mkdir(parents=True, exist_ok=False)
with args.clips.open() as f:
    rows = list(csv.DictReader(f))
if [int(row["number"]) for row in rows] != list(range(1, 21)):
    raise ValueError("Expected clips 1–20 in order")
clips = []
for row in rows:
    key = row["number"].zfill(2)
    seq = Path(row["source"]).name
    rgb = args.dataset / "train" / seq / "rgb"
    count, later = int(row["frames"]), int(row["later_frame"])
    if len(list(rgb.glob("*.jpg"))) != count or not 0 < later < count:
        raise ValueError(seq)
    for label, frame in (("first", 0), ("later", later)):
        shutil.copyfile(rgb / f"{frame:06}.jpg", dest / f"{key}-{label}.jpg")
    output = dest / f"{key}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", "10", "-start_number", "0",
                    "-i", str(rgb / "%06d.jpg"), "-frames:v", str(count), "-an",
                    "-c:v", "libx264", "-threads", "4", "-crf", "18", "-preset", "fast",
                    "-g", "10", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)], check=True)
    actual = subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                      "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(output)])
    if int(actual) != count:
        raise ValueError(f"Frame count mismatch for {seq}")
    clips.append(dict(id=key, name=row["object"], dataset={"showme":"SHOWMe","hocap":"HO-Cap","oakink":"OakInk"}[row["dataset"]],
                      sequence=seq, frames=count, later=later, firstOcclusion=int(row["first_occluded_pct"]),
                      laterOcclusion=int(row["later_occluded_pct"]), view=int(row["view_deg"]),
                      rotation=int(row["rotation_deg"]), sparse="SHOWMe20_diverse_v2" in row["source"]))
(ROOT / "configs/mesh20-occlusion.json").write_text(json.dumps(
    dict(release=release, fps=10, clips=clips), ensure_ascii=False, indent=2) + "\n")
print(len(clips), sum(c["frames"] for c in clips), dest)
