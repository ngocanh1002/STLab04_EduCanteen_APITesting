"""API test REQ-01 đến REQ-03: danh sách món, bộ lọc và chi tiết món (công khai)."""
import pytest
from jsonschema import validate

from schemas import DISH, DISH_PAGE, ERROR


class TestReq01Pagination:
    def test_positive_default_page_has_5_items(self, api):
        # Arrange & Act
        r = api.get("/dishes")
        # Assert (status, header, schema, giá trị, thời gian)
        assert r.status_code == 200
        assert r.headers["Content-Type"].startswith("application/json")
        assert r.elapsed.total_seconds() < 0.5
        body = r.json()
        validate(body, DISH_PAGE)
        assert (body["page"], body["limit"], len(body["items"])) == (1, 5, 5)
        assert (body["total"], body["total_pages"]) == (10, 2)

    # Kiểm chứng việc chuyển trang (page=2) có hoạt động không?
    def test_positive_second_page_continues_first(self, api):
        first = api.get("/dishes", params={"page": 1, "limit": 5}).json()["items"]
        second = api.get("/dishes", params={"page": 2, "limit": 5}).json()["items"]
        assert [d["id"] for d in first] == [1, 2, 3, 4, 5]
        assert [d["id"] for d in second] == [6, 7, 8, 9, 10]

    @pytest.mark.parametrize("page, limit, count, total_pages", [
        (1, 1, 1, 10),
        (1, 20, 10, 1),
        (2, 8, 2, 2),
        (99, 5, 0, 2),
    ])
    def test_edge_pagination_bounds(self, api, page, limit, count, total_pages):
        r = api.get("/dishes", params={"page": page, "limit": limit})
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH_PAGE)
        assert len(body["items"]) == count
        assert body["total_pages"] == total_pages

    @pytest.mark.parametrize("params, field", [
        ({"limit": 0}, "limit"),
        ({"limit": 21}, "limit"),
        ({"limit": -1}, "limit"),
        ({"limit": "abc"}, "limit"),
        ({"page": 0}, "page"),
        ({"page": -2}, "page"),
        ({"page": "xyz"}, "page"),
    ])
    def test_negative_invalid_pagination_returns_422(self, api, params, field):
        r = api.get("/dishes", params=params)
        assert r.status_code == 422
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_PARAM"
        assert r.json()["error"]["field"] == field


class TestReq02Filter:
    def test_positive_filter_by_category_exact(self, api):
        r = api.get("/dishes", params={"category": "RICE"})
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH_PAGE)
        assert body["total"] == 2
        assert all(d["category"] == "RICE" for d in body["items"])

    def test_positive_filter_category_case_insensitive(self, api):
        r = api.get("/dishes", params={"category": "drink", "limit": 20})
        assert r.status_code == 200
        ids = [d["id"] for d in r.json()["items"]]
        assert ids == [6, 7, 8]

    def test_positive_filter_available_true_excludes_out_of_stock(self, api):
        r = api.get("/dishes", params={"available": "true", "limit": 20})
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) == 9
        assert all(d["stock"] > 0 for d in items)
        assert 8 not in [d["id"] for d in items]

    def test_edge_filter_category_trimmed_and_available_combined(self, api):
        r = api.get("/dishes", params={"category": "  drink  ", "available": "true"})
        assert r.status_code == 200
        assert [d["id"] for d in r.json()["items"]] == [6, 7]

    def test_negative_unknown_category_returns_422(self, api):
        r = api.get("/dishes", params={"category": "DESSERT"})
        assert r.status_code == 422
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_PARAM"
        assert r.json()["error"]["field"] == "category"


class TestReq03DishDetail:
    def test_positive_detail_in_stock_available_true(self, api):
        r = api.get("/dishes/1")
        assert r.status_code == 200
        assert r.headers["Content-Type"].startswith("application/json")
        body = r.json()
        validate(body, DISH)
        assert (body["id"], body["name"], body["category"], body["price"]) == (1, "Cơm gà xối mỡ", "RICE", 35_000)
        assert body["available"] is True

    def test_edge_detail_zero_stock_available_false(self, api):
        # Món #8 (Nước cam) có stock = 0 -> available bắt buộc phải là False
        r = api.get("/dishes/8")
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH)
        assert body["stock"] == 0
        assert body["available"] is False

    def test_negative_unknown_dish_id_returns_404(self, api):
        r = api.get("/dishes/9999")
        assert r.status_code == 404
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_NOT_FOUND"

    @pytest.mark.parametrize("raw_id", ["abc", "-1", "1.5"])
    def test_negative_non_numeric_dish_id_returns_422(self, api, raw_id):
        r = api.get(f"/dishes/{raw_id}")
        assert r.status_code == 422
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_PARAM"
        assert r.json()["error"]["field"] == "id"