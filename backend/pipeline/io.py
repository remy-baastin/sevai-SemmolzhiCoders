"""JSONL reading and writing.

Derived artefacts are JSONL rather than Parquet or a database dump so that a
recompilation produces a reviewable diff: when 40 schemes change, git shows
which 40 and how. That reviewability is the point of the format choice, and it
is worth the file size at this corpus scale.

Writes are deterministic -- sorted keys, fixed separators, LF endings -- so an
unchanged input always produces a byte-identical file and a no-op diff.
"""

import json


def write_jsonl(path, records) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(
                json.dumps(
                    record, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                )
            )
            handle.write("\n")
            count += 1
    return count


def read_jsonl(path):
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)
