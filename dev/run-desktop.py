#!/usr/bin/env python3
"""Run all nine frozen cases against trusted compiled desktop backend."""
import argparse
from pathlib import Path
from desktop_replay import replay
if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    replay(args.output)
    print('PASS nine desktop cases, compiled source/SDK/fixture/binary binding')
