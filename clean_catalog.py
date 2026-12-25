"""Validate and normalize a CSV catalog, with conservative duplicate handling."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

FIELDS = ('sku', 'name', 'price', 'stock', 'status')
REJECT_FIELDS = ('source_row', 'reason', *FIELDS)

def normalize(raw):
    sku, name, price, stock, status = (raw[k].strip() for k in FIELDS)
    sku, status = sku.upper(), status.lower()
    errors = []
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9-]{1,31}', sku):
        errors.append('invalid_sku')
    if not name or len(name) > 100 or name.startswith(('=', '+', '-', '@')):
        errors.append('invalid_name')
    try:
        amount = Decimal(price)
        if not amount.is_finite() or not 0 <= amount <= 1000000 or amount != amount.quantize(Decimal('.01')):
            raise ValueError
        price = format(amount.quantize(Decimal('.01')), 'f')
        if amount == 0:
            price = '0.00'
    except (InvalidOperation, ValueError):
        errors.append('invalid_price')
    if not re.fullmatch(r'[0-9]{1,7}', stock) or int(stock) > 1000000:
        errors.append('invalid_stock')
    else:
        stock = str(int(stock))
    if status not in {'active', 'inactive'}:
        errors.append('invalid_status')
    return dict(zip(FIELDS, (sku, name, price, stock, status))), errors

def spreadsheet_safe(value):
    # Raw rejected values remain in the original input; prefix risky CSV cells.
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')) else value

def clean(source, destination):
    valid, rejected, groups = [], [], defaultdict(list)
    count = 0
    with source.open(newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle, strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError('Expected header: ' + ','.join(FIELDS))
        for row in reader:
            count += 1
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f'Malformed record {count + 1}; input aborted')
            # source_row is logical CSV record number, including header.
            item, errors = normalize(row)
            entry = (count + 1, row, item)
            sku = item['sku']
            if re.fullmatch(r'[A-Z0-9][A-Z0-9-]{1,31}', sku):
                groups[sku].append((entry, errors))
            else:
                rejected.append((entry, errors))
    for group in groups.values():
        distinct = {tuple(entry[2].values()) for entry, errors in group if not errors}
        any_invalid = any(errors for _, errors in group)
        # Never accept one SKU when another row gives a conflicting value
        # or contains invalid data; do not guess which row is authoritative.
        if len(group) > 1 and (len(distinct) > 1 or any_invalid):
            rejected.extend((entry, ['duplicate_conflict', *errors]) for entry, errors in group)
            continue
        for i, (entry, errors) in enumerate(group):
            if errors:
                rejected.append((entry, errors))
            elif i:
                rejected.append((entry, ['duplicate_exact']))
            else:
                valid.append(entry)
    valid.sort(key=lambda v: v[0])
    rejected.sort(key=lambda v: v[0][0])
    counts = Counter(e for _, errors in rejected for e in errors)
    stats = dict(input_records=count, accepted_records=len(valid),
                 rejected_records=len(rejected),
                 normalized_accepted=sum(raw != item for _, raw, item in valid),
                 rejection_reasons=dict(sorted(counts.items())))
    assert count == len(valid) + len(rejected)
    destination.mkdir(parents=True, exist_ok=True)
    def write(name, fields, rows):
        with (destination / name).open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fields)
            writer.writeheader()
            writer.writerows(rows)
    write('accepted.csv', FIELDS, [item for _, _, item in valid])
    write('rejected.csv', REJECT_FIELDS, [
        {'source_row': line, 'reason': ';'.join(errors),
         **{k: spreadsheet_safe(v) for k, v in raw.items()}}
        for (line, raw, _), errors in rejected])
    (destination / 'summary.json').write_text(json.dumps(stats, indent=2) + '\n', encoding='utf-8')
    return stats

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    outputs = [args.out / name for name in ('accepted.csv','rejected.csv','summary.json')]
    if args.input.resolve() in [file.resolve() for file in outputs]:
        parser.exit(2, 'Input must not overlap outputs.\n')
    try:
        print(json.dumps(clean(args.input, args.out), indent=2))
    except (ValueError, csv.Error, OSError) as exc:
        parser.exit(2, f'Error: {exc}\n')

if __name__ == '__main__':
    main()
