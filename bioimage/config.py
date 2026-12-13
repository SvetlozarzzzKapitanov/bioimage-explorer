"""Fixed project paths. The application never asks for a folder."""
from pathlib import Path
import sys

if getattr(sys, "frozen", False):          # packaged app: data lives next to the .exe
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_ROOT = PROJECT_ROOT / "dataset"     # one sub-folder per image collection
CACHE_DIR = PROJECT_ROOT / ".cache"
HISTORY_PATH = CACHE_DIR / "history.json"
MODELS_DIR = PROJECT_ROOT / "models"        # optional local copy of the network weights

SUPPORTED = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
