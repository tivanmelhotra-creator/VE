"""Conform selected clauses of the supplied Persian recording to the 28s scene."""
import argparse
from pathlib import Path
import subprocess

# (source in, source out, destination in, destination duration), in seconds.
CUTS = [(0, 4.80, 0, 4.55), (24.46, 27.96, 4.60, 3.38),
        (33.06, 36.15, 8.06, 3.02), (49.16, 52.76, 11.16, 3.52),
        (57.00, 61.02, 14.76, 3.99), (76.34, 80.93, 18.88, 3.75),
        (81.25, 84.34, 22.72, 2.62), (63.44, 66.22, 25.43, 2.50)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path)
    args = parser.parse_args()
    out = Path(__file__).resolve().parent / 'out' / 'corner_narration.wav'
    out.parent.mkdir(exist_ok=True)
    count = len(CUTS)
    filters = [f'[0:a]asplit={count}' + ''.join(f'[a{i}]' for i in range(count))]
    for i, (start, end, at, duration) in enumerate(CUTS):
        filters.append(f'[a{i}]atrim=start={start}:end={end},asetpts=PTS-STARTPTS,'
                       f'atempo={(end-start)/duration:.9f},apad,atrim=duration={duration},'
                       f'afade=d=0.012,afade=t=out:st={duration-.019:.3f}:d=0.019,'
                       f'adelay={round(at*1000)}:all=1[b{i}]')
    filters.append(''.join(f'[b{i}]' for i in range(count)) +
                   f'amix=inputs={count}:normalize=0,apad,atrim=duration=28[out]')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(args.recording), '-filter_complex', ';'.join(filters),
                    '-map', '[out]', '-ac', '1', '-ar', '48000', str(out)], check=True)
    print(out)


if __name__ == '__main__':
    main()
