#!/usr/bin/env python3
"""Run the three CSV-to-text preprocessing steps."""
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent

if __name__=='__main__':
    for script in ('1_merge_tables.py','2_decode_values.py','3_create_cases.py'):
        subprocess.run([sys.executable,str(HERE/script)],check=True)
