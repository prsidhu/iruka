# Second example: invoices

The same scorer on a domain with no intents and no safety block: vendors, line items, totals, due
dates. All invented.

```bash
iruka check --domain domain.json --gold gold.jsonl
iruka score --domain domain.json --gold gold.jsonl --pred pred.jsonl
```

What it shows:

- A vendor vocabulary ("ACME" = "Acme Corporation", "Ltd." ignored).
- Numeric and date attributes as part of the strict match: a unit price in place of a line total and
  a month in place of a due date are both `wrong_attribute`, counted by field.
- `currency` as a non-strict attribute: watched, not in the headline.
