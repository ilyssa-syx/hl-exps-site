"""Create review-only videos, posters and public metadata from a prepared OakInk split."""
import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image


def export(source, output):
    rows = json.loads((source / 'manifest.json').read_text())['sequences']
    output.mkdir(exist_ok=True, parents=True)
    public = []
    for row in rows:
        name = row['object_id']
        if row['split'] != 'train' or not name.isalnum():
            raise ValueError(name)
        seq = source / 'train' / row['sequence_id']
        count = row['frame_count']
        with Image.open(seq / 'rgb' / f'{count // 2:06}.jpg') as im:
            im.save(output / f'{name}.jpg', quality=88)
        with Image.open(seq / 'rgb/000000.jpg') as im, Image.open(
            seq / 'input/first_frame_object_mask.png'
        ) as mask:
            tint = Image.new('RGB', im.size, '#41ffbf')
            Image.composite(Image.blend(im, tint, .6), im, mask).save(
                output / f'{name}-first.jpg', quality=92
            )
        subprocess.run([
            'ffmpeg', '-loglevel', 'error', '-y', '-framerate', '15',
            '-i', str(seq / 'rgb/%06d.jpg'), '-frames:v', str(count),
            '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18',
            '-threads', '4', '-movflags', '+faststart', str(output / f'{name}.mp4')
        ], check=True)
        frames = subprocess.check_output([
            'ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
            '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0',
            str(output / f'{name}.mp4')
        ])
        if int(frames) != count:
            raise ValueError(f'Frame count mismatch for {name}')
        public.append({k: row[k] for k in (
            'object_id', 'sequence_id', 'category', 'intent', 'camera', 'frames'
        )})
    (output / 'review.json').write_text(json.dumps(public, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    export(args.source, args.output)
