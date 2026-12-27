"""Cấu hình chung cho test EduCanteen API: base URL, client có timeout, token, dữ liệu tự tạo và tự dọn."""
import itertools
import os

import pytest
import requests

BASE_URL = os.environ.get("API_BASE", "http://127.0.0.1:8000")
TIMEOUT = 5

class ApiClient(requests.Session):
    """requests.Session gắn sẵn base URL và timeout."""
    def request(self, method, path, **kwargs):
        kwargs.setdefault("timeout", TIMEOUT)
        return super().request(method, BASE_URL + path, **kwargs)

@pytest.fixture(scope="session")
def api():
    with ApiClient() as client:
        yield client

def account(role):
    email, password = os.environ.get(f"{role}_EMAIL"), os.environ.get(f"{role}_PASSWORD")
    if not email or not password:
        pytest.exit(f"Chưa đặt biến môi trường {role}_EMAIL / {role}_PASSWORD")
    return {"email": email, "password": password}

def bearer(api, role):
    r = api.post("/auth/login", json=account(role))
    assert r.status_code == 200, f"Không đăng nhập được {role}: {r.text}"
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

@pytest.fixture(scope="session")
def staff_headers(api):
    return bearer(api, "STAFF")

@pytest.fixture(scope="session")
def sv1_headers(api):
    return bearer(api, "SV1")

# TODO 1: fixture sv2_headers (scope="session") cho tài khoản SV2
@pytest.fixture(scope="session")
def sv2_headers(api):
    return bearer(api, "SV2")


# TODO 2: hàm dish_payload(**changes) trả về body hợp lệ, mỗi lần một tên món mới
# Tạo bộ đếm số tự động giúp mỗi lần tạo món mới không bị trùng tên
_dish_seq = itertools.count(100)

def dish_payload(**changes):
    """Tạo payload món hợp lệ, mỗi lần gọi một tên món riêng không trùng lặp."""
    seq = next(_dish_seq)
    return {
        "name": f"Món kiểm thử {seq}",
        "category": "RICE",
        "price": 25_000,
        "stock": 20,
        **changes,
    }


# TODO 3: fixture factory create_dish: tạo món bằng API, ghi lại id, yield, sau test DELETE các món đã tạo
@pytest.fixture
def create_dish(api, staff_headers):
    """Factory tạo món bằng API, ghi lại id, tự DELETE sau test (kể cả khi test FAIL)."""
    created_ids = []

    def _create(**changes):
        r = api.post("/dishes", json=dish_payload(**changes), headers=staff_headers)
        if r.status_code == 201:
            created_ids.append(r.json()["id"])
        return r

    yield _create

    for did in created_ids:
        api.delete(f"/dishes/{did}", headers=staff_headers)
# fixture new_dish dùng sẵn create_dish tạo 1 món mặc định và tự dọn sau test
@pytest.fixture
def new_dish(create_dish):
    """Một món mới tạo mặc định (price=25.000, stock=20) và tự dọn sau test."""
    r = create_dish()
    assert r.status_code == 201, r.text
    return r.json()


# TODO 4: fixture factory order(headers, items=None): đặt món, sau test hủy các đơn còn PENDING
@pytest.fixture
def order(api, staff_headers, new_dish):
    """Factory đặt đơn -> sau test thì tự hủy các đơn mà còn PENDING bằng quyền STAFF để giải phóng món."""
    created_orders = []

    def _order(headers, items=None):
        payload = {"items": items if items is not None else [{"dish_id": new_dish["id"], "quantity": 1}]}
        r = api.post("/orders", json=payload, headers=headers)
        if r.status_code == 201:
            created_orders.append(r.json()["id"])
        return r

    yield _order

    for oid in created_orders:
        cur = api.get(f"/orders/{oid}", headers=staff_headers)
        if cur.status_code == 200 and cur.json().get("status") == "PENDING":
            api.post(f"/orders/{oid}/cancel", headers=staff_headers)