"""Test bootstrap:
1. Make the repo root importable so `import pronounce` works without an install.
2. Make `arda` importable (installed, or via ARDA_PATH / default workspace path)
   so the G2P smoke tests can run; if neither is available they skip.
"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    import arda.pron  # noqa: F401
except ImportError:
    _arda = os.environ.get(
        "ARDA_PATH",
        os.path.expanduser("~/projects/eldamo-group/digital-jrrt/arda"),
    )
    if os.path.isdir(_arda) and _arda not in sys.path:
        sys.path.insert(0, _arda)
