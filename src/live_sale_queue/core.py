# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Offline Facebook-Live claim allocator for Bangladesh F-commerce.

A live seller shows items by short code ("W12 M"), buyers claim in comments,
and limited pieces go first-come-first-served. This module turns the seller's
own catalog CSV + exported/typed comment CSV into a fair allocation:
who got what, who is waitlisted (and in what order), whose hold expired,
what each buyer's basket totals, and ready-to-send EN/BN confirmation drafts.
No scraping, no platform API, no invented prices: every price, stock count
and delivery charge comes from the seller's own files/flags.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
SIZES = ["XXXL", "XXL", "XL", "XS", "S", "M", "L"]
CANCEL_WORDS = ("cancel", "batil", "bad den", "bad din", "nibo na", "nibona",
                "বাতিল", "বাদ দিন", "বাদ দেন", "নিব না", "নিবো না", "ক্যান্সেল")
CLAIM_WORDS = ("done", "confirm", "book", "ami nibo", "nibo", "nib", "chai",
               "order", "rakhen", "rakhun", "আমি নিব", "নিব", "নিবো", "চাই",
               "কনফার্ম", "বুক", "রাখেন", "রাখুন", "ডান")
QUESTION_WORDS = ("dam koto", "price", "koto", "দাম", "কত", "?", "ache ki",
                  "আছে কি", "size hobe", "delivery charge")


def _norm(text: str) -> str:
    return (text or "").translate(BN_DIGITS).strip()


def parse_time(raw: str) -> Optional[datetime]:
    raw = _norm(raw)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%dT%H:%M", "%H:%M:%S", "%H:%M"):
        try:
            dt = datetime.strptime(raw, fmt)
            if dt.year == 1900:
                dt = dt.replace(year=2026, month=1, day=1)
            return dt
        except ValueError:
            continue
    return None


def mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 7:
        return "***" if digits else ""
    return digits[:3] + "***" + digits[-3:]


@dataclass
class CatalogItem:
    code: str
    name: str
    price: float
    size: str  # "" means one-size / size not tracked
    stock: int


@dataclass
class Claim:
    seq: int
    time_raw: str
    when: Optional[datetime]
    buyer: str
    comment: str
    phone: str = ""
    zone: str = ""           # inside / outside (seller-supplied)
    confirmed: bool = False
    code: str = ""
    size: str = ""
    qty: int = 1
    intent: str = "claim"    # claim | cancel | question | no_code
    status: str = "pending"  # allocated|waitlisted|needs_size|unknown_code|
    #                          cancelled|expired|question|no_code|partial
    allocated_qty: int = 0
    waitlist_pos: int = 0
    notes: List[str] = field(default_factory=list)


def parse_catalog(text: str) -> List[CatalogItem]:
    items = []
    for row in csv.DictReader(io.StringIO(text)):
        row = {(k or "").strip().lower(): (v or "").strip()
               for k, v in row.items()}
        if not row.get("code"):
            continue
        items.append(CatalogItem(
            code=row["code"].upper().replace("-", "").replace(" ", ""),
            name=row.get("name", row["code"]),
            price=float(row.get("price") or 0),
            size=(row.get("size") or "").upper(),
            stock=int(float(row.get("stock") or 0)),
        ))
    return items


_CODE_RE = re.compile(r"\b([A-Za-z]{1,3})[- ]?(\d{1,4})\b")
_QTY_RES = [
    re.compile(r"(\d+)\s*(?:pcs|pc|piece|pieces|ta|ti)\b|(\d+)\s*(?:টা|টি)", re.I),
    re.compile(r"[x×]\s*(\d+)\b", re.I),
    re.compile(r"\bqty[: ]*(\d+)\b", re.I),
]


def parse_comment(comment: str, known_codes: set) -> Tuple[str, str, int, str]:
    """Return (code, size, qty, intent) from one live comment."""
    text = _norm(comment)
    low = text.lower()
    code = ""
    for m in _CODE_RE.finditer(text):
        cand = (m.group(1) + m.group(2)).upper()
        if cand in known_codes or not code:
            code = cand
            if cand in known_codes:
                break
    size = ""
    for s in SIZES:
        if re.search(r"(?<![A-Za-z])" + s + r"(?![A-Za-z])", text, re.I):
            # avoid matching the letter inside the code itself
            if not code.startswith(s):
                size = s
                break
    if not size:
        m = re.search(r"size[: ]*(\d{2})\b", low)
        if m:
            size = m.group(1)
    qty = 1
    for rx in _QTY_RES:
        m = rx.search(text)
        if m:
            qty = max(1, int(next(g for g in m.groups() if g)))
            break
    if any(w in low for w in CANCEL_WORDS):
        intent = "cancel"
    elif not code:
        intent = "no_code"
    elif any(w in low for w in CLAIM_WORDS):
        intent = "claim"
    elif any(w in low for w in QUESTION_WORDS):
        intent = "question"
    else:
        intent = "claim"  # bare "W12 M" during a live is a claim
    return code, size, qty, intent


def parse_comments(text: str, known_codes: set) -> List[Claim]:
    claims = []
    for i, row in enumerate(csv.DictReader(io.StringIO(text)), start=1):
        row = {(k or "").strip().lower(): (v or "").strip()
               for k, v in row.items()}
        if not (row.get("buyer") or row.get("comment")):
            continue
        code, size, qty, intent = parse_comment(row.get("comment", ""),
                                                known_codes)
        claims.append(Claim(
            seq=i, time_raw=row.get("time", ""),
            when=parse_time(row.get("time", "")),
            buyer=row.get("buyer", "?"), comment=row.get("comment", ""),
            phone=row.get("phone", ""), zone=row.get("zone", "").lower(),
            confirmed=row.get("confirmed", "").lower() in
            ("yes", "y", "true", "1", "হ্যাঁ"),
            code=code, size=size, qty=qty, intent=intent,
        ))
    # FIFO by comment time; rows without a parseable time keep file order last
    claims.sort(key=lambda c: (c.when is None, c.when or datetime.max, c.seq))
    return claims


def allocate(catalog: List[CatalogItem], claims: List[Claim],
             now: Optional[datetime] = None, hold_minutes: int = 0,
             delivery_inside: float = 0.0,
             delivery_outside: float = 0.0) -> dict:
    by_code: Dict[str, List[CatalogItem]] = {}
    stock: Dict[Tuple[str, str], int] = {}
    for it in catalog:
        by_code.setdefault(it.code, []).append(it)
        stock[(it.code, it.size)] = stock.get((it.code, it.size), 0) + it.stock

    def resolve(claim: Claim) -> Optional[Tuple[str, str]]:
        """Map a claim to a stock key, or None with status set."""
        if claim.code not in by_code:
            claim.status = "unknown_code"
            return None
        sizes = [it.size for it in by_code[claim.code]]
        if claim.size and claim.size in sizes:
            return (claim.code, claim.size)
        if claim.size and "" in sizes:
            return (claim.code, "")
        if len(sizes) == 1:
            return (claim.code, sizes[0])
        if claim.size:
            claim.status = "unknown_code"
            claim.notes.append("size %s not in catalog for %s"
                               % (claim.size, claim.code))
            return None
        claim.status = "needs_size"
        claim.notes.append("ask size: " + "/".join(s for s in sizes if s))
        return None

    waitlist: List[Claim] = []

    def try_allocate(claim: Claim) -> None:
        key = resolve(claim)
        if key is None:
            return
        claim.size = key[1] or claim.size
        avail = stock.get(key, 0)
        take = min(avail, claim.qty - claim.allocated_qty)
        if take > 0:
            stock[key] = avail - take
            claim.allocated_qty += take
        if claim.allocated_qty >= claim.qty:
            claim.status = "allocated"
            if claim in waitlist:
                waitlist.remove(claim)
        elif claim.allocated_qty > 0:
            claim.status = "partial"
            if claim not in waitlist:
                waitlist.append(claim)
        else:
            claim.status = "waitlisted"
            if claim not in waitlist:
                waitlist.append(claim)

    def promote() -> None:
        for claim in list(waitlist):
            try_allocate(claim)

    def release(claim: Claim, status: str) -> None:
        if claim.allocated_qty:
            key = (claim.code, claim.size if (claim.code, claim.size) in stock
                   else "")
            stock[key] = stock.get(key, 0) + claim.allocated_qty
            claim.allocated_qty = 0
        claim.status = status
        if claim in waitlist:
            waitlist.remove(claim)

    seen: Dict[Tuple[str, str, str], Claim] = {}
    for claim in claims:
        if claim.intent in ("question", "no_code"):
            claim.status = claim.intent
            continue
        if claim.intent == "cancel":
            target = None
            for prev in reversed(claims):
                if (prev.seq < claim.seq and prev.buyer == claim.buyer
                        and prev.code == claim.code
                        and prev.status in ("allocated", "partial",
                                            "waitlisted")):
                    target = prev
                    break
            if target is not None:
                release(target, "cancelled")
                claim.status = "cancelled"
                claim.notes.append("cancelled claim #%d" % target.seq)
                promote()
            else:
                claim.status = "cancelled"
                claim.notes.append("no matching earlier claim to cancel")
            continue
        dup_key = (claim.buyer.lower(), claim.code, claim.size)
        if dup_key in seen:
            claim.notes.append("repeat claim by same buyer for %s %s"
                               % (claim.code, claim.size or "-"))
        seen[dup_key] = claim
        try_allocate(claim)

    # Hold expiry: unconfirmed allocations older than the hold window are
    # released and the waitlist is promoted in FIFO order.
    expired = []
    if now is not None and hold_minutes > 0:
        for claim in claims:
            if (claim.status in ("allocated", "partial") and not claim.confirmed
                    and claim.when is not None
                    and claim.when + timedelta(minutes=hold_minutes) < now):
                release(claim, "expired")
                expired.append(claim)
        if expired:
            promote()

    for pos, claim in enumerate(waitlist, start=1):
        claim.waitlist_pos = pos

    # Baskets per buyer (allocated pieces only)
    price_of = {(it.code, it.size): it.price for it in catalog}
    name_of = {it.code: it.name for it in catalog}
    baskets: Dict[str, dict] = {}
    for claim in claims:
        if claim.allocated_qty <= 0:
            continue
        b = baskets.setdefault(claim.buyer, {
            "buyer": claim.buyer, "phone_masked": mask_phone(claim.phone),
            "zone": claim.zone, "items": [], "subtotal": 0.0,
            "confirmed": True})
        unit = price_of.get((claim.code, claim.size),
                            price_of.get((claim.code, ""), 0.0))
        b["items"].append({"code": claim.code, "name": name_of.get(claim.code, ""),
                           "size": claim.size, "qty": claim.allocated_qty,
                           "unit_price": unit,
                           "line_total": round(unit * claim.allocated_qty, 2)})
        b["subtotal"] = round(b["subtotal"] + unit * claim.allocated_qty, 2)
        b["confirmed"] = b["confirmed"] and claim.confirmed
        if claim.zone:
            b["zone"] = claim.zone
    for b in baskets.values():
        b["delivery"] = (delivery_inside if b["zone"] == "inside"
                         else delivery_outside if b["zone"] == "outside"
                         else 0.0)
        b["total"] = round(b["subtotal"] + b["delivery"], 2)

    counts: Dict[str, int] = {}
    for claim in claims:
        counts[claim.status] = counts.get(claim.status, 0) + 1
    return {
        "claims": claims, "baskets": list(baskets.values()),
        "counts": counts, "remaining_stock":
        {"%s/%s" % (c, s or "-"): n for (c, s), n in sorted(stock.items())},
        "revenue_allocated": round(sum(b["subtotal"]
                                       for b in baskets.values()), 2),
        "revenue_confirmed": round(sum(b["subtotal"] for b in baskets.values()
                                       if b["confirmed"]), 2),
        "expired": len(expired),
    }


def draft_for_basket(b: dict, lang: str = "en") -> str:
    lines = ", ".join("%s%s x%d" % (i["code"],
                                    (" " + i["size"]) if i["size"] else "",
                                    i["qty"]) for i in b["items"])
    if lang == "bn":
        return ("আসসালামু আলাইকুম %s, লাইভ থেকে আপনার অর্ডার: %s। "
                "মোট %s টাকা (ডেলিভারিসহ %s টাকা)। নাম, মোবাইল নম্বর আর "
                "ঠিকানা পাঠালে কনফার্ম করে দিচ্ছি।"
                % (b["buyer"], lines, _tk(b["subtotal"]), _tk(b["total"])))
    return ("Assalamu alaikum %s, your live order: %s. Subtotal Tk %s, "
            "total with delivery Tk %s. Please send name, mobile number "
            "and address to confirm."
            % (b["buyer"], lines, _tk(b["subtotal"]), _tk(b["total"])))


def _tk(v: float) -> str:
    return ("%d" % v) if float(v).is_integer() else ("%.2f" % v)


def render_text(result: dict, lang: str = "en") -> str:
    bn = lang == "bn"
    out = ["লাইভ সেল কিউ — ফলাফল" if bn else "Live Sale Queue — result", ""]
    c = result["counts"]
    out.append(("বরাদ্দ %d · অপেক্ষা %d · আংশিক %d · সাইজ দরকার %d · "
                "অজানা কোড %d · বাতিল %d · মেয়াদ শেষ %d"
                if bn else
                "allocated %d · waitlisted %d · partial %d · needs_size %d · "
                "unknown_code %d · cancelled %d · expired %d")
               % (c.get("allocated", 0), c.get("waitlisted", 0),
                  c.get("partial", 0), c.get("needs_size", 0),
                  c.get("unknown_code", 0), c.get("cancelled", 0),
                  c.get("expired", 0)))
    out.append(("বরাদ্দকৃত বিক্রি %s টাকা (কনফার্ম %s টাকা)"
                if bn else "Allocated sales Tk %s (confirmed Tk %s)")
               % (_tk(result["revenue_allocated"]),
                  _tk(result["revenue_confirmed"])))
    out += ["", "ক্রেতার ঝুড়ি:" if bn else "Buyer baskets:"]
    for b in result["baskets"]:
        out.append("- %s%s: Tk %s + delivery Tk %s = Tk %s%s"
                   % (b["buyer"],
                      (" (" + b["phone_masked"] + ")") if b["phone_masked"] else "",
                      _tk(b["subtotal"]), _tk(b["delivery"]), _tk(b["total"]),
                      "" if b["confirmed"] else " [unconfirmed]"))
        out.append("  " + draft_for_basket(b, lang))
    pending = [cl for cl in result["claims"]
               if cl.status in ("waitlisted", "partial", "needs_size",
                                "unknown_code")]
    if pending:
        out += ["", "অপেক্ষা / ব্যবস্থা দরকার:" if bn else "Waitlist / action needed:"]
        for cl in pending:
            out.append("- #%d %s %s %s x%d -> %s%s%s"
                       % (cl.seq, cl.buyer, cl.code or "?", cl.size or "-",
                          cl.qty, cl.status,
                          (" (wait #%d)" % cl.waitlist_pos) if cl.waitlist_pos else "",
                          ("; " + "; ".join(cl.notes)) if cl.notes else ""))
    out += ["", ("বাকি স্টক: " if bn else "Remaining stock: ")
            + ", ".join("%s=%d" % kv for kv in result["remaining_stock"].items())]
    return "\n".join(out) + "\n"


def to_jsonable(result: dict) -> dict:
    return {
        "counts": result["counts"],
        "revenue_allocated": result["revenue_allocated"],
        "revenue_confirmed": result["revenue_confirmed"],
        "remaining_stock": result["remaining_stock"],
        "baskets": result["baskets"],
        "claims": [{
            "seq": c.seq, "time": c.time_raw, "buyer": c.buyer,
            "comment": c.comment, "code": c.code, "size": c.size,
            "qty": c.qty, "intent": c.intent, "status": c.status,
            "allocated_qty": c.allocated_qty,
            "waitlist_pos": c.waitlist_pos, "confirmed": c.confirmed,
            "phone_masked": mask_phone(c.phone), "notes": c.notes,
        } for c in result["claims"]],
    }


DEMO_CATALOG = """code,name,price,size,stock
W12,Printed kurti,1250,S,2
W12,Printed kurti,1250,M,2
W12,Printed kurti,1250,L,1
S07,Silk saree,2450,,1
R03,Stone ring,650,,3
"""

DEMO_COMMENTS = """time,buyer,comment,phone,zone,confirmed
2026-12-21 20:01,Nadia,W12 M done,01710000001,inside,yes
2026-12-21 20:02,Ruma,W12 M ami nibo 2ta,01710000002,outside,no
2026-12-21 20:03,Sharmin,S07 done,01710000003,inside,yes
2026-12-21 20:04,Tania,S07 done,01710000004,outside,no
2026-12-21 20:05,Farhana,W12 dam koto?,01710000005,inside,no
2026-12-21 20:06,Mitu,W12 done,01710000006,inside,no
2026-12-21 20:07,Nadia,R03 x2 done,01710000001,inside,yes
2026-12-21 20:08,Sharmin,S07 cancel,01710000003,inside,no
"""
