import sys
from pathlib import Path

# The dashboard is not an installed package: expose `dashboard/` so `import lolboard` works.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
