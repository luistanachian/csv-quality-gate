# Catalog Quality Gate
**AI-assisted demonstration • synthetic data**

![Demonstration overview](portfolio.png)

A small offline Python command-line utility for normalizing and validating a product catalog before import. All records are fictional and the demonstration uses no client or production data.

## Run
Requirements: Python 3.10+; no external dependencies or network calls.

```sh
python clean_catalog.py input/catalog.csv --out output
python -m unittest discover -s tests -v
```

The input header must be `sku,name,price,stock,status`. The source is not modified.

## Rules
- SKU: case-insensitive identifier, 2–32 characters, ASCII letters/digits/hyphens, starting alphanumeric.
- Names: required, at most 100 characters; reject common spreadsheet formula prefixes.
- Price: finite, nonnegative, up to one million, no fractions smaller than a cent; format as two decimals.
- Stock: nonnegative integer up to one million; normalize leading zeros.
- Status: active or inactive, case-insensitive; surrounding whitespace is trimmed.
- Exact normalized duplicates: accept the first record; reject subsequent copies with source record numbers.
- Conflicting duplicates or a valid SKU paired with an invalid duplicate: quarantine the entire group, never select a price or stock arbitrarily.
- Malformed headers or record shapes abort before output generation. The demo is suitable for small/medium batches; it groups records in memory and does not provide transactional file writes. Run into a fresh output directory to avoid stale files after a failed run.
- Rejected text is prefixed with an apostrophe when a spreadsheet might interpret it as a formula. Inspect the original input for exact raw values.

## Verified demonstration
24 input records reconcile to 16 accepted and 8 rejected; 5 accepted records required normalization. Rejections: 2 conflicting duplicate records, 1 exact duplicate record, and one each for invalid SKU, name, price, stock and status.

Outputs:
- `accepted.csv` — validated normalized records.
- `rejected.csv` — audit records with source row (logical CSV record number, header = 1) and reason codes.
- `summary.json` — counts and rejection reasons (multiple reasons can apply to one record).

This sample is a demonstrator, not a finished production ingestion service. Tests cover CLI execution, counts and normalization, conflicting duplicates, formula-like values, decimal validation and malformed-input handling.
