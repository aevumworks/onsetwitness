"""Review the explicitly declared speaker role of a trusted mono PCM16 WAV."""
import argparse
import json
import os
import struct
from pathlib import Path
from onset import check_riff

PCM_GUID = bytes.fromhex('0100000000001000800000aa00389b71')
ROLES = {0: 'unspecified', 1: 'FL', 2: 'FR', 4: 'FC', 8: 'LFE'}


def stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def declared_role(path):
    with path.open('rb') as f:
        before = stamp(os.fstat(f.fileno()))
        check_riff(f)
        f.seek(12)
        while True:
            kind, size = struct.unpack('<4sI', f.read(8))
            start = f.tell()
            if kind != b'fmt ':
                f.seek(start + size + size % 2)
                continue
            raw = f.read(min(size, 40))
            tag = struct.unpack_from('<H', raw)[0]
            if tag == 1:
                role = 'unspecified'
            elif tag == 65534 and size == 40:
                extra, valid, mask = struct.unpack_from('<HHI', raw, 16)
                if extra != 22 or valid != 16 or raw[24:] != PCM_GUID or mask not in ROLES:
                    raise ValueError('unsupported extensible mono PCM16 declaration')
                role = ROLES[mask]
            else:
                raise ValueError('unsupported WAV format declaration')
            if before != stamp(os.fstat(f.fileno())):
                raise ValueError('WAV changed during review')
            return role


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav', type=Path)
    parser.add_argument('--expected-role', choices=tuple(ROLES.values()), required=True)
    args = parser.parse_args(argv)
    try:
        actual = declared_role(args.wav)
    except (OSError, ValueError, struct.error) as e:
        parser.exit(2, f'review unavailable: {e}\n')
    print(json.dumps({'declared_role': actual, 'expected_role': args.expected_role,
                      'matched': actual == args.expected_role}, sort_keys=True))
    return int(actual != args.expected_role)


if __name__ == '__main__':
    raise SystemExit(main())
