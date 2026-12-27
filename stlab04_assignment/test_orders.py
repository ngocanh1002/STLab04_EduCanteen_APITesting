"""API test REQ-08 đến REQ-12: đặt món, tồn kho, quyền sở hữu, hủy đơn và hợp đồng chung."""
import pytest
from jsonschema import validate

from schemas import ERROR, ORDER

BAD_REQUESTS = [
    ("GET", "/dishes?limit=0", None),
    ("GET", "/dishes?limit=-5", None),
    ("GET", "/dishes?limit=abc", None),
    ("GET", "/dishes?page=abc", None),
    ("GET", "/dishes/99999999999999999999", None),
    ("POST", "/auth/login", []),
    ("POST", "/auth/login", {"email": None, "password": None}),
]


class TestReq08CreateOrder:
    def test_positive_create_order_calculates_totals_and_location(self, api, sv1_headers, create_dish, order):
      # Arrange
        d1 = create_dish(price=35_000, stock=10).json()
        d2 = create_dish(price=15_000, stock=10).json()
      # Act
        r = order(sv1_headers, items=[{"dish_id": d1["id"], "quantity": 2}, {"dish_id": d2["id"], "quantity": 3}])
      # Assert
        assert r.status_code == 201
        assert r.headers["Content-Type"].startswith("application/json")
        body = r.json()
        validate(body, ORDER)
        assert r.headers["Location"] == f"/orders/{body['id']}"
        assert body["status"] == "PENDING"
        assert [line["line_total"] for line in body["items"]] == [70_000, 45_000]
        assert body["total"] == 115_000

    def test_edge_five_items_max_quantity_ten_accepted(self, create_dish, sv1_headers, order):
        dishes = [create_dish(price=10_000, stock=15).json() for _ in range(5)]
        items = [{"dish_id": d["id"], "quantity": 10} for d in dishes]
        r = order(sv1_headers, items=items)
        assert r.status_code == 201
        assert r.json()["total"] == 500_000

    @pytest.mark.parametrize("items", [
        [],
        [{"dish_id": 1, "quantity": 1}] * 6,
        [{"dish_id": 1, "quantity": 0}],
        [{"dish_id": 1, "quantity": 11}],
        [{"dish_id": 1, "quantity": True}],
        [{"dish_id": 1, "quantity": 1}, {"dish_id": 1, "quantity": 2}],
    ])
    def test_negative_invalid_items_returns_422(self, api, sv1_headers, items):
        r = api.post("/orders", json={"items": items}, headers=sv1_headers)
        assert r.status_code == 422
        validate(r.json(), ERROR)
        assert r.json()["error"]["field"] == "items"

    def test_negative_staff_cannot_create_order_returns_403(self, staff_headers, order):
        assert order(staff_headers).status_code == 403

    def test_negative_no_token_cannot_create_order_returns_401(self, api, new_dish):
        r = api.post("/orders", json={"items": [{"dish_id": new_dish["id"], "quantity": 1}]})
        assert r.status_code == 401


class TestReq09Stock:
    def test_positive_order_deducts_exact_stock_on_server(self, api, create_dish, sv1_headers, order):
        d1 = create_dish(stock=10).json()
        d2 = create_dish(stock=5).json()

        r = order(sv1_headers, items=[{"dish_id": d1["id"], "quantity": 3}, {"dish_id": d2["id"], "quantity": 5}])
        assert r.status_code == 201

        after_d1 = api.get(f"/dishes/{d1['id']}").json()
        after_d2 = api.get(f"/dishes/{d2['id']}").json()
        assert after_d1["stock"] == 7
        assert after_d2["stock"] == 0
        assert after_d2["available"] is False

    def test_negative_out_of_stock_returns_409_and_rolls_back_all_dishes(self, api, create_dish, sv1_headers, order):
        # Món 1 đủ hàng (stock=10), món 2 thiếu hàng (stock=2, đặt 3)
        d1 = create_dish(stock=10).json()
        d2 = create_dish(stock=2).json()

        r = order(sv1_headers, items=[{"dish_id": d1["id"], "quantity": 4}, {"dish_id": d2["id"], "quantity": 3}])

        assert r.status_code == 409
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "OUT_OF_STOCK"
        assert r.json()["error"]["dish_id"] == d2["id"]
        # GET lại tồn kho của TẤT CẢ các món trong đơn để bảo đảm không món nào bị trừ
        assert api.get(f"/dishes/{d1['id']}").json()["stock"] == 10
        assert api.get(f"/dishes/{d2['id']}").json()["stock"] == 2

    def test_negative_unknown_dish_in_order_returns_404_without_deducting_first(self, api, create_dish, sv1_headers, order):
        d1 = create_dish(stock=10).json()
        r = order(sv1_headers, items=[{"dish_id": d1["id"], "quantity": 2}, {"dish_id": 9999, "quantity": 1}])
        assert r.status_code == 404
        assert api.get(f"/dishes/{d1['id']}").json()["stock"] == 10


class TestReq10OrderOwnership:
    def test_positive_owner_can_view_order(self, api, sv1_headers, order):
        created = order(sv1_headers).json()
        r = api.get(f"/orders/{created['id']}", headers=sv1_headers)
        assert r.status_code == 200
        validate(r.json(), ORDER)
        assert r.json() == created

    def test_positive_staff_can_view_any_order(self, api, sv1_headers, staff_headers, order):
        created = order(sv1_headers).json()
        r = api.get(f"/orders/{created['id']}", headers=staff_headers)
        assert r.status_code == 200

    def test_negative_other_student_cannot_view_order_returns_403(self, api, sv1_headers, sv2_headers, order):
        # BOLA test: SV2 đổi id để xem đơn của SV1
        created = order(sv1_headers).json()
        r = api.get(f"/orders/{created['id']}", headers=sv2_headers)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "FORBIDDEN"

    def test_negative_no_token_and_unknown_order(self, api, sv1_headers, order):
        created = order(sv1_headers).json()
        assert api.get(f"/orders/{created['id']}").status_code == 401
        assert api.get("/orders/9999", headers=sv1_headers).status_code == 404


class TestReq11Cancel:
    def test_positive_owner_cancel_pending_restores_stock(self, api, create_dish, sv1_headers, order):
        dish = create_dish(stock=10).json()
        created = order(sv1_headers, items=[{"dish_id": dish["id"], "quantity": 4}]).json()
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 6

        r = api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers)

        assert r.status_code == 200
        assert r.json()["status"] == "CANCELLED"
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 10
        assert api.get(f"/orders/{created['id']}", headers=sv1_headers).json()["status"] == "CANCELLED"

    def test_negative_cancel_non_pending_order_returns_409(self, api, sv1_headers, order):
        created = order(sv1_headers).json()
        assert api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers).status_code == 200
        r2 = api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers)
        assert r2.status_code == 409
        assert r2.json()["error"]["code"] == "INVALID_STATUS"

    def test_negative_other_student_cannot_cancel_order_returns_403(self, api, sv1_headers, sv2_headers, order):
        # BOLA test: SV2 thử hủy đơn của SV1 -> phải bị 403 và đơn vẫn PENDING
        created = order(sv1_headers).json()
        r = api.post(f"/orders/{created['id']}/cancel", headers=sv2_headers)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "FORBIDDEN"
        assert api.get(f"/orders/{created['id']}", headers=sv1_headers).json()["status"] == "PENDING"


class TestReq12StatusAndContract:
    def test_positive_staff_transitions_pending_to_preparing_to_done(self, api, sv1_headers, staff_headers, order):
        oid = order(sv1_headers).json()["id"]
        r1 = api.patch(f"/orders/{oid}/status", json={"status": "PREPARING"}, headers=staff_headers)
        r2 = api.patch(f"/orders/{oid}/status", json={"status": "DONE"}, headers=staff_headers)
        assert (r1.status_code, r1.json()["status"]) == (200, "PREPARING")
        assert (r2.status_code, r2.json()["status"]) == (200, "DONE")

    def test_negative_invalid_status_transition_returns_409(self, api, sv1_headers, staff_headers, order):
        oid = order(sv1_headers).json()["id"]
        r = api.patch(f"/orders/{oid}/status", json={"status": "DONE"}, headers=staff_headers)
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "INVALID_TRANSITION"

    @pytest.mark.parametrize("path", ["/dishes", "/dishes/1", "/dishes/9999", "/dishes?category=BAD"])
    def test_positive_responses_are_json_and_under_500ms(self, api, path):
        r = api.get(path)
        assert r.headers["Content-Type"].startswith("application/json")
        assert r.elapsed.total_seconds() < 0.5
        if r.status_code >= 400:
            validate(r.json(), ERROR)
            assert "Traceback" not in r.text and 'File "' not in r.text

    @pytest.mark.parametrize("method, path, body", BAD_REQUESTS)
    def test_negative_bad_request_never_returns_5xx(self, api, method, path, body):
        r = api.request(method, path, json=body)
        assert 400 <= r.status_code < 500, f"{method} {path} -> {r.status_code}: {r.text}"