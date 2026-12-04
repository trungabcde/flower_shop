# Практическая работа №7 — проверка в Swagger

**Адрес:** http://127.0.0.1:8001/docs. Все примеры используют тестовую БД `flower_shop_lab7`.
В Swagger нажать **Try it out**, заполнить поля и **Execute**.

## Сценарий А. Обычный товар

1. `GET /api/orders/catalog` — выбрать запись с `is_configurable=false`, записать её `product_id`.
2. `POST /api/orders`:
   ```json
   {"order_number":"LAB7-DEMO-001","order_date":"2026-12-02"}
   ```
   Ожидается HTTP 201, запомнить `order_id` (не обязательно 1).
3. `POST /api/orders/{order_id}/items` (вставить реальный `product_id`):
   ```json
   {"product_id": 25, "quantity": 2}
   ```
   **25 — условный ID, замените на найденный на шаге 1.** Ожидается 201.
4. `GET /api/orders/{order_id}` — возвращает номер, дату, NEW, позиции и количество.
5. `PATCH /api/orders/{order_id}/items/{order_item_id}`:
   ```json
   {"quantity": 3}
   ```
   Ожидается 200, меняется только количество.
6. `GET /api/orders/{order_id}/document` — печатная версия состава заказа (HTML).

## Сценарий Б. Настраиваемый товар

1. `GET /api/orders/catalog` — выбрать `is_configurable=true`, записать `product_id`.
2. `GET /api/orders/catalog/{product_id}/configuration` — узнать `spec_version_id`, имена параметров и допустимые значения.
3. `POST /bom/variants` — **используем уже существующую подсистему Lab 5**. Например, для демонстрационного товара `LAB5_CONFIG` с версией 13 (если он есть в текущей БД):
   ```json
   {
     "name":"LAB7-Demo-Large",
     "version_id":13,
     "quantity":1,
     "params":{"LAB5_SIZE":"L","LAB5_BOX_SIZE":"large"}
   }
   ```
   Ожидается HTTP 200 и поле `id_variant`. Здесь `quantity=1`: вариант хранит снимок на **одно изделие**.
4. `POST /api/orders/{order_id}/items` (подставить product_id, соответствующий `version_id=13`, и возвращённый variant_id):
   ```json
   {"product_id": 100, "quantity": 2, "variant_id": 5}
   ```
   **100 и 5 — условные ID.** Ожидается 201, сервер сохраняет ссылку на вариант.
5. `GET /api/orders/{order_id}` — поле `variant.parameters` содержит выбранные параметры.
6. `GET /api/orders/{order_id}/document` — в документе показаны параметры исполнения.

## Сценарий В. Отрицательные тесты

- `POST /api/orders/{order_id}/items` с `quantity=-1` → HTTP 422.
- Настраиваемый товар без `variant_id` → HTTP 422.
- Вариант другого товара → HTTP 422.
- Повторить `POST /api/orders` с тем же `order_number` → HTTP 409.
- Запросить отсутствующий заказ → HTTP 404.
- Удалить позицию через `DELETE /api/orders/{order_id}/items/{order_item_id}` → HTTP 204.
- Удалить заказ через `DELETE /api/orders/{order_id}` → HTTP 204; товары каталога сохраняются.

## SQL-проверка в DBeaver

```sql
SELECT o.order_id, o.order_number, o.order_date, o.status,
       oi.order_item_id, oi.position_num, p.name AS product_name,
       oi.variant_id, oi.quantity
FROM orders o
LEFT JOIN order_items oi ON oi.order_id = o.order_id
LEFT JOIN products p ON p.id_product = oi.product_id
ORDER BY o.order_id DESC, oi.position_num;
```

Сохранить для отчёта скриншоты: Swagger /api/orders, выбор параметров, сохранённый Variant, состав заказа, ограничения 422/409 и ERD из DBeaver.

## Ограничения текущей реализации

- Статус заказа создаётся как `NEW`. Переходы между статусами остаются на Lab 8.
- Материальные спецификации и стоимость не пересчитываются при записи заказа (условие Lab 7).
- Создание варианта выполняет **Lab 5 API**, а не новая SQL-функция: если преподаватель требует буквально `CREATE_VARIANT` как PostgreSQL stored procedure, это отдельная доработка.
- Новая подсистема не содержит UI страниц, только готовый backend и печатную HTML-страницу для заказа.
