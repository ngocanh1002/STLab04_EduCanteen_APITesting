# STLab04 - API & REST API Testing (EduCanteen API)

[![Python Version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)](https://www.python.org/)
[![API Test v1](https://img.shields.io/badge/v1%20(buggy)-93%20PASS%20%7C%209%20FAIL%20(91.2%25)-red)](stlab04_assignment/reports/v1/dashboard.html)
[![API Test v2](https://img.shields.io/badge/v2%20(fixed)-102%20PASS%20%7C%200%20FAIL%20(100%25)-brightgreen)](stlab04_assignment/reports/v2/dashboard.html)
[![Mutation Score](https://img.shields.io/badge/mutants-6%2F6%20killed%20(100%25)-success)](23110131_LeThiNgocAnh_STLab04.ipynb)

Bài tập thực hành kiểm thử tự động **API & REST API Testing** qua HTTP (`FastAPI` + `uvicorn` + `requests` + `pytest` + `jsonschema`) cho hệ thống đặt món căng tin trường học **EduCanteen API**.

---

## 1. Thông tin Sinh viên & Dự án
* **Sinh viên thực hiện:** Lê Thị Ngọc Anh
* **MSSV:** 23110131
* **Hệ thống kiểm thử (SUT):** EduCanteen API (`stlab04_assignment/canteen_api.py`. Bản gốc v1 trước khi sửa được lưu tại `stlab04_assignment/canteen_api_v1.py`)
* **Notebook thực thi:** `23110131_LeThiNgocAnh_STLab04.ipynb`
* **Báo cáo PDF:** `23110131_LeThiNgocAnh_STLab04.pdf`

---

## 2. Danh mục 12 Requirements (`EduCanteen API`)

Bộ kiểm thử gồm **102 test cases** (`test_dishes.py`: 24 tests, `test_staff.py`: 45 tests, `test_orders.py`: 33 tests), phân bổ gồm **22 positive**, **65 negative**, **15 edge** (13 hàm sử dụng `@pytest.mark.parametrize`, cùng 14 lượt kiểm tra auth `401` / `403` / BOLA):

| Req ID | Endpoint / Thành phần | Mô tả Acceptance Criterion | Số Test Cases |
| :---: | :--- | :--- | :---: |
| **REQ-01** | `GET /dishes` (Phân trang) | `page >= 1`, `limit` `1–20` (mặc định `5`), trả về `total`, `total_pages`; sai $\to$ `422 INVALID_PARAM` kèm `field`. | 13 |
| **REQ-02** | `GET /dishes` (Bộ lọc) | Lọc `category` (`RICE/NOODLE/DRINK/SNACK`, không phân biệt hoa/thường), `available=true` chỉ món còn hàng; lạ $\to$ `422`. | 5 |
| **REQ-03** | `GET /dishes/{id}` | `200` đúng schema, `available = (stock > 0)`; không có $\to$ `404 DISH_NOT_FOUND`; `id` không phải số $\to$ `422`. | 6 |
| **REQ-04** | `POST /auth/login` | Đúng $\to$ `200 + token`; sai $\to$ `401`; thiếu/sai kiểu $\to$ `422`; sai 3 lần liên tiếp $\to$ `429` (lần 4 đúng mật khẩu vẫn bị chặn). | 10 |
| **REQ-05** | `POST / PATCH / DELETE /dishes` | Chỉ `STAFF`: thiếu/sai token $\to$ `401`, `STUDENT` $\to$ `403` và dữ liệu trên server không đổi. | 10 |
| **REQ-06** | `POST /dishes` | `201 + Location`; `name` `2–60` ký tự, `category` hợp lệ, `price` `1.000–200.000` chia hết `1.000`, `stock` `0–500`; sai $\to$ `422`; trùng tên $\to$ `409`; JSON hỏng $\to$ `400`; sai `Content-Type` $\to$ `415`. | 21 |
| **REQ-07** | `PATCH / DELETE /dishes/{id}` | `PATCH` sửa một phần; `DELETE` $\to$ `204` rồi `GET` $\to$ `404`; món trong đơn `PENDING` $\to$ `409 DISH_IN_USE`. | 4 |
| **REQ-08** | `POST /orders` | `STUDENT`: `1–5` dòng, `quantity` `1–10`, không lặp món; `201 PENDING`, `line_total = quantity × unit_price`, `total = Σ line_total`; sai $\to$ `422`. | 10 |
| **REQ-09** | `POST /orders` (Tồn kho) | Đặt món trừ đúng tồn kho; vượt tồn kho $\to$ `409 OUT_OF_STOCK` kèm `dish_id` và **không** trừ kho món nào trong đơn. | 3 |
| **REQ-10** | `GET /orders/{id}` | Chủ đơn hoặc `STAFF` xem được; SV khác $\to$ `403`; không token $\to$ `401`; không có $\to$ `404`. | 4 |
| **REQ-11** | `POST /orders/{id}/cancel` | Chủ đơn hủy khi `PENDING` $\to$ `200 CANCELLED` và trả lại kho; không còn `PENDING` $\to$ `409`; SV khác $\to$ `403`. | 3 |
| **REQ-12** | `PATCH /orders/{id}/status` & Hợp đồng | `STAFF` chuyển `PENDING -> PREPARING -> DONE`, sai bước $\to$ `409`; mọi response là JSON, `< 500 ms`, không lộ traceback, không `5xx`. | 13 |
| **TỔNG** | **12 Requirements** | **Bao phủ 12/12 REQ (0 UNMAPPED)** | **102 Tests** |

---

## 3. Cấu trúc Thư mục Dự án

```text
Lab04/
├── stlab04_assignment/
│   ├── canteen_api.py                # Bản lưu API v2 (đã sửa 5 lỗi)
│   ├── canteen_api_v1.py             # Bản lưu API v1 (chưa sửa, dùng đối chiếu bằng chứng)
│   ├── api_server.py            
│   ├── schemas.py               
│   ├── conftest.py              
│   ├── test_dishes.py                # 24 API tests (REQ-01 -> REQ-03)
│   ├── test_staff.py                 # 45 API tests (REQ-04 -> REQ-07)
│   ├── test_orders.py                # 33 API tests (REQ-08 -> REQ-12)
│   ├── test_report.py          
│   ├── demo_status_only.py      
│   └── reports/
│       ├── v1/                       # Kết quả chạy trên v1 (93 PASS | 9 FAIL)
│       │   ├── dashboard.html
│       │   ├── pytest_report.html
│       │   ├── test_report.xlsx
│       │   ├── test_execution.csv
│       │   ├── junit.xml
│       │   ├── pytest_log.txt
│       │   ├── server.log
│       │   └── chart.png
│       └── v2/                       # Kết quả regression trên v2 (102 PASS | 0 FAIL)
│           ├── dashboard.html
│           ├── pytest_report.html
│           ├── test_report.xlsx
│           ├── test_execution.csv
│           ├── junit.xml
│           ├── pytest_log.txt
│           ├── server.log
│           └── chart.png
├── 23110131_LeThiNgocAnh_STLab04.ipynb
├── 23110131_LeThiNgocAnh_STLab04.pdf
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 4. Hướng dẫn cài đặt & chạy từ môi trường

```powershell
# 1. Cài đặt thư viện
pip install -r requirements.txt

# 2. Thiết lập biến môi trường tài khoản test (PowerShell)
cd stlab04_assignment
$env:STAFF_EMAIL="staff@edu.vn"; $env:STAFF_PASSWORD="Staff@123"
$env:SV1_EMAIL="sv01@edu.vn";    $env:SV1_PASSWORD="Sv01@123"
$env:SV2_EMAIL="sv02@edu.vn";    $env:SV2_PASSWORD="Sv02@123"
$env:SV3_EMAIL="sv03@edu.vn";    $env:SV3_PASSWORD="Sv03@123"

# 3. Xuất báo cáo kiểm thử tự động (test_report.py tự bật/tắt uvicorn ở cổng 8100)
python -c "from test_report import build_report; from pathlib import Path; reqs = {f'REQ-{i:02d}': f'REQ-{i:02d}' for i in range(1,13)}; build_report('EduCanteen API v2', 'canteen_api', ['test_dishes.py','test_staff.py','test_orders.py'], reqs, 'reports/v2')"
```

*(Hoặc mở `23110131_LeThiNgocAnh_STLab04.ipynb` và chạy tuần tự từ trên xuống dưới để tái hiện toàn bộ quá trình.)*

---

## 5. Tổng kết Kết quả (`v1` vs `v2` & Mutants)

| Chỉ số | v1 (Gốc) | v2 (Đã sửa) | Ghi chú |
| :--- | :---: | :---: | :--- |
| **Executed Tests** | 102 | 102 | Phủ đủ 12/12 REQ (`0 UNMAPPED`) |
| **PASS / FAIL / BLOCKED** | 93 / 9 / 0 | 102 / 0 / 0 | Pass rate tăng **91.2% $\to$ 100.0%** |
| **Avg Response Time** | 20.1 ms | 19.7 ms | Đạt chuẩn `< 500 ms` (max `76.0 ms`) |
| **Defects Phát hiện** | **5 Defects** (`DEF-01` -> `DEF-05`) | **0 Defects** | Đã sửa xong 5 lỗi trong `canteen_api.py` |
| **Mutation Score (v2)** | -- | **6/6 KILLED (100%)** | Bộ `status-only` chỉ kill được `1/6` |
