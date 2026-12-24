"""Export paired RGB and highlighted videos plus a public frame index."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess

import cv2
import numpy as np


def export(source, output, row):
    obj = row['obj']
    if not re.fullmatch(r'[0-9]{4}-[a-z]+', obj) or row['split'] != 'train':
        raise ValueError(obj)
    seq = source / 'train' / row['sequence_id']
    count = len(row['frames'])
    if count != row['frame_count'] or sorted(set(row['frames'])) != row['frames']:
        raise ValueError(row['sequence_id'])
    for suffix in ('', '-target'):
        dest = output / f'{obj}-{count}{suffix}.mp4'
        with subprocess.Popen([
            'ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
            '-s', '640x480', '-r', '30', '-i', '-', '-an', '-c:v', 'libx264',
            '-threads', '3', '-pix_fmt', 'yuv420p', '-crf', '18', '-g', '30',
            '-movflags', '+faststart', str(dest)
        ], stdin=subprocess.PIPE) as proc:
            for i in range(count):
                im = cv2.imread(str(seq / 'rgb' / f'{i:06d}.jpg'))
                if im is None or im.shape != (480, 640, 3):
                    raise ValueError((obj, i))
                if suffix:
                    mask = cv2.imread(str(seq / 'astra/object_masks' / f'{i:06d}.png'), 0)
                    if mask is None or mask.shape != im.shape[:2] or not mask.any():
                        raise ValueError((obj, i))
                    color = (195, 255, 39)
                    pixels = mask > 0
                    im[pixels] = im[pixels] * .66 + np.array(color) * .34
                    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    cv2.drawContours(im, contours, -1, color, 2, cv2.LINE_AA)
                if i == count // 2 and not cv2.imwrite(str(dest.with_suffix('.jpg')), im):
                    raise IOError(obj)
                proc.stdin.write(im.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError(dest)
        frames = subprocess.check_output([
            'ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
            '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', str(dest)
        ])
        if int(frames) != count:
            raise ValueError(dest)
    print(obj, count, flush=True)
    return {k: row[k] for k in ('obj', 'name', 'run', 'frames', 'hand_frames')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('clips', type=Path)
    parser.add_argument('full', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    cv2.setNumThreads(1)
    public = {}
    for source, count in [(args.clips, 300), (args.full, 600)]:
        rows = json.loads((source / 'manifest.json').read_text())['sequences']
        if len(set(r['obj'] for r in rows)) != 3 or len(rows) != 3:
            raise ValueError('Expected three distinct recordings')
        if any(r['frames'] != list(range(0, count * 2, 2)) for r in rows):
            raise ValueError('Unexpected source timeline')
        with ThreadPoolExecutor(3) as pool:
            public[count] = list(pool.map(lambda r: export(source, args.output, r), rows))
    Path('experiments/realsense-train3/review.json').write_text(
        json.dumps(public, indent=2) + '\n')
