from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data"
RAW = DATA / "raw"
STAGE = DATA / "stage"
REPORTS = ROOT / "reports"
MANIFEST = DATA / "manifest.json"
PROGRESS = ROOT / "progress.json"
