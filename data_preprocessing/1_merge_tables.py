#!/usr/bin/env python3
"""Join personal, health and dietary tables, retaining matching IDs only."""
import argparse
from pathlib import Path
from preprocessing_utils import HERE, read_rows, join_rows, write_rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for kind in ('personal','health','diet'):
        parser.add_argument(f'--{kind}-input',type=Path,default=HERE/f'{kind}_5_cases.csv')
    parser.add_argument('--output',type=Path,default=HERE/'1_merged.csv')
    args=parser.parse_args()
    tables=[read_rows(getattr(args,f'{kind}_input')) for kind in ('personal','health','diet')]
    rows=join_rows(*tables)
    write_rows(args.output,rows.values())
    print(f'Saved {len(rows)} matched participants to {args.output}')


if __name__=='__main__':
    main()
