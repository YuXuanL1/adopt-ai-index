"""Batch-classify Part 2 AI passages with CSV-backed Person C rules.

Usage:
    python src/part3_classify_batch.py --limit 10
    python src/part3_classify_batch.py --input outputs/part3/ai_passages.csv

Requires GEMINI_API_KEY (default) or OPENAI_API_KEY and pip install openai. Never overwrites an
existing output unless --overwrite is explicitly passed. Duplicates are skipped.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from part3_classify_passage import ROOT, Rules, classify_with_openai, coding_sheet_fields

OUTPUT_COLS = [
    'passage_id', 'firm_id', 'quarter', 'form', 'status',
    'category', 'framing', 'specificity', 'evidence_quote', 'coder_notes', 'error',
]


def read_passages(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f'Passages not found: {path}. Run part2_extract_ai_passages.py first.')
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not {'passage_id', 'text', 'dup_of'} <= set(reader.fieldnames or []):
            raise ValueError('Input must have passage_id, text and dup_of columns')
        return list(reader)


def process_rows(rows, predict, *, limit=None):
    """predict(text) -> validated classification. Inject a fake predictor for offline tests."""
    out = []
    for row in rows:
        if row.get('dup_of', '').strip():
            continue
        if limit is not None and len(out) >= limit:
            break
        base = {k: row.get(k, '') for k in ('passage_id', 'firm_id', 'quarter', 'form')}
        if not row.get('text', '').strip():
            out.append({**base, 'status': 'error', 'error': 'Empty passage'})
            continue
        try:
            classification = coding_sheet_fields(predict(row['text']))
            out.append({**base, 'status': 'classified', **classification, 'error': ''})
        except Exception as exc:
            # Preserve error for human review without inserting fake classifications.
            out.append({**base, 'status': 'needs_review', 'error': str(exc)})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--input', type=Path, default=ROOT / 'outputs/part2/ai_passages.csv')
    ap.add_argument('--output', type=Path, default=ROOT / 'outputs/part3/ai_classifications.csv')
    ap.add_argument('--limit', type=int, default=None, help='pilot test count before full run')
    ap.add_argument('--provider', choices=('gemini', 'openai'), default='gemini')
    ap.add_argument('--model', default=None, help='provider default: gemini-3.5-flash-lite or gpt-4.1-mini')
    ap.add_argument('--overwrite', action='store_true')
    args = ap.parse_args()
    if args.limit is not None and args.limit <= 0:
        ap.error('--limit must be positive')
    if args.output.exists() and not args.overwrite:
        ap.error(f'{args.output} already exists; pass --overwrite to replace it')
    rules = Rules.load()
    rows = read_passages(args.input)
    results = process_rows(rows, lambda text: classify_with_openai(text, model=args.model, rules=rules, provider=args.provider), limit=args.limit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLS, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(results)
    n_good = sum(r['status'] == 'classified' for r in results)
    print(f'Wrote {len(results)} unique passages to {args.output} ({n_good} classified; {len(results)-n_good} need review)')

if __name__ == '__main__':
    main()
