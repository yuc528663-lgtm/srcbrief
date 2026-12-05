"""Allow ``python -m srcbrief``."""

import sys

from srcbrief.cli import main

if __name__ == "__main__":
    sys.exit(main())
