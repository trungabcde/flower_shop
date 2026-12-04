"""Offline integration tests (SQLite) for Lab 7 endpoints, against real Lab 5 models.
Run from lab7: py -m pytest -q test_lab7.py
"""
import os
import sys
import tempfile
from pathlib import Path

# User environment: lab5 is a sibling directory. In this packaging test: _lab5 is available.
actual_lab5 = Path(__file__).resolve().parent.parent / 'lab5'
if not actual_lab5.is_dir():
    actual_lab5 = Path(__file__).resolve().parent.parent / '_lab5'
sys.path.insert(0, str(actual_lab5))

# Engine is created at import; use a temporary sqlite file.
_db_file = Path(tempfile.gettempdir()) / 'flower_shop_lab7_test.sqlite'
os.environ['FLOWER_SHOP_DATABASE_URL'] = 'sqlite:///' + str(_db_file)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event  # noqa: E402
from main_new_lab5 import (app, Base, engine, SessionLocal, Product,
                           Unit, Parameter, EnumValue, ParamType, get_db)  # noqa: E402
from orders_lab7 import install_orders  # noqa: E402

install_orders(app, Base, get_db, Product, Unit, Parameter, EnumValue, ParamType)
client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    u = Unit(id_unit=1, name='штука', short_name='шт.', is_integer_only=True)
    p = Product(id_product=10, name='Открытка', code='CARD', unit_id=1,
                price=100, is_composite=False)
    c = Product(id_product=20, name='Букет', code='BUQ', unit_id=1,
                price=1000, is_composite=True)
    ptype = ParamType(id_param_type=1, name='Enumeration', sys_code='enum')
    prm = Parameter(id_parameter=1, name='Размер', short_name='Size', code='SIZE', id_param_type=1)
    db.add_all([u, p, c, ptype, prm])
    db.flush()
    models = app.state.bom_models
    sv = models['SpecVersion'](id_spec_version=30, product_id=20, version_num=1,
                               for_quantity=1, comment='test')
    db.add(sv)
    db.flush()
    db.add(models['SpecConfigParam'](id_config_param=1, spec_version_id=30,
                                    parameter_id=1, is_required=True))
    db.add(EnumValue(id_enum_value=1, parameter_id=1, value_name='L', value_code='L'))
    db.flush()
    node = models['VariantNode'](id_node=100, spec_version_id=30, node_num=1, quantity=1)
    db.add(node)
    db.flush()
    db.add(models['SpecVariant'](id_variant=101, root_node_id=100, name='Букет L'))
    db.add(models['VariantValue'](node_id=100, config_param_id=1, value_text='L'))
    db.commit()
    db.close()
    yield


def test_catalog_and_configuration():
    a = client.get('/api/orders/catalog').json()
    assert len(a) == 2
    assert a[0]['is_configurable'] is False
    assert a[1]['is_configurable'] is True
    c = client.get('/api/orders/catalog/20/configuration').json()
    assert c['spec_version_id'] == 30
    assert c['parameters'][0]['code'] == 'SIZE'
    assert c['parameters'][0]['values'][0]['code'] == 'L'


def test_order_plain_and_custom_variant_and_document():
    r = client.post('/api/orders', json={'order_number':'ORD-001','order_date':'2026-12-02'})
    assert r.status_code == 201, r.text
    oid = r.json()['order_id']
    assert r.json()['status'] == 'NEW'
    assert client.post('/api/orders',json={'order_number':'ORD-001','order_date':'2026-12-02'}).status_code == 409
    assert client.post(f'/api/orders/{oid}/items',json={'product_id':20,'quantity':2}).status_code == 422
    assert client.post(f'/api/orders/{oid}/items',json={'product_id':10,'quantity':2,'variant_id':101}).status_code == 422
    assert client.post(f'/api/orders/{oid}/items',json={'product_id':10,'quantity':1.5}).status_code == 422
    a = client.post(f'/api/orders/{oid}/items',json={'product_id':10,'quantity':2})
    assert a.status_code == 201,a.text
    b = client.post(f'/api/orders/{oid}/items',json={'product_id':20,'quantity':3,'variant_id':101})
    assert b.status_code == 201,b.text
    iid = b.json()['order_item_id']
    assert b.json()['variant']['parameters']['SIZE'] == 'L'
    edit=client.patch(f'/api/orders/{oid}/items/{iid}',json={'quantity':4})
    assert edit.status_code == 200 and edit.json()['variant']['variant_id']==101
    document = client.get(f'/api/orders/{oid}/document')
    assert document.status_code == 200 and 'Открытка' in document.text and 'SIZE' in document.text
    assert len(client.get(f'/api/orders/{oid}').json()['items']) == 2
    assert client.delete(f'/api/orders/{oid}/items/{iid}').status_code == 204
    assert len(client.get(f'/api/orders/{oid}').json()['items']) == 1
    assert client.delete(f'/api/orders/{oid}').status_code == 204
    assert client.get(f'/api/orders/{oid}').status_code == 404


def test_openapi_registration():
    specs = client.get('/openapi.json').json()['paths']
    assert '/api/orders/catalog' in specs
    assert '/api/orders/{order_id}/document' in specs
