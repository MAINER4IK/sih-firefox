#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Steam Inventory Helper -> Firefox port (compatibility entry point).

The build moved into the :mod:`sih_firefox` package; this file keeps the
historical command line working::

    python port.py
    python port.py --src chrome-src --out firefox-ext

New entry points::

    python -m sih_firefox build
    python -m sih_firefox report
    python -m sih_firefox fetch <link-or-id> --version 2.14.10
    python -m sih_firefox versions
"""

import sys

from sih_firefox.cli import main

if __name__ == '__main__':
    sys.exit(main())
