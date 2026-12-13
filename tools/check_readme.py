"""Execute documented Python snippets in order against an installed wheel."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

readme = Path(__file__).resolve().parents[1] / "README.md"
blocks = re.findall(r"^```python\n(.*?)^```", readme.read_text("utf-8"), re.M | re.S)
if not blocks:
    raise ValueError("No README examples found")
subprocess.run(
    [sys.executable, "-I", "-c", "\n".join(blocks)],
    check=True,
    timeout=60,
)
print(f"Executed {len(blocks)} README examples against the installed distribution")
