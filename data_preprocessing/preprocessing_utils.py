#!/usr/bin/env python3
"""Join personal, health and dietary CSV tables by ID and create text cases."""
import csv
import re
from collections import OrderedDict
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASIC_COLUMNS={
    'Sex':'n_31','Age':'n_21022','Ethnic background':'n_21000',
    'Qualifications':'n_6138','Townsend deprivation index at recruitment':'n_189',
    'Sleep duration':'n_1160','Smoking status':'n_20116'}
HEALTH_UNITS={
    'Waist circumference':'cm','Hip circumference':'cm','Whole body fat mass':'kg',
    'Diastolic blood pressure':'mmHg','Systolic blood pressure':'mmHg',
    'Albumin':'g/L','Alanine aminotransferase':'U/L','Cholesterol':'mmol/L',
    'Creatinine':'umol/L','C-reactive protein':'mg/L','Glucose':'mmol/L',
    'Glycated haemoglobin (HbA1c)':'mmol/mol','HDL cholesterol':'mmol/L',
    'LDL direct':'mmol/L','Lipoprotein A':'nmol/L','Triglycerides':'mmol/L',
    'Urate':'umol/L','Vitamin D':'nmol/L'}


def is_missing(value):
    return value is None or str(value).strip().lower() in ('','nan','null','none')


def numeric_text(value):
    return 'nan' if is_missing(value) else str(float(value))


def identifier(value):
    return re.sub(r'\.0+$','',str(value).strip())


def make_case(row,schema):
    basic=[]
    for field in schema['basic_order']:
        column=BASIC_COLUMNS.get(field,field);value=row[column]
        if field in schema['basic_category_maps']:
            value='Unknown' if is_missing(value) else str(value)
        elif value in schema.get('basic_special_value_maps', {}).get(field, {}).values():
            value=str(value)
        elif field in BASIC_COLUMNS:value=numeric_text(value)
        else:value='nan' if is_missing(value) else str(value)
        basic.append(f'{field}: {value}')

    family=[f'{field}: {row[field]}' for field in schema['family_order'] if not is_missing(row[field])]
    dietary_groups=OrderedDict()
    for field in schema['diet_fields']:
        name=field['name'];value=row[name]
        if is_missing(value):continue
        dietary_groups.setdefault(field['category'],[]).append(f'{name}: {value}')

    sections=['[Basic information]\n'+'\n'.join(basic)]
    if family:sections.append('[Family history]\n'+'\n'.join(family))
    if dietary_groups:
        sections.append('\n\n'.join(f'[{category}]\n'+'\n'.join(lines) for category,lines in dietary_groups.items()))
    health=', '.join(f'{field}:{numeric_text(row[field])} {unit}' for field,unit in HEALTH_UNITS.items())+'.'
    sections.append('[health information]\n'+health)
    return '\n'.join(sections)


def read_rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=csv.reader(f)
        headers=[re.sub(r'^\d+(?:\(\d+\))?,','',v) for v in next(rows)]
        if len(headers)!=len(set(headers)):raise ValueError('Duplicate column names after removing numeric prefixes')
        if 'n_eid' not in headers:raise ValueError(f'{path}: missing n_eid column')
        records={}
        for cells in rows:
            if all(is_missing(v) for v in cells):continue
            if len(cells)!=len(headers):raise ValueError(f'{path}: row has a different number of columns than the header')
            row=dict(zip(headers,cells))
            if is_missing(row.get('n_eid')):raise ValueError('Missing n_eid')
            key=identifier(row['n_eid'])
            if key in records:raise ValueError(f'{path}: duplicate n_eid: {key}')
            records[key]=row
    return records


def join_rows(personal,health,diet):
    joined={}
    for key,row in personal.items():
        if key not in health or key not in diet:
            continue
        combined=dict(row)
        combined["n_eid"]=key
        for other in (health[key],diet[key]):
            overlap=(set(combined)&set(other))-{'n_eid'}
            if overlap:raise ValueError(f'Columns appear in more than one input file: {sorted(overlap)}')
            combined.update(other)
        joined[key]=combined
    return joined



def write_rows(path, rows):
    rows=list(rows)
    if not rows:
        raise ValueError('No matching participants to write')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
