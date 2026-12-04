"""Lab 7 server: Lab 6 + order management.

Run from the lab7 directory:
    py -m uvicorn main_new_lab7:app --host 127.0.0.1 --port 8001 --reload
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for module_dir in (ROOT / 'lab5', ROOT / 'lab6'):
    if not module_dir.is_dir():
        raise RuntimeError(f'Не найдена папка: {module_dir}')
    sys.path.insert(0, str(module_dir))

# Lab 6 itself extends Lab 5; do not create a second FastAPI instance.
from main_new_lab6 import app  # noqa: E402
from main_new_lab5 import (  # noqa: E402
    Base, Product, Unit, Parameter, EnumValue, ParamType, get_db
)
from orders_lab7 import install_orders  # noqa: E402

install_orders(app, Base, get_db, Product, Unit, Parameter, EnumValue, ParamType)
