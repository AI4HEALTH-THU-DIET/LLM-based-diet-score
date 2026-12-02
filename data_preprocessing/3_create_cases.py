#!/usr/bin/env python3
"""Group decoded fields and generate participant text cases."""
import argparse
import json
from pathlib import Path
from preprocessing_utils import HERE, read_rows, write_rows, make_case


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=HERE/'2_decoded.csv')
    parser.add_argument('--schema',type=Path,default=HERE/'schema.json')
    parser.add_argument('--output',type=Path,default=HERE/'cases.csv')
    args=parser.parse_args()
    schema=json.loads(args.schema.read_text(encoding='utf-8'))
    rows=read_rows(args.input)
    write_rows(args.output,({'n_eid':key,'Combined Text':make_case(row,schema)} for key,row in rows.items()))
    print(f'Saved {len(rows)} text cases to {args.output}')


if __name__=='__main__':
    main()
