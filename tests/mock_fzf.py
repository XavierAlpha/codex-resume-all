#!/usr/bin/env python3
import os
import sys
rows = sys.stdin.read().splitlines()[1:]
mode = os.environ.get('CR_TEST_FZF', '')
if mode == 'cancel': sys.exit(130)
if mode == 'error': sys.exit(2)
if mode == 'bad': print('invalid\tselection'); sys.exit(0)
if rows: print(rows[0])
else: sys.exit(1)
