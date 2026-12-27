"""Bộ test tham khảo chỉ kiểm tra status code: nhìn xanh nhưng bỏ sót lỗi logic/auth/schema."""


class TestStatusOnly:
    def test_list(self, api):
        assert api.get("/dishes").status_code == 200

    def test_detail(self, api):
        assert api.get("/dishes/1").status_code == 200

    def test_create_dish(self, create_dish):
        assert create_dish().status_code == 201

    def test_create_order(self, sv1_headers, order):
        assert order(sv1_headers).status_code == 201

    def test_delete_dish(self, api, staff_headers, new_dish):
        assert api.delete(f"/dishes/{new_dish['id']}", headers=staff_headers).status_code == 204
