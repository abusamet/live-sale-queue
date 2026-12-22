# Automation workflow — after every live

1. Export or type the live comments into `comments.csv`
   (time, buyer, comment, phone, zone, confirmed). Keep comment times —
   fairness depends on them.
2. Keep `catalog.csv` current before the live (code, name, price, size,
   stock). One row per size.
3. Run:
   `live-sale-queue run catalog.csv comments.csv --delivery-inside 80 --delivery-outside 130 --allocations-csv allocations.csv`
   (use your own delivery charges).
4. Send each buyer their basket draft from the report. Mark `confirmed=yes`
   in the CSV as buyers confirm name/number/address.
5. After your hold window (e.g. 2 hours), re-run with
   `--now "YYYY-MM-DD HH:MM" --hold-minutes 120` to release unconfirmed
   holds and promote the waitlist. Message promoted buyers first.
6. Work the "Waitlist / action needed" list: ask sizes, fix unknown codes,
   tell waitlisted buyers their position.
7. Use `--strict` in scripts/CI so an unresolved queue exits non-zero.
8. Never scrape Facebook or automate comments/messages against platform
   rules — this tool only processes lists you already have.
