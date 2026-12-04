# Flower Shop – Lab 7 (баз): Заказы на изделия с вариантами исполнения

## Thành phần bàn giao

- `lab7_migration.sql`: hai bảng `orders`, `order_items` (3NF), FK tới `products` và `spec_variants`.
- `orders_lab7.py`: các endpoint quản lý catalog, cấu hình, đơn hàng, dòng đơn và tài liệu đơn hàng.
- `main_new_lab7.py`: sử dụng FastAPI Lab 6 **và** Lab 5 trong cùng ứng dụng.
- `test_lab7.py`: kiểm tra offline với SQLite và model Lab 5; không thay kiểm thử PostgreSQL thực tế.
- `Swagger_steps_RU.md`: kịch bản kiểm tra cụ thể bằng tiếng Nga.
- `ERD_Lab7.mmd`: sơ đồ quan hệ.
- `requirements_lab7.txt`: các thư viện Python.

## 1. Cấu trúc thư mục bắt buộc

Đặt `lab7` ngang hàng với `lab5`, `lab6`:

```text
flower_shop/
├── main_new.py
├── catalog1.html
├── lab5/
│   ├── main_new_lab5.py
│   ├── bom_lab5.py
│   └── ...
├── lab6/
│   ├── main_new_lab6.py
│   ├── routing_lab6.py
│   └── ...
└── lab7/
    ├── main_new_lab7.py
    ├── orders_lab7.py
    ├── lab7_migration.sql
    ├── test_lab7.py
    ├── Swagger_steps_RU.md
    ├── ERD_Lab7.mmd
    └── ...
```

## 2. Sao lưu database rồi clone

Trong pgAdmin hoặc DBeaver:

1. Backup đầy đủ DB `flower_shop_lab6` (schema + data).
2. Tạo database `flower_shop_lab7`.
3. Restore backup vừa tạo vào `flower_shop_lab7`.
4. Kết nối vào `flower_shop_lab7`, mở `lab7_migration.sql` và **Execute Script**.
5. Kiểm tra:

```sql
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'public' AND table_name IN ('orders','order_items')
ORDER BY table_name;
```

Phải có đúng hai bảng mới. Nếu báo lỗi FK thiếu `spec_variants`, bạn đã restore nhầm DB hoặc thiếu Lab 5.
**KHÔNG** chạy migration trên DB kỳ trước.

## 3. Khởi chạy FastAPI (Windows PowerShell)

Tại thư mục `flower_shop\lab7`, cài dependencies nếu cần:

```powershell
py -m pip install -r requirements_lab7.txt
$env:FLOWER_SHOP_DATABASE_URL = "postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/flower_shop_lab7"
py -m uvicorn main_new_lab7:app --host 127.0.0.1 --port 8001 --reload
```

Thay `YOUR_PASSWORD` bằng mật khẩu PostgreSQL, không viết vào GitHub hoặc file báo cáo. Chú ý URL-encode nếu mật khẩu chứa ký tự đặc biệt.

Trên trình duyệt mở `http://127.0.0.1:8001/docs`. Bạn sẽ thấy API cũ, BOM, routing và nhóm mới `Lab 7 - ...`.
**Nếu cổng 8001 đang chạy Lab 6, đóng Uvicorn cũ bằng `Ctrl + C` trước.**

## 4. Thứ tự thao tác trong Swagger

1. `GET /api/orders/catalog`: tìm sản phẩm (`is_configurable` là true hoặc false).
2. `GET /api/orders/catalog/{product_id}/configuration`: đọc tham số của sản phẩm.
3. Đối với sản phẩm tùy chỉnh: `POST /bom/variants` (API Lab 5), **quantity=1**; ghi lại `id_variant` trả về.
4. `POST /api/orders`: tạo đơn mới có `order_number` và `order_date`, trạng thái mặc định là `NEW`.
5. `POST /api/orders/{order_id}/items`: thêm sản phẩm thường `product_id, quantity`, hoặc sản phẩm tùy chỉnh `product_id, quantity, variant_id`.
6. `GET /api/orders/{order_id}`: kiểm tra kết quả; `GET /api/orders/{order_id}/document` để xem/in đơn hàng.
7. `PATCH /api/orders/{order_id}/items/{order_item_id}`: đổi số lượng nhưng giữ nguyên Variant.
8. `DELETE ...` để kiểm tra xóa vị trí và xóa đơn (chỉ trong DB test).

Chi tiết request/expected results: xem `Swagger_steps_RU.md`.

## 5. Kiểm thử tự động

```powershell
py -m pytest -q test_lab7.py
```

Tests chạy bằng SQLite file tạm trong thư mục `%TEMP%`. Các test dùng schema SQLAlchemy thay vì migration PostgreSQL; cần chạy thêm Swagger và SQL thực tế ở bước 4.

## 6. Database và tính đúng đắn

- Không tạo lại `products`, `spec_versions`, `spec_variants` hoặc `variant_values`.
- Mỗi dòng đơn lưu product ID, quantity và (nếu cần) variant ID.
- Nếu sản phẩm có tham số cấu hình ở phiên bản mới nhất (kể cả kế thừa từ base version), `variant_id` là bắt buộc.
- Một Variant phải có root `spec_version_id` thuộc đúng Product. Root quantity phải bằng 1; số lượng đặt hàng nằm ở `order_items.quantity`.
- Không đổi thông số của Variant khi PATCH quantity.
- FKs ngăn xóa Product/Variant mà đơn hàng đang tham chiếu.
- Order DELETE xóa các dòng trong cùng transaction; Product/Variant không bị xóa.
- `status` đặt mặc định `NEW`. Chưa có API đổi trạng thái (dành Lab 8).
- Cơ sở dữ liệu tách `orders` và `order_items`, không sao chép tên/giá trị cấu hình — thiết kế 3NF.

## 7. Giới hạn và việc cần bổ sung nếu giáo viên yêu cầu

- Đây là **Lab 7 cơ bản** theo yêu cầu Ксения, không phải Lab 7 nâng cao với bộ đánh giá biểu thức số học/logical functions.
- `GET_CONFIG_PARAMS`, `CREATE_VARIANT`, `ADD_TO_ORDER` được hỗ trợ ở mức **nghiệp vụ** thông qua API; chưa tạo ba PostgreSQL stored procedures tương ứng. Nếu giảng viên bắt buộc đúng ba stored procedures ở slide 13, cần bổ sung các thủ tục này trước khi kết luận Lab 7 hoàn thành.
- Hệ thống tạo Variant và thêm vào Order qua **hai API riêng**; đây không phải một transaction duy nhất. Một Variant lưu thành công nhưng chưa được thêm vào đơn có thể tồn tại độc lập — phù hợp mô hình lưu Variant nhưng cần cân nhắc nếu muốn gộp thao tác sau này.
- Dữ liệu SQL mới chưa được chạy trên PostgreSQL máy bạn; cần kiểm tra chính xác khi triển khai.
