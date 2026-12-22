<p align="center"><img src="assets/banner.svg" alt="live-sale-queue banner" width="900"></p>

<h1 align="center">live-sale-queue</h1>

<p align="center"><strong>Fair first-come-first-served allocation of Facebook-Live code claims for Bangladesh F-commerce — who got the piece, who is waitlisted, and what each buyer owes.</strong></p>

<p align="center">
<a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-gold.svg" alt="License: MIT"></a>
<a href="https://github.com/abusamet/live-sale-queue/actions/workflows/ci.yml"><img src="https://img.shields.io/badge/CI-GitHub%20Actions-navy.svg" alt="CI"></a>
<img src="https://img.shields.io/badge/Version-0.1.0-blue.svg" alt="Version 0.1.0">
<img src="https://img.shields.io/badge/Python-3.9%2B-blue.svg" alt="Python 3.9+">
<img src="https://img.shields.io/badge/PRs-Welcome-brightgreen.svg" alt="PRs Welcome">
</p>

## Why This Exists

For many Bangladeshi sellers a weekly Facebook Live brings more orders in an hour than a week of posts. Items are shown by short code ("W12 M"), buyers claim in fast-scrolling comments, and the weak point is the hour after the live: a hundred comments to turn into confirmed orders, limited pieces promised to two people, waitlisted buyers forgotten, and unconfirmed holds blocking stock. Guides for BD live selling all say the same thing — first come, first served by comment time, confirm in Messenger, keep a sheet — but the sheet is manual and disputes start when two buyers both heard "yours".

`live-sale-queue` is that sheet, made fair and automatic. Feed it your own catalog CSV and your comment CSV (exported or typed by your helper); it parses Bangla, Banglish and English claims, allocates strictly by comment time, promotes the waitlist when someone cancels or a hold expires, and prints each buyer's basket with a ready-to-send confirmation draft. It is fully offline: no scraping, no platform API, no invented prices — every price, stock count and delivery charge comes from your files.

## Key Features

- **Bangla / Banglish / English claim parsing** — `W12 M done`, `W12 M ami nibo 2ta`, `S07 আমি নিবো ২টা`, `R03 x2`, dashed codes (`W-12`), Bangla digits.
- **Intent detection** — claims vs cancellations (`cancel`, `বাতিল`) vs price questions (`dam koto?` never reserves stock) vs no-code chatter.
- **Strict FIFO allocation** by comment time, per code + size, with **partial allocation** when only part of a quantity remains.
- **Waitlist with positions**, automatically **promoted** when a buyer cancels or an unconfirmed hold expires.
- **Hold expiry** — release unconfirmed allocations after your window (`--hold-minutes`); confirmed orders never expire.
- **Needs-size and unknown-code queues** — a size-less claim on a multi-size item asks instead of guessing.
- **Buyer baskets** merging repeat claims, with subtotal + your inside/outside-Dhaka delivery charges and total; phone numbers masked in reports.
- **Ready-to-send drafts** in English or Bangla (`--format bn`), JSON output, allocations CSV, and `--strict` exit code for scripts.
- **Zero dependencies** — Python 3.9+ standard library only, 22 tests, CI on 3.9/3.11/3.12.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="live-sale-queue architecture" width="900"></p>

Catalog + comment CSVs → claim parser (code, size, quantity, intent) → FIFO allocator (stock per code+size, waitlist, cancel/expiry promotion) → buyer baskets, waitlist/action list, EN/BN drafts, JSON and allocations CSV.

## Quick Start

```bash
git clone https://github.com/abusamet/live-sale-queue.git
cd live-sale-queue
PYTHONPATH=src python3 -m live_sale_queue demo --delivery-inside 80 --delivery-outside 130
```

Expected output (abridged, verified against this code):

```text
Live Sale Queue — result

allocated 3 · waitlisted 0 · partial 1 · needs_size 1 · unknown_code 0 · cancelled 2 · expired 0
Allocated sales Tk 6250 (confirmed Tk 2550)

Buyer baskets:
- Nadia (017***001): Tk 2550 + delivery Tk 80 = Tk 2630
- Ruma (017***002): Tk 1250 + delivery Tk 130 = Tk 1380 [unconfirmed]
- Tania (017***004): Tk 2450 + delivery Tk 130 = Tk 2580 [unconfirmed]
```

In the demo, Ruma asked for 2 pieces of `W12 M` when only 1 remained (partial + waitlist #1), Mitu claimed `W12` without a size (needs-size queue), and Sharmin's cancellation promoted Tania from the waitlist to the only `S07` saree.

Run on your own live:

```bash
PYTHONPATH=src python3 -m live_sale_queue run examples/catalog.csv examples/comments.csv \
  --delivery-inside 80 --delivery-outside 130 --allocations-csv allocations.csv

# After your confirmation window, release unconfirmed holds and promote the waitlist:
PYTHONPATH=src python3 -m live_sale_queue run examples/catalog.csv examples/comments.csv \
  --now "2026-12-21 23:00" --hold-minutes 120 --format bn
```

Input formats — `catalog.csv`: `code,name,price,size,stock` (one row per size; blank size = one-size). `comments.csv`: `time,buyer,comment,phone,zone,confirmed` (zone is `inside`/`outside`; only `time`, `buyer`, `comment` are essential). See `examples/`.

Run the tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Agentic Prompts & Automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — a ready-to-use system prompt for an AI assistant that runs a fair live queue: FIFO only, never invent prices/stock, ask for missing sizes, honest waitlist positions, reply in the buyer's language.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — the after-every-live workflow: prepare CSVs, allocate, send basket drafts, re-run after the hold window to promote the waitlist, work the action list.

## Honest Limitations

- It processes comment lists you already have (export or helper-typed). It does **not** scrape Facebook, read live comments in real time, or send messages — that keeps it inside platform rules and fully offline.
- Fairness is only as good as your comment times; keep them when you export or type the list.
- Name matching for cancellations/repeat claims is exact-buyer-string based; the same person under two profile names looks like two buyers.
- Delivery charges, hold windows and prices are yours to supply; the tool never invents them.

## Roadmap

- Optional per-buyer claim cap for flash pieces.
- Size synonyms from measurement comments (e.g. "42 size" → L) with seller-defined mapping.
- A printable packing list grouped by courier zone.

## Contributing

Issues and PRs are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Please use fictional names/numbers in examples and add a test for every new parsing rule.

## License

MIT — Copyright (c) 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
