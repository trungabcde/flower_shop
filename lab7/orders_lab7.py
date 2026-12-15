"""Orders for Lab 7 (basic level). Reuses catalog and immutable Lab 5 variants.

Registration: install_orders(app, Base, get_db, Product, Unit, Parameter, EnumValue, ParamType)
No schema is created automatically: first run lab7_migration.sql on flower_shop_lab7.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from html import escape
from typing import Optional, Literal

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import (CheckConstraint, Column, Date, DateTime, ForeignKey, Integer,
                        Numeric, String, UniqueConstraint, func)
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError


class NewOrder(BaseModel):
    order_number: str = Field(min_length=1, max_length=80)
    order_date: date = Field(default_factory=date.today)


class EditOrder(BaseModel):
    order_number: Optional[str] = Field(default=None, min_length=1, max_length=80)
    order_date: Optional[date] = None

class EditOrderStatus(BaseModel):
    status: Literal["NEW", "IN_PROGRESS", "COMPLETED"]

class NewOrderItem(BaseModel):
    product_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0)
    variant_id: Optional[int] = Field(default=None, gt=0)


class EditQuantity(BaseModel):
    quantity: Decimal = Field(gt=0)


def install_orders(app, Base, get_db, Product, Unit, Parameter, EnumValue, ParamType):
    class Order(Base):
        __tablename__ = 'orders'
        order_id = Column(Integer, primary_key=True)
        order_number = Column(String(80), nullable=False, unique=True)
        order_date = Column(Date, nullable=False, default=date.today)
        status = Column(String(16), nullable=False, default='NEW')
        created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
        __table_args__ = (CheckConstraint("status IN ('NEW','IN_PROGRESS','COMPLETED')", name='ck_orders_status'),)

    class OrderItem(Base):
        __tablename__ = 'order_items'
        order_item_id = Column(Integer, primary_key=True)
        order_id = Column(Integer, ForeignKey('orders.order_id', ondelete='CASCADE'), nullable=False)
        position_num = Column(Integer, nullable=False)
        product_id = Column(Integer, ForeignKey('products.id_product', ondelete='RESTRICT'), nullable=False)
        variant_id = Column(Integer, ForeignKey('spec_variants.id_variant', ondelete='RESTRICT'))
        quantity = Column(Numeric(18, 6), nullable=False)
        __table_args__ = (UniqueConstraint('order_id', 'position_num', name='uq_order_items_position'),
                          CheckConstraint('quantity > 0', name='ck_order_item_quantity'),
                          CheckConstraint('position_num > 0', name='ck_order_item_position'))

    bom = app.state.bom_models
    SpecVersion = bom['SpecVersion']
    SpecConfigParam = bom['SpecConfigParam']
    SpecVariant = bom['SpecVariant']
    VariantNode = bom['VariantNode']
    VariantValue = bom['VariantValue']
    app.state.order_models = {'Order': Order, 'OrderItem': OrderItem}

    def fail(code, message):
        raise HTTPException(status_code=code, detail=message)

    def product(db, product_id):
        p = db.get(Product, product_id)
        if p is None:
            fail(404, f'Товар {product_id} не найден')
        return p

    def order(db, order_id):
        o = db.get(Order, order_id)
        if o is None:
            fail(404, f'Заказ {order_id} не найден')
        return o

    def version_info(db, product_id):
        latest = (db.query(SpecVersion).filter_by(product_id=product_id)
                  .order_by(SpecVersion.version_num.desc()).first())
        if latest is None:
            return None, []
        chain, seen, node = [], set(), latest
        while node is not None:
            if node.id_spec_version in seen:
                fail(409, 'Циклическая цепочка версий')
            seen.add(node.id_spec_version)
            chain.insert(0, node)
            node = db.get(SpecVersion, node.base_version_id) if node.base_version_id else None
        merged = {}
        for ver in chain:
            for cp in db.query(SpecConfigParam).filter_by(spec_version_id=ver.id_spec_version).all():
                param = db.get(Parameter, cp.parameter_id)
                if param is not None:
                    merged[param.code] = (cp, param)
        return latest, list(merged.values())

    def configurable(db, product_id):
        _, params = version_info(db, product_id)
        return bool(params)

    def product_info(db, p):
        u = db.get(Unit, p.unit_id) if p.unit_id else None
        v, params = version_info(db, p.id_product)
        return {
            'product_id': p.id_product, 'code': p.code, 'name': p.name,
            'is_configurable': bool(params),
            'unit': None if u is None else {'name': u.name, 'short_name': u.short_name,
                                             'is_integer_only': u.is_integer_only},
            'default_spec_version_id': None if v is None else v.id_spec_version,
        }

    def amount(db, p, q):
        value = Decimal(str(q))
        if not value.is_finite() or value <= 0 or value.as_tuple().exponent < -6:
            fail(422, 'Количество должно быть положительным, не более 6 знаков после запятой')
        unit = db.get(Unit, p.unit_id) if p.unit_id else None
        if unit is None:
            fail(422, 'У товара не указана единица измерения')
        if unit.is_integer_only and value != value.to_integral_value():
            fail(422, 'Для этого товара количество должно быть целым')
        return value

    def variant_for(db, variant_id, product_id):
        variant = db.get(SpecVariant, variant_id)
        if variant is None:
            fail(404, f'Вариант {variant_id} не найден')
        root = db.get(VariantNode, variant.root_node_id)
        if root is None:
            fail(409, 'Вариант не имеет корневого узла')
        root_version = db.get(SpecVersion, root.spec_version_id)
        if root_version is None or root_version.product_id != product_id:
            fail(422, 'Вариант исполнения принадлежит другому товару')
        # Lab 5 snapshot quantity is physical quantity; store a 1-unit variant for an order line.
        if Decimal(str(root.quantity)) != 1:
            fail(422, 'Вариант должен быть сохранён для одной единицы товара (quantity=1)')
        return variant, root

    def variant_details(db, variant_id, product_id):
        if variant_id is None:
            return None
        variant, root = variant_for(db, variant_id, product_id)
        chosen = {}
        for value in db.query(VariantValue).filter_by(node_id=root.id_node).all():
            cp = db.get(SpecConfigParam, value.config_param_id)
            param = db.get(Parameter, cp.parameter_id) if cp is not None else None
            if param is not None:
                chosen[param.code] = value.value_text
        return {'variant_id': variant.id_variant, 'name': variant.name,
                'spec_version_id': root.spec_version_id, 'parameters': chosen}

    def row_info(db, row):
        p = product(db, row.product_id)
        return {
            'order_item_id': row.order_item_id, 'position_num': row.position_num,
            'product': {'product_id': p.id_product, 'name': p.name, 'code': p.code},
            'quantity': str(row.quantity),
            'variant': variant_details(db, row.variant_id, row.product_id)
        }

    def detail(db, o):
        rows = (db.query(OrderItem).filter_by(order_id=o.order_id)
                .order_by(OrderItem.position_num, OrderItem.order_item_id).all())
        return {'order_id': o.order_id, 'order_number': o.order_number,
                'order_date': o.order_date, 'status': o.status,
                'items': [row_info(db, r) for r in rows]}

    def item_of(db, order_id, order_item_id):
        order(db, order_id)
        item = db.get(OrderItem, order_item_id)
        if item is None or item.order_id != order_id:
            fail(404, 'Позиция заказа не найдена')
        return item

    @app.get('/api/orders/catalog', tags=['Lab 7 - Catalog'])
    def get_order_catalog(search: Optional[str] = None, limit: int = 100, offset: int = 0,
                          db: Session = Depends(get_db)):
        if limit < 1 or limit > 500 or offset < 0:
            fail(422, 'limit: 1..500, offset >= 0')
        query = db.query(Product)
        if search:
            query = query.filter(Product.name.ilike('%' + search + '%'))
        return [product_info(db, p) for p in query.order_by(Product.id_product).offset(offset).limit(limit).all()]

    @app.get('/api/orders/catalog/{product_id}/configuration', tags=['Lab 7 - Catalog'])
    def get_order_configuration(product_id: int, db: Session = Depends(get_db)):
        p = product(db, product_id)
        v, cps = version_info(db, p.id_product)
        parameters = []
        for cp, param in cps:
            typ = db.get(ParamType, param.id_param_type)
            allowed = (db.query(EnumValue).filter_by(parameter_id=param.id_parameter).all()
                       if typ and typ.sys_code == 'enum' else [])
            parameters.append({
                'code': param.code, 'name': param.name,
                'type': typ.sys_code if typ else None,
                'required': cp.is_required,
                'default_value': cp.default_value,
                'min_value': str(cp.min_override if cp.min_override is not None else param.min_value)
                             if (cp.min_override is not None or param.min_value is not None) else None,
                'max_value': str(cp.max_override if cp.max_override is not None else param.max_value)
                             if (cp.max_override is not None or param.max_value is not None) else None,
                'values': [{'code': value.value_code, 'name': value.value_name}
                           for value in allowed],
            })
        return {'product_id': p.id_product, 'name': p.name,
                'spec_version_id': v.id_spec_version if v else None,
                'is_configurable': bool(parameters), 'parameters': parameters,
                'hint': 'Сохраните вариант через POST /bom/variants с quantity=1, затем добавьте variant_id в заказ.'}

    @app.get('/api/orders/catalog/{product_id}/variants', tags=['Lab 7 - Catalog'])
    def get_product_variants(product_id: int, db: Session = Depends(get_db)):
        product(db, product_id)
        rows = (db.query(SpecVariant, VariantNode, SpecVersion)
                .join(VariantNode, SpecVariant.root_node_id == VariantNode.id_node)
                .join(SpecVersion, VariantNode.spec_version_id == SpecVersion.id_spec_version)
                .filter(SpecVersion.product_id == product_id)
                .order_by(SpecVariant.id_variant).all())
        return [{'variant_id': variant.id_variant, 'name': variant.name,
                 'spec_version_id': version.id_spec_version, 'root_quantity': str(node.quantity)}
                for variant, node, version in rows]

    @app.post('/api/orders', status_code=201, tags=['Lab 7 - Orders'])
    def create_order(body: NewOrder, db: Session = Depends(get_db)):
        if not body.order_number.strip():
            fail(422, 'Номер заказа не должен быть пустым')
        if db.query(Order).filter_by(order_number=body.order_number.strip()).first():
            fail(409, 'Заказ с таким номером уже существует')
        o = Order(order_number=body.order_number.strip(), order_date=body.order_date, status='NEW')
        try:
            db.add(o)
            db.commit()
            db.refresh(o)
            return detail(db, o)
        except IntegrityError:
            db.rollback()
            fail(409, 'Номер заказа уже используется')
        except Exception:
            db.rollback()
            raise

    @app.get('/api/orders', tags=['Lab 7 - Orders'])
    def get_orders(status: Optional[str] = None, db: Session = Depends(get_db)):
        query = db.query(Order)
        if status is not None:
            if status not in ('NEW','IN_PROGRESS','COMPLETED'):
                fail(422, 'Неизвестный статус')
            query = query.filter(Order.status == status)
        return [{'order_id': o.order_id, 'order_number': o.order_number,
                 'order_date': o.order_date, 'status': o.status} for o in query.order_by(Order.order_id).all()]

    @app.get('/api/orders/{order_id}', tags=['Lab 7 - Orders'])
    def get_order(order_id: int, db: Session = Depends(get_db)):
        return detail(db, order(db, order_id))

    @app.patch('/api/orders/{order_id}', tags=['Lab 7 - Orders'])
    def update_order(order_id: int, body: EditOrder, db: Session = Depends(get_db)):
        o = order(db, order_id)
        if body.order_number is None and body.order_date is None:
            fail(422, 'Укажите хотя бы одно изменение')
        if body.order_number is not None:
            number = body.order_number.strip()
            if not number:
                fail(422, 'Номер заказа не должен быть пустым')
            other = db.query(Order).filter_by(order_number=number).first()
            if other and other.order_id != order_id:
                fail(409, 'Заказ с таким номером уже существует')
            o.order_number = number
        if body.order_date is not None:
            o.order_date = body.order_date
        try:
            db.commit()
            return detail(db, o)
        except Exception:
            db.rollback()
            raise

    @app.patch('/api/orders/{order_id}/status', tags=['Lab 7 - Orders'])
    def change_order_status(
        order_id: int,
        body: EditOrderStatus,
        db: Session = Depends(get_db)
    ):
        o = order(db, order_id)
        o.status = body.status

        try:
            db.commit()
            db.refresh(o)
            return detail(db, o)
        except Exception:
            db.rollback()
            raise

    @app.delete('/api/orders/{order_id}', status_code=204, tags=['Lab 7 - Orders'])
    def remove_order(order_id: int, db: Session = Depends(get_db)):
        o = order(db, order_id)
        try:
            db.delete(o)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return Response(status_code=204)

    @app.post('/api/orders/{order_id}/items', status_code=201, tags=['Lab 7 - Items'])
    def add_order_item(order_id: int, body: NewOrderItem, db: Session = Depends(get_db)):
        # Serialize position-number allocation for concurrent requests (PostgreSQL).
        if db.query(Order).filter(Order.order_id == order_id).with_for_update().first() is None:
            fail(404, f'Заказ {order_id} не найден')
        p = product(db, body.product_id)
        qty = amount(db, p, body.quantity)
        is_config = configurable(db, body.product_id)
        if is_config and body.variant_id is None:
            fail(422, 'Товар требует выбора параметров и сохранённого варианта исполнения')
        if not is_config and body.variant_id is not None:
            fail(422, 'Для обычного товара вариант исполнения не нужен')
        if body.variant_id is not None:
            variant_for(db, body.variant_id, p.id_product)
        max_position = db.query(func.max(OrderItem.position_num)).filter_by(order_id=order_id).scalar() or 0
        item = OrderItem(order_id=order_id, position_num=max_position + 1, product_id=p.id_product,
                         variant_id=body.variant_id, quantity=qty)
        try:
            db.add(item)
            db.commit()
            db.refresh(item)
            return row_info(db, item)
        except Exception:
            db.rollback()
            raise

    @app.patch('/api/orders/{order_id}/items/{order_item_id}', tags=['Lab 7 - Items'])
    def change_item_quantity(order_id: int, order_item_id: int, body: EditQuantity,
                             db: Session = Depends(get_db)):
        item = item_of(db, order_id, order_item_id)
        item.quantity = amount(db, product(db, item.product_id), body.quantity)
        try:
            db.commit()
            return row_info(db, item)
        except Exception:
            db.rollback()
            raise

    @app.delete('/api/orders/{order_id}/items/{order_item_id}', status_code=204, tags=['Lab 7 - Items'])
    def remove_item(order_id: int, order_item_id: int, db: Session = Depends(get_db)):
        item = item_of(db, order_id, order_item_id)
        try:
            db.delete(item)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return Response(status_code=204)

    @app.get('/api/orders/{order_id}/document', response_class=Response, tags=['Lab 7 - Orders'])
    def print_order_document(order_id: int, db: Session = Depends(get_db)):
        result = detail(db, order(db, order_id))
        rows = []
        for i in result['items']:
            cfg = i['variant']
            params = '' if not cfg else '; '.join(f'{k}: {v}' for k, v in cfg['parameters'].items())
            rows.append('<tr><td>' + escape(str(i['position_num'])) + '</td><td>' +
                        escape(i['product']['name']) + '</td><td>' + escape(str(i['quantity'])) +
                        '</td><td>' + escape(params) + '</td></tr>')
        html = ("<!doctype html><html lang='ru'><head><meta charset='utf-8'>"
                "<title>Заказ</title><style>body{font-family:Arial,sans-serif;margin:32px}"
                "table{border-collapse:collapse;width:100%}td,th{border:1px solid #999;padding:8px}"
                "</style></head><body><h1>Заказ № " + escape(result['order_number']) + "</h1>"
                "<p>Дата: " + escape(str(result['order_date'])) + "; статус: " +
                escape(result['status']) + "</p><table><thead><tr>"
                "<th>№</th><th>Товар</th><th>Количество</th><th>Параметры исполнения</th>"
                "</tr></thead><tbody>" + ''.join(rows) + '</tbody></table></body></html>')
        return Response(content=html, media_type='text/html; charset=utf-8')

    return app.state.order_models
