"""Lab 8: Bouquet configuration and BOM."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

for module_dir in (
    ROOT / 'lab5',
    ROOT / 'lab6',
    ROOT / 'lab7'
):
    if not module_dir.is_dir():
        raise RuntimeError(f'Module not found: {module_dir}')

    if str(module_dir) not in sys.path:
        sys.path.insert(0, str(module_dir))

from main_new_lab7 import app
from main_new_lab5 import get_db

app.title = 'Flower Shop - Lab 8'
app.version = '8.0'