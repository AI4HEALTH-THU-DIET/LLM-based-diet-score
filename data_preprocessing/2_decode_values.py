#!/usr/bin/env python3
"""Decode personal-information codes and optional dietary codes."""
import argparse
import csv
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from preprocessing_utils import HERE, BASIC_COLUMNS, read_rows, write_rows, is_missing


def code_key(value):
    value=str(value).strip()
    try:
        number=Decimal(value)
        if number.is_finite() and number==number.to_integral_value():
            return str(int(number))
    except InvalidOperation:
        pass
    return value


def decode(rows,schema,codebook=None):
    maps={BASIC_COLUMNS[name]:mapping for name,mapping in schema['basic_category_maps'].items()}
    maps.update({BASIC_COLUMNS[name]: mapping
                 for name, mapping in schema.get('basic_special_value_maps', {}).items()})
    if codebook:
        fields={field['field_id']:field['name'] for field in schema['diet_fields']}
        with codebook.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            required={'field_id','Coding','Meaning'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError('Codebook requires field_id, Coding and Meaning columns')
            for entry in reader:
                field=fields.get(code_key(entry['field_id']))
                if not field or is_missing(entry['Coding']) or is_missing(entry['Meaning']):
                    continue
                mapping=maps.setdefault(field,{})
                key=code_key(entry['Coding'])
                if key in mapping and mapping[key]!=entry['Meaning']:
                    raise ValueError(f'Conflicting codebook entries: {field}, {key}')
                mapping[key]=entry['Meaning']
    for row in rows.values():
        for field,mapping in maps.items():
            value=row[field]
            if not is_missing(value):
                row[field]=mapping.get(code_key(value),value)
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=HERE/'1_merged.csv')
    parser.add_argument('--schema',type=Path,default=HERE/'schema.json')
    parser.add_argument('--codebook',type=Path,help='Optional dietary dictionary CSV: field_id,Coding,Meaning')
    parser.add_argument('--output',type=Path,default=HERE/'2_decoded.csv')
    args=parser.parse_args()
    schema=json.loads(args.schema.read_text(encoding='utf-8'))
    rows=decode(read_rows(args.input),schema,args.codebook)
    write_rows(args.output,rows.values())
    print(f'Saved {len(rows)} decoded participants to {args.output}')


if __name__=='__main__':
    main()
