"""API test REQ-04 đến REQ-07: đăng nhập, phân quyền STAFF, tạo/sửa/xóa món."""
import pytest
from jsonschema import validate

from conftest import account, dish_payload
from schemas import DISH, ERROR, LOGIN


class TestReq04Login:
    @pytest.mark.parametrize("role_key, expected_role", [("STAFF", "STAFF"), ("SV1", "STUDENT")])
    def test_positive_login_returns_token_and_role(self, api, role_key, expected_role):
        r = api.post("/auth/login", json=account(role_key))
        assert r.status_code == 200
        assert r.headers["Content-Type"].startswith("application/json")
        body = r.json()
        validate(body, LOGIN)
        assert body["role"] == expected_role

    def test_negative_wrong_password_returns_401(self, api):
        r = api.post("/auth/login", json={**account("SV1"), "password": "sai-mat-khau"})
        assert r.status_code == 401
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"
        assert "access_token" not in r.json()

    @pytest.mark.parametrize("payload", [
        {"email": "sv01@edu.vn"},
        {"password": "some-password"},
        {},
        {"email": 12345, "password": "abc"},
        {"email": "sv01@edu.vn", "password": 12345},
    ])
    def test_negative_missing_or_wrong_type_returns_422(self, api, payload):
        r = api.post("/auth/login", json=payload)
        assert r.status_code == 422
        validate(r.json(), ERROR)

    def test_edge_two_wrong_then_correct_still_logs_in(self, api):
        sv2 = account("SV2")
        for _ in range(2):
            assert api.post("/auth/login", json={**sv2, "password": "sai"}).status_code == 401
        assert api.post("/auth/login", json=sv2).status_code == 200

    def test_edge_fourth_attempt_after_three_wrong_is_locked_429(self, api):
        # Dùng riêng SV3 để khóa tài khoản không ảnh hưởng SV1, SV2
        sv3 = account("SV3")
        wrong_codes = [api.post("/auth/login", json={**sv3, "password": "sai"}).status_code for _ in range(3)]
        r = api.post("/auth/login", json=sv3)   # lần 4 đúng mật khẩu vẫn bị khóa 429
        assert wrong_codes == [401, 401, 401]
        assert r.status_code == 429
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"


class TestReq05StaffOnly:
    @pytest.mark.parametrize("method, use_new_dish", [
        ("POST", False),
        ("PATCH", True),
        ("DELETE", True),
    ])
    def test_negative_no_token_returns_401(self, api, new_dish, method, use_new_dish):
        path = f"/dishes/{new_dish['id']}" if use_new_dish else "/dishes"
        r = api.request(method, path, json={})
        assert r.status_code == 401
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "UNAUTHORIZED"

    @pytest.mark.parametrize("bad_header", ["Bearer invalidtoken", "rawtoken", "Bearer "])
    def test_negative_invalid_token_returns_401(self, api, bad_header):
        r = api.post("/dishes", json=dish_payload(), headers={"Authorization": bad_header})
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "UNAUTHORIZED"

    @pytest.mark.parametrize("method, use_new_dish", [
        ("POST", False),
        ("PATCH", True),
        ("DELETE", True),
    ])
    def test_negative_student_token_returns_403_and_preserves_data(self, api, sv1_headers, new_dish, method, use_new_dish):
        path = f"/dishes/{new_dish['id']}" if use_new_dish else "/dishes"
        before_total = api.get("/dishes", params={"limit": 20}).json()["total"]
        before_dish = api.get(f"/dishes/{new_dish['id']}").json()

        r = api.request(method, path, json=dish_payload(), headers=sv1_headers)

        assert r.status_code == 403
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "FORBIDDEN"
        # Kiểm tra dữ liệu trên server KHÔNG bị thay đổi sau thao tác bị từ chối
        assert api.get("/dishes", params={"limit": 20}).json()["total"] == before_total
        assert api.get(f"/dishes/{new_dish['id']}").json() == before_dish

    def test_positive_staff_token_allowed_to_create_dish(self, create_dish):
        assert create_dish().status_code == 201


class TestReq06CreateDish:
    def test_positive_create_dish_returns_201_location_and_persists(self, api, create_dish):
        # Arrange & Act
        r = create_dish(name="Bún bò Huế", category="NOODLE", price=45_000, stock=12)
        # Assert: status, header Location, schema, giá trị, và GET lại xác nhận đã lưu
        assert r.status_code == 201
        assert r.headers["Content-Type"].startswith("application/json")
        body = r.json()
        validate(body, DISH)
        assert r.headers["Location"] == f"/dishes/{body['id']}"
        assert (body["name"], body["category"], body["price"], body["stock"], body["available"]) == (
            "Bún bò Huế", "NOODLE", 45_000, 12, True
        )
        saved = api.get(r.headers["Location"])
        assert saved.status_code == 200
        assert saved.json() == body

    @pytest.mark.parametrize("changes", [
        {"name": "AB"},
        {"name": "M" * 60},
        {"price": 1_000},
        {"price": 200_000},
        {"stock": 0},
        {"stock": 500},
    ])
    def test_edge_valid_dish_boundaries_accepted(self, create_dish, changes):
        r = create_dish(**changes)
        assert r.status_code == 201
        validate(r.json(), DISH)
        if changes.get("stock") == 0:
            assert r.json()["available"] is False

    @pytest.mark.parametrize("changes, field", [
        ({"name": "A"}, "name"),
        ({"name": "M" * 61}, "name"),
        ({"category": "DESSERT"}, "category"),
        ({"price": 999}, "price"),
        ({"price": 201_000}, "price"),
        ({"price": 1_500}, "price"),
        ({"price": "25000"}, "price"),
        ({"stock": -1}, "stock"),
        ({"stock": 501}, "stock"),
        ({"stock": True}, "stock"),
    ])
    def test_negative_invalid_dish_field_returns_422(self, create_dish, changes, field):
        r = create_dish(**changes)
        assert r.status_code == 422
        validate(r.json(), ERROR)
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("VALIDATION_ERROR", field)

    def test_negative_missing_required_field_returns_422(self, api, staff_headers):
        body = dish_payload()
        del body["price"]
        r = api.post("/dishes", json=body, headers=staff_headers)
        assert r.status_code == 422
        validate(r.json(), ERROR)
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("VALIDATION_ERROR", "price")

    def test_negative_duplicate_name_case_insensitive_returns_409(self, create_dish):
        first = create_dish(name="Món Trùng Tên ABC")
        assert first.status_code == 201
        r = create_dish(name="món trùng tên abc")
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "DUPLICATE_NAME"

    def test_negative_broken_json_returns_400(self, api, staff_headers):
        headers = {**staff_headers, "Content-Type": "application/json"}
        r = api.post("/dishes", data='{"name": "Broken", ', headers=headers)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "INVALID_JSON"

    def test_negative_wrong_content_type_returns_415(self, api, staff_headers):
        headers = {**staff_headers, "Content-Type": "text/plain"}
        r = api.post("/dishes", data="name=ComTam", headers=headers)
        assert r.status_code == 415
        assert r.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


class TestReq07UpdateDeleteDish:
    def test_positive_patch_updates_partial_field_and_persists(self, api, staff_headers, new_dish):
        r = api.patch(f"/dishes/{new_dish['id']}", json={"price": 50_000}, headers=staff_headers)
        assert r.status_code == 200
        validate(r.json(), DISH)
        saved = api.get(f"/dishes/{new_dish['id']}").json()
        assert (saved["price"], saved["name"], saved["stock"]) == (50_000, new_dish["name"], new_dish["stock"])

    def test_positive_delete_returns_204_then_get_404(self, api, staff_headers, new_dish):
        r = api.delete(f"/dishes/{new_dish['id']}", headers=staff_headers)
        assert r.status_code == 204
        assert r.content == b""
        assert api.get(f"/dishes/{new_dish['id']}").status_code == 404

    def test_negative_delete_dish_in_pending_order_returns_409(self, api, staff_headers, sv1_headers, new_dish, order):
        order(sv1_headers, items=[{"dish_id": new_dish["id"], "quantity": 1}])
        r = api.delete(f"/dishes/{new_dish['id']}", headers=staff_headers)
        assert r.status_code == 409
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_IN_USE"
        # Món vẫn còn tồn tại trên server
        assert api.get(f"/dishes/{new_dish['id']}").status_code == 200

    def test_negative_patch_unknown_dish_returns_404(self, api, staff_headers):
        assert api.patch("/dishes/9999", json={"price": 30_000}, headers=staff_headers).status_code == 404