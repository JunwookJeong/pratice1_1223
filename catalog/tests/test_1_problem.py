"""문제 1 재현 테스트: 상품이 늘수록 목록이 느려진다. 고치기 전에는 실패하는 것이 맞다."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store


class QueryCountTests(TestCase):
    def count_queries(self, expected_rows):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        self.assertEqual(response.content.count(b"data-product="), expected_rows)
        return len(captured.captured_queries)

    # 기능: 목록을 여는 쿼리 수가 상품 수와 무관하다 (G1) · F-CATALOG-013 · T-CATALOG-013-REG-001
    # 경우: 상품 5개 → 25개로 늘려 목록 열기 → 쿼리 수가 같고 8개 이하
    def test_g1_query_count(self):
        category = make_category("케이크", "cake")
        stores = [make_store(), make_store(), make_store(is_open=False)]
        make_products(5, category, stores)
        few = self.count_queries(5)
        make_products(20, category, stores)
        many = self.count_queries(25)
        self.assertTrue(
            few == many and many <= 8,
            f"상품 5개 → 쿼리 {few}개, 상품 25개 → 쿼리 {many}개({many - few}개 증가)",
        )
