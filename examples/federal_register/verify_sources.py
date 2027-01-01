"""Optional, read-only check of four final Federal Register publication records."""
import argparse
from datetime import date
import hashlib
import html
import json
from pathlib import Path
import re
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent

def fetch_fields(entry):
    with urlopen(entry["url"], timeout=25) as response:
        raw = response.read(100_001)
    if len(raw) > 100_000:
        raise ValueError("source too large")
    text = html.unescape(re.sub(r"<[^>]*>", " ", raw.decode("utf-8")))
    text = " ".join(re.sub(r"\[\[Page \d+\]\]", " ", text).split())
    pub = date.fromisoformat(entry["published"])
    dateline = f"{pub:%B} {pub.day}, {pub.year}"
    if (entry["document"] not in text[:500] or "Federal Register Volume" not in text[:500]
            or dateline not in text[:500]):
        raise ValueError("not the intended publication")
    section = re.search(r"\bDATES:\s*(.+?)\s+(?:ADDRESSES:|FOR FURTHER INFORMATION CONTACT:|Seton Parsons,)", text)
    if section is None:
        raise ValueError("missing DATES section")
    dates = section.group(1)
    if entry["event"] == "eac":
        matched = re.fullmatch(r"Tuesday, December (\d+), 2026, (\d+:\d+) a\.m\. to (\d+:\d+) p\.m\. ET\. The public registration deadline for the event is on or before December (\d+), 2026\..*", dates)
        if not matched:
            raise ValueError("unrecognized EAC date format")
        day, start, end, deadline = matched.groups()
        start_h, start_min = map(int, start.split(":"))
        end_h, end_min = map(int, end.split(":"))
        values = {"meeting_day": f"2026-12-{int(day):02d}",
                  "start_et": f"{start_h:02d}:{start_min:02d}",
                  "end_et": f"{end_h+12:02d}:{end_min:02d}",
                  "registration_deadline": f"2026-12-{int(deadline):02d}"}
    else:
        matched = re.fullmatch(r"The meeting will be held virtually on May (\d+), 2026, from (\d+)(?::(\d+))? p\.m\. to (\d+)(?::(\d+))? p\.m\. \(Eastern Time\)\. Comments must be received on or before June (\d+), 2026\..*", dates)
        if not matched:
            raise ValueError("unrecognized FAA date format")
        day, start_h, start_min, end_h, end_min, deadline = matched.groups()
        values = {"meeting_day": f"2026-05-{int(day):02d}",
                  "start_et": f"{int(start_h)+12:02d}:{int(start_min or 0):02d}",
                  "end_et": f"{int(end_h)+12:02d}:{int(end_min or 0):02d}",
                  "comment_deadline": f"2026-06-{int(deadline):02d}"}
    return values, hashlib.sha256(raw).hexdigest(), len(raw), hashlib.sha256(dates.encode()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify-live", action="store_true", help="read four public GPO pages")
    args=p.parse_args()
    if not args.verify_live:
        p.error("explicit --verify-live is required for read-only public network requests")
    for row in json.loads((HERE/"sources.json").read_text()):
        values, sha, size, dates_sha=fetch_fields(row)
        if values != row["values"] or dates_sha != row["dates_sha256"]:
            raise ValueError("source facts differ from frozen fixture")
        print(row["document"], "verified facts;", "exact HTML hash" if sha == row["sha256"] and size == row["size_bytes"] else "HTML changed (facts still match)")
if __name__ == "__main__":
    main()
