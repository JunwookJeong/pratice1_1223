"""문제 2 회귀 테스트 — 지킬 기능(harness/CONTRACT-2.md P1~P9). 고치기 전후 모두 통과해야 한다.

금액은 업무 규칙(docs/rules-2.md)으로 계산한 값이다. 지금 장바구니가 틀리게 내는 골드 회원가(정가 4,350원)는
여기서 확인하지 않는다 — 재현 테스트(test_2_problem.py)가 맡는다.
"""

import re

from django.test import TestCase

from catalog.models import Order, Review
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import read_rows
from catalog.tests.pricing_flow import _rows, _text, screen_prices, set_tier
from reservations.tests.flow import frozen_now, make_pickup_store


def html_of(response):
    return response.content.decode("utf-8")


def line_values(html):
    """장바구니 · 주문 완료 표 → {slug: (단가, 수량, 금액)}."""
    return {r["slug"]: (r["unit_price"], r["quantity"], r["line_total"]) for r in _rows(html, "data-line")}


def selected_tier(html):
    return re.search(r'<option value="(\w+)" selected', html).group(1)


class PriceTests(TestCase):
    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    # 경우: 일반 4,350원 2개 · 골드 4,350원 2개 · 일반 2,995원 3개 → 「4,350원」 · 「3,910원」 · 「2,995원」과 줄 금액 「8,985원」, 일반은 배너 없음
    def test_p1_basic_sees_regular_price(self):
        cake = make_category()
        make_product("호두 깜빠뉴", cake, price=4350, slug="walnut-campagne")
        make_product("버터 식빵", cake, price=2995, slug="butter-bread")
        cases = [
            # (slug, 등급, 수량, 단가, 줄 금액(장바구니를 확인하지 않으면 None), 주문 금액, 배너)
            ("walnut-campagne", "basic", 2, "4,350원", "8,700원", "8,700원", ""),
            # 골드의 장바구니는 지금 틀린 화면이라 C1이 확인한다
            ("walnut-campagne", "gold", 2, "3,910원", None, "7,820원", "골드 회원 10% 할인"),
            ("butter-bread", "basic", 3, "2,995원", "8,985원", "8,985원", ""),
        ]
        for slug, tier, quantity, unit, line, total, banner in cases:  # Given
            with self.subTest(slug=slug, tier=tier):
                seen = screen_prices(self.client, slug, quantity=quantity, tier=tier)  # When
                self.assertEqual([seen[k] for k in ("list", "detail", "order_unit")], [unit] * 3)  # Then
                self.assertEqual(seen["order_total"], total)
                self.assertEqual(seen["banner"], banner)
                if line:
                    self.assertEqual([seen[k] for k in ("cart_unit", "cart_line", "cart_total")], [unit, line, line])

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    # 경우: 정가 4,350원 · 5,000원 · 2,990원, 골드 → 「3,910원」 · 「4,500원」 · 「2,690원」
    def test_p2_gold_member_price(self):
        screens = ("list", "detail", "order_unit")
        cases = [
            # 4,350원은 지금 장바구니가 틀리게 내는 값이라 장바구니는 C1이 확인한다
            (4350, "3,910원", screens),
            (5000, "4,500원", screens + ("cart_unit",)),
            (2990, "2,690원", screens + ("cart_unit",)),
        ]
        cake = make_category()
        for price, shown, places in cases:
            with self.subTest(price=price):
                slug = make_product(f"빵 {price}", cake, price=price).slug  # Given
                seen = screen_prices(self.client, slug, tier="gold")  # When
                self.assertEqual({k: seen[k] for k in places}, dict.fromkeys(places, shown))  # Then


class LineTotalTests(TestCase):
    def setUp(self):
        cake = make_category()
        for price in (4350, 5000, 2990, 2995):
            make_product(f"빵 {price}", cake, price=price, slug=f"bread-{price}")

    def fill_cart(self, tier, items):
        set_tier(self.client, tier)
        self.client.post("/cart/clear/")
        for slug, quantity in items:
            self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    # 경우: 골드 주문, 4,350원 2개 · 4,350원 2개와 5,000원 1개 → 줄 금액 「7,820원」 · 주문 금액 「12,320원」
    def test_p3_order_line_and_total(self):
        cases = [
            ([("bread-4350", 2)], {"bread-4350": ("3,910원", "2", "7,820원")}, "7,820원"),
            ([("bread-4350", 2), ("bread-5000", 1)],
             {"bread-4350": ("3,910원", "2", "7,820원"), "bread-5000": ("4,500원", "1", "4,500원")}, "12,320원"),
        ]
        for items, lines, total in cases:
            with self.subTest(items=items):
                self.fill_cart("gold", items)  # Given
                page = html_of(self.client.post("/order/", follow=True))  # When
                self.assertEqual(line_values(page), lines)  # Then
                self.assertEqual(_text(page, "order-total"), total)

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-002
    # 경우: 장바구니, 일반 2,995원 3개와 4,350원 1개 · 골드 5,000원 2개와 2,990원 1개 → 합계 「13,335원」 · 「11,690원」
    def test_p3_cart_line_and_total(self):
        cases = [
            ("basic", [("bread-2995", 3), ("bread-4350", 1)],
             {"bread-2995": ("2,995원", "3", "8,985원"), "bread-4350": ("4,350원", "1", "4,350원")}, "13,335원"),
            ("gold", [("bread-5000", 2), ("bread-2990", 1)],
             {"bread-5000": ("4,500원", "2", "9,000원"), "bread-2990": ("2,690원", "1", "2,690원")}, "11,690원"),
        ]
        for tier, items, lines, total in cases:
            with self.subTest(tier=tier):
                self.fill_cart(tier, items)  # Given
                page = html_of(self.client.get("/cart/"))  # When
                self.assertEqual(line_values(page), lines)  # Then
                self.assertEqual(_text(page, "cart-total"), total)


class BannerTests(TestCase):
    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    # 경우: 할인율 10%, 골드 · 일반으로 일곱 화면 → 골드는 「골드 회원 10% 할인」, 일반은 배너 없음
    def test_p4_banner_on_every_screen(self):
        product = make_product("호두 깜빠뉴", make_category(), price=4350)  # Given
        store = make_pickup_store()
        reservation = {"store": store.pk, "product": product.slug, "quantity": 2,
                       "pickup_date": "2026-12-02", "pickup_time": "11:00"}
        for tier, banner in [("gold", "골드 회원 10% 할인"), ("basic", "")]:
            set_tier(self.client, tier)
            with frozen_now("2026-12-01 14:00"):  # When
                pages = {
                    "홈": self.client.get("/"),
                    "상품 목록": self.client.get("/products/"),
                    "상품 상세": self.client.get(f"/products/{product.slug}/"),
                }
                self.client.post(f"/cart/add/{product.slug}/", {"quantity": 1})
                pages["장바구니"] = self.client.get("/cart/")
                pages["주문 완료"] = self.client.post("/order/", follow=True)
                pages["픽업 예약"] = self.client.get("/reservations/new/")
                pages["예약 완료"] = self.client.post("/reservations/new/", reservation)
            self.assertIn("예약 완료: 확인 번호", html_of(pages["예약 완료"]))  # Then
            self.assertIn('id="order-total"', html_of(pages["주문 완료"]))
            for screen, response in pages.items():
                with self.subTest(tier=tier, screen=screen):
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(_text(html_of(response), "member-banner"), banner)


class TierTests(TestCase):
    # 기능: 머리글에서 회원 등급을 고르면 그 등급이 화면에 반영된다 (P5) · F-PRICING-009 · T-PRICING-009-FUNC-001
    # 경우: 상품 상세에서 골드 → 일반 → 골드인 채 없는 등급 선택 → 골드는 「3,910원」과 배너, 일반은 회원가 없음, 없는 등급은 골드 그대로
    def test_p5_tier_selection(self):
        product = make_product("호두 깜빠뉴", make_category(), price=4350)  # Given
        page = f"/products/{product.slug}/"
        cases = [
            (["gold"], "gold", "3,910원", "골드 회원 10% 할인"),
            (["gold", "basic"], "basic", "", ""),
            (["gold", "vip"], "gold", "3,910원", "골드 회원 10% 할인"),
        ]
        for choices, tier, member_price, banner in cases:
            with self.subTest(choices=choices):
                for choice in choices:  # When: 화면의 등급 선택 폼이 보내는 값 그대로 보낸다
                    back = re.search(r'name="next" value="([^"]*)"', html_of(self.client.get(page))).group(1)
                    response = self.client.post("/member/tier/", {"tier": choice, "next": back})
                    self.assertRedirects(response, page)
                detail = html_of(self.client.get(page))
                row = read_rows(html_of(self.client.get("/products/")))[0]
                self.assertEqual(selected_tier(detail), tier)  # Then
                self.assertEqual(_text(detail, "list-price"), "4,350원")
                self.assertEqual(_text(detail, "member-price"), member_price)
                self.assertEqual(row.get("member_price", ""), member_price)
                self.assertEqual(_text(detail, "member-banner"), banner)


class OrderTests(TestCase):
    # 기능: 주문하면 주문 금액이 저장되고 장바구니가 비워진다 (P6) · F-PRICING-010 · T-PRICING-010-FUNC-001
    # 경우: 4,350원 2개를 골드 · 일반으로 주문 → 주문 1건 7,820원 · 8,700원 저장, 장바구니 비어 있음
    def test_p6_order_saved_and_cart_emptied(self):
        product = make_product("호두 깜빠뉴", make_category(), price=4350)  # Given
        for tier, total in [("gold", 7820), ("basic", 8700)]:
            with self.subTest(tier=tier):
                Order.objects.all().delete()
                set_tier(self.client, tier)
                self.client.post(f"/cart/add/{product.slug}/", {"quantity": 2})
                done = self.client.post("/order/", follow=True)  # When
                cart = html_of(self.client.get("/cart/"))
                again = html_of(self.client.get(done.request["PATH_INFO"]))
                self.assertEqual([(o.tier, o.total, o.lines.count()) for o in Order.objects.all()], [(tier, total, 1)])  # Then
                self.assertEqual(_text(again, "order-total"), f"{total:,}원")
                self.assertIn("장바구니가 비어 있습니다.", cart)

    # 기능: 빈 장바구니에는 안내가 보이고 주문이 만들어지지 않는다 (P7) · F-PRICING-011 · T-PRICING-011-FUNC-001
    # 경우: 담은 적 없음 · 담았다가 비움에서 장바구니 열기와 주문 → 「장바구니가 비어 있습니다.」, 장바구니로 돌아오고 주문 0건
    def test_p7_empty_cart(self):
        product = make_product("호두 깜빠뉴", make_category(), price=4350)  # Given
        for tier, emptied in [("basic", False), ("gold", True)]:
            with self.subTest(tier=tier, emptied=emptied):
                set_tier(self.client, tier)
                if emptied:
                    self.client.post(f"/cart/add/{product.slug}/", {"quantity": 2})
                    self.client.post("/cart/clear/")
                cart = html_of(self.client.get("/cart/"))  # When
                response = self.client.post("/order/")
                self.assertIn("장바구니가 비어 있습니다.", cart)  # Then
                self.assertNotIn('id="order-button"', cart)
                self.assertRedirects(response, "/cart/")
                self.assertEqual(Order.objects.count(), 0)


class PageTests(TestCase):
    # 기능: 장바구니 · 주문 완료 · 픽업 예약 화면이 머리글과 함께 열린다 (P8) · F-COMMON-002 · T-COMMON-002-FUNC-001
    # 경우: 일반 · 골드로 장바구니 · 주문 완료 · 픽업 예약 · 예약 완료 열기 → 모두 200, 머리글의 등급 선택이 고른 등급
    def test_p8_pages_open_with_header(self):
        product = make_product("호두 깜빠뉴", make_category(), price=4350)  # Given
        store = make_pickup_store()
        reservation = {"store": store.pk, "product": product.slug, "quantity": 1,
                       "pickup_date": "2026-12-02", "pickup_time": "11:00"}
        for tier in ("basic", "gold"):
            set_tier(self.client, tier)
            self.client.post(f"/cart/add/{product.slug}/", {"quantity": 1})
            with frozen_now("2026-12-01 14:00"):  # When
                pages = {
                    "장바구니": (self.client.get("/cart/"), 'id="cart-table"'),
                    "주문 완료": (self.client.post("/order/", follow=True), 'id="order-table"'),
                    "픽업 예약": (self.client.get("/reservations/new/"), "픽업 예약"),
                    "예약 완료": (self.client.post("/reservations/new/", reservation), "예약 완료: 확인 번호"),
                }
            for screen, (response, content) in pages.items():
                with self.subTest(tier=tier, screen=screen):
                    self.assertEqual(response.status_code, 200)  # Then
                    self.assertIn(content, html_of(response))
                    self.assertEqual(selected_tier(html_of(response)), tier)


class DetailTests(TestCase):
    # 기능: 상품 상세에는 재료 · 영업 매장 재고 · 숨기지 않은 리뷰가 보인다 (P9) · F-CATALOG-014 · T-CATALOG-014-FUNC-001
    # 경우: 재료 4개 · 영업 3개와 휴업 10개 · 숨김 1개를 낀 리뷰, 아무것도 없는 상품 → 재료 가나다순 · 「본점: 3개」 · 숨김 제외, 「등록된 재료 없음」 · 「품절」 · 「리뷰 없음」
    def test_p9_detail_sections(self):
        cake = make_category()
        full = make_product("호두 깜빠뉴", cake, price=4350, ingredients=["호두", "밀가루", "버터", "달걀"],  # Given
                            stocks=[(make_store("본점"), 3), (make_store("수원점", is_open=False), 10)])
        Review.objects.create(product=full, rating=4, body="고소해요")
        Review.objects.create(product=full, rating=1, body="숨긴 글", is_hidden=True)
        bare = make_product("빈 빵", cake, price=5000)
        cases = [
            (full, "gold", ["재료: 달걀, 밀가루, 버터, 호두", "본점: 3개", "★4 고소해요", "4.0 (1)"],
             ["수원점", "숨긴 글", "★1"]),
            (bare, "basic", ["등록된 재료 없음", "품절", "리뷰 없음"], ["본점", "★"]),
        ]
        for product, tier, shown, hidden in cases:
            with self.subTest(product=product.name):
                set_tier(self.client, tier)
                response = self.client.get(f"/products/{product.slug}/")  # When
                text = " ".join(re.sub(r"<[^>]+>", "", html_of(response).split("<main>")[1]).split())
                for words in shown:
                    self.assertIn(words, text)  # Then
                for words in hidden:
                    self.assertNotIn(words, text)
