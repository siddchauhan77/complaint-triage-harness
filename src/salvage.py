"""Salvage complete records from a truncated CFPB API stream.

The CCDB search API ignores `size` and streams the entire result set, so any
bounded fetch lands mid-record. We recover every complete object and discard
the trailing fragment rather than failing the whole parse.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_stream.json"
OUT = ROOT / "data" / "complaints.jsonl"

# Records arrive as `{"_index": ...}` objects inside a top-level array.
SPLIT = re.compile(r'(?<=\}),(?=\{"_index")')


def salvage(raw: str) -> list[dict]:
    body = raw.lstrip()
    if body.startswith("["):
        body = body[1:]

    records = []
    dropped = 0
    for chunk in SPLIT.split(body):
        chunk = chunk.strip().rstrip(",").rstrip("]")
        if not chunk:
            continue
        try:
            records.append(json.loads(chunk))
        except json.JSONDecodeError:
            dropped += 1  # trailing fragment from the cut-off stream
    print(f"salvaged={len(records)} dropped_fragments={dropped}")
    return records


def flatten(rec: dict) -> dict | None:
    src = rec.get("_source", {})
    narrative = (src.get("complaint_what_happened") or "").strip()
    if not narrative:
        return None
    return {
        "complaint_id": src.get("complaint_id"),
        "narrative": narrative,
        "cfpb_product": src.get("product"),
        "cfpb_sub_product": src.get("sub_product"),
        "cfpb_issue": src.get("issue"),
        "company": src.get("company"),
        "state": src.get("state"),
        "date_received": src.get("date_received"),
        "narrative_chars": len(narrative),
    }


def main() -> int:
    if not RAW.exists():
        print(f"missing {RAW}", file=sys.stderr)
        return 1

    records = salvage(RAW.read_text(errors="replace"))
    rows = [r for r in (flatten(x) for x in records) if r]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")

    print(f"with_narrative={len(rows)} -> {OUT}")
    if rows:
        lengths = sorted(r["narrative_chars"] for r in rows)
        print(
            f"narrative chars  min={lengths[0]}  "
            f"median={lengths[len(lengths) // 2]}  max={lengths[-1]}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
