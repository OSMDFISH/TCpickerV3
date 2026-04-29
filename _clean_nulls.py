"""_clean_nulls.py — strip trailing NUL bytes from TCPicker source files.

The build sandbox occasionally leaves trailing NUL padding on overwritten files.
Streamlit + Python 3 both refuse to parse files containing NUL bytes, so the
.bat launcher runs this helper first to normalize each TCPicker module.

Safe to run repeatedly: a clean file is a no-op.
"""

from __future__ import annotations

from pathlib import Path
import sys


def clean_file(path: Path) -> int:
    """Strip trailing NULs from `path`. Returns the number of bytes removed."""
    data = path.read_bytes()
    cleaned = data.rstrip(b"\x00")
    if cleaned == data:
        return 0
    path.write_bytes(cleaned)
    return len(data) - len(cleaned)


def main() -> int:
    here = Path(__file__).resolve().parent
    targets = sorted(p for p in here.glob("tcp*.py") if p.is_file())
    targets.append(here / "tcpicker_v2_improved.py")
    seen = set()
    total = 0
    for path in targets:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        removed = clean_file(path)
        if removed:
            print(f"Cleaned {path.name}: removed {removed} trailing null bytes.")
            total += removed
    if total == 0:
        print("All TCPicker source files are clean.")
    else:
        print(f"Total NUL bytes removed: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
