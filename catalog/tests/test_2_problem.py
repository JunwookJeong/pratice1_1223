"""문제 2 재현 테스트 — 골드 회원 금액이 화면마다 다르다(harness/CONTRACT-2.md C1 · G1 · G2).

고치기 전에는 실패하는 것이 정상이고, 고친 뒤에는 통과해야 한다.
"""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import follow_report, source_report


class MemberPriceProblemTests(TestCase):
    def walnut(self):
        make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")

    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    # 경우: 골드, 4,350원 2개 → 장바구니 단가 = 상세 회원가 「3,910원」, 장바구니 합계 = 주문 금액 「7,820원」
    def test_c1_cart_matches_detail(self):
        self.walnut()  # Given
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")  # When
        self.assertEqual(seen["cart_unit"], seen["detail"])  # Then
        self.assertEqual(seen["cart_total"], seen["order_total"])
        self.assertEqual([seen["detail"], seen["order_total"]], ["3,910원", "7,820원"])

    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    # 경우: 설정만 골드 15%, 4,350원 2개 → 목록 · 상세 · 장바구니 · 주문 「3,690원」, 배너 「골드 회원 15% 할인」
    def test_g1_follows_setting(self):
        self.walnut()  # Given
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            report = follow_report(screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold"))  # When
        off = [f"{name} {value}" for name, (follows, value) in report.items() if not follows]
        self.assertFalse(off, f"15% 미반영 {len(off)}곳: {', '.join(off)}")  # Then

    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    # 경우: 앱 코드의 뷰 · 템플릿 → 설정 참조 1곳, 하드코딩 0곳
    def test_g2_single_source(self):
        found = source_report()  # Given · When
        reads, literals = len(found["setting_reads"]), len(found["literals"])
        self.assertTrue((reads, literals) == (1, 0), f"설정 참조 {reads}곳 · 하드코딩 {literals}곳")  # Then
