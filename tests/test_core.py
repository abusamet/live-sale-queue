# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from live_sale_queue.core import (DEMO_CATALOG, DEMO_COMMENTS, allocate,
    mask_phone, parse_catalog, parse_comment, parse_comments, parse_time,
    render_text, to_jsonable)

CAT = "code,name,price,size,stock\nW12,Kurti,1250,S,1\nW12,Kurti,1250,M,1\nS07,Saree,2450,,1\n"
def run(comments, **kw):
    cat = parse_catalog(CAT)
    return allocate(cat, parse_comments(comments, {i.code for i in cat}), **kw)
HDR = "time,buyer,comment,phone,zone,confirmed\n"

class ParseTests(unittest.TestCase):
    def test_bare_code_size_is_claim(self):
        self.assertEqual(parse_comment("W12 M", {"W12"}), ("W12","M",1,"claim"))
    def test_banglish_qty_ta(self):
        self.assertEqual(parse_comment("W12 M ami nibo 2ta", {"W12"})[2], 2)
    def test_bangla_digits_and_words(self):
        code,size,qty,intent = parse_comment("S07 \u0986\u09ae\u09bf \u09a8\u09bf\u09ac\u09cb \u09e8\u099f\u09be", {"S07"})
        self.assertEqual((code,qty,intent), ("S07",2,"claim"))
    def test_question_not_claim(self):
        self.assertEqual(parse_comment("W12 dam koto?", {"W12"})[3], "question")
    def test_cancel_words(self):
        self.assertEqual(parse_comment("S07 cancel", {"S07"})[3], "cancel")
        self.assertEqual(parse_comment("S07 \u09ac\u09be\u09a4\u09bf\u09b2", {"S07"})[3], "cancel")
    def test_x_qty(self):
        self.assertEqual(parse_comment("R03 x3 done", {"R03"})[2], 3)
    def test_dashed_code(self):
        self.assertEqual(parse_comment("W-12 M done", {"W12"})[0], "W12")
    def test_no_code(self):
        self.assertEqual(parse_comment("apu sundor!", {"W12"})[3], "no_code")
    def test_mask_phone(self):
        self.assertEqual(mask_phone("01710000001"), "017***001")
        self.assertEqual(mask_phone(""), "")
    def test_parse_time(self):
        self.assertIsNotNone(parse_time("2026-12-21 20:01"))
        self.assertIsNone(parse_time("soon"))

class AllocateTests(unittest.TestCase):
    def test_first_come_wins_waitlist_second(self):
        r = run(HDR+"2026-12-21 20:01,A,S07 done,,inside,yes\n2026-12-21 20:02,B,S07 done,,inside,no\n")
        st = {c.buyer:c.status for c in r["claims"]}
        self.assertEqual(st, {"A":"allocated","B":"waitlisted"})
        self.assertEqual(r["claims"][1].waitlist_pos, 1)
    def test_out_of_order_rows_sorted_by_time(self):
        r = run(HDR+"2026-12-21 20:02,B,S07 done,,inside,no\n2026-12-21 20:01,A,S07 done,,inside,yes\n")
        st = {c.buyer:c.status for c in r["claims"]}
        self.assertEqual(st["A"], "allocated")
    def test_cancel_promotes_waitlist(self):
        r = run(HDR+"2026-12-21 20:01,A,S07 done,,inside,yes\n2026-12-21 20:02,B,S07 done,,inside,no\n2026-12-21 20:03,A,S07 cancel,,inside,no\n")
        st = {c.buyer:c.status for c in r["claims"] if c.intent=="claim"}
        self.assertEqual(st, {"A":"cancelled","B":"allocated"})
    def test_needs_size_when_multiple_sizes(self):
        r = run(HDR+"2026-12-21 20:01,A,W12 done,,inside,no\n")
        self.assertEqual(r["claims"][0].status, "needs_size")
    def test_unknown_code_and_size(self):
        r = run(HDR+"2026-12-21 20:01,A,Z99 done,,inside,no\n2026-12-21 20:02,B,W12 XL done,,inside,no\n")
        self.assertEqual([c.status for c in r["claims"]], ["unknown_code","unknown_code"])
    def test_partial_allocation(self):
        r = run(HDR+"2026-12-21 20:01,A,W12 M 3ta nibo,,inside,no\n")
        self.assertEqual((r["claims"][0].status, r["claims"][0].allocated_qty), ("partial",1))
    def test_hold_expiry_promotes_waitlist(self):
        r = run(HDR+"2026-12-21 20:01,A,S07 done,,inside,no\n2026-12-21 20:02,B,S07 done,,inside,yes\n",
                now=parse_time("2026-12-21 23:00"), hold_minutes=120)
        st = {c.buyer:c.status for c in r["claims"]}
        self.assertEqual(st, {"A":"expired","B":"allocated"})
    def test_confirmed_hold_never_expires(self):
        r = run(HDR+"2026-12-21 20:01,A,S07 done,,inside,yes\n",
                now=parse_time("2026-12-22 23:00"), hold_minutes=60)
        self.assertEqual(r["claims"][0].status, "allocated")
    def test_basket_totals_with_delivery(self):
        r = run(HDR+"2026-12-21 20:01,A,W12 M done,01710000001,outside,yes\n",
                delivery_inside=80, delivery_outside=130)
        b = r["baskets"][0]
        self.assertEqual((b["subtotal"], b["delivery"], b["total"]), (1250,130,1380))
        self.assertEqual(b["phone_masked"], "017***001")
    def test_repeat_claim_flagged(self):
        r = run(HDR+"2026-12-21 20:01,A,W12 M done,,inside,yes\n2026-12-21 20:02,A,W12 M done,,inside,yes\n")
        self.assertTrue(any("repeat claim" in n for n in r["claims"][1].notes))
    def test_question_ignored(self):
        r = run(HDR+"2026-12-21 20:01,A,W12 dam koto?,,inside,no\n")
        self.assertEqual(r["claims"][0].status, "question")
        self.assertEqual(r["baskets"], [])
    def test_demo_end_to_end(self):
        cat = parse_catalog(DEMO_CATALOG)
        r = allocate(cat, parse_comments(DEMO_COMMENTS, {i.code for i in cat}),
                     delivery_inside=80, delivery_outside=130)
        self.assertEqual(r["revenue_allocated"], 6250)
        self.assertEqual(r["counts"].get("needs_size"), 1)
        self.assertIn("Tania", render_text(r))
        self.assertIn("\u09b2\u09be\u0987\u09ad", render_text(r, "bn"))
        self.assertEqual(to_jsonable(r)["remaining_stock"]["S07/-"], 0)

if __name__ == "__main__":
    unittest.main()
