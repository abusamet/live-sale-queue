# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Command line interface for live-sale-queue."""
from __future__ import annotations
import argparse, csv, json, sys
from .core import (DEMO_CATALOG, DEMO_COMMENTS, allocate, parse_catalog,
                   parse_comments, parse_time, render_text, to_jsonable)

def run(catalog_text, comments_text, args):
    catalog = parse_catalog(catalog_text)
    claims = parse_comments(comments_text, {i.code for i in catalog})
    result = allocate(catalog, claims,
                      now=parse_time(args.now) if args.now else None,
                      hold_minutes=args.hold_minutes,
                      delivery_inside=args.delivery_inside,
                      delivery_outside=args.delivery_outside)
    if args.allocations_csv:
        with open(args.allocations_csv, "w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh)
            wr.writerow(["seq","time","buyer","code","size","qty","allocated_qty","status","waitlist_pos","confirmed"])
            for c in result["claims"]:
                wr.writerow([c.seq,c.time_raw,c.buyer,c.code,c.size,c.qty,c.allocated_qty,c.status,c.waitlist_pos,"yes" if c.confirmed else "no"])
    if args.format == "json":
        print(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))
    else:
        print(render_text(result, "bn" if args.format == "bn" else "en"), end="")
    bad = sum(result["counts"].get(k,0) for k in ("waitlisted","partial","needs_size","unknown_code"))
    return 2 if (args.strict and bad) else 0

def main(argv=None):
    p = argparse.ArgumentParser(prog="live-sale-queue",
        description="Allocate Facebook-Live code claims first-come-first-served from your own catalog + comment CSVs.")
    sub = p.add_subparsers(dest="cmd")
    for name in ("run","demo"):
        sp = sub.add_parser(name)
        if name == "run":
            sp.add_argument("catalog"); sp.add_argument("comments")
        sp.add_argument("--format", choices=["text","bn","json"], default="text")
        sp.add_argument("--now", default="", help="e.g. '2026-12-21 23:00' (for hold expiry)")
        sp.add_argument("--hold-minutes", type=int, default=0,
                        help="release unconfirmed holds older than this (0 = never)")
        sp.add_argument("--delivery-inside", type=float, default=0)
        sp.add_argument("--delivery-outside", type=float, default=0)
        sp.add_argument("--allocations-csv", default="")
        sp.add_argument("--strict", action="store_true",
                        help="exit 2 if anyone is waitlisted/needs size/unknown code")
    args = p.parse_args(argv)
    if args.cmd is None:
        p.print_help(); return 0
    if args.cmd == "demo":
        return run(DEMO_CATALOG, DEMO_COMMENTS, args)
    with open(args.catalog, encoding="utf-8") as fh: catalog = fh.read()
    with open(args.comments, encoding="utf-8") as fh: comments = fh.read()
    return run(catalog, comments, args)

if __name__ == "__main__":
    sys.exit(main())
