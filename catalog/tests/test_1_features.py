"""문제 1 회귀 테스트: 상품 목록에서 지킬 기능(harness/CONTRACT-1.md 「지킬 기능」). 고치기 전후 모두 통과해야 한다."""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows

RATING_HEAD = re.compile(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", re.S)
ROW_COUNT = re.compile(r'id="row-count">(.*?)</span>', re.S)
EMPTY_MESSAGE = "판매 중인 상품이 없습니다."


class ListTestCase(TestCase):
    def rows(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return read_rows(response.content)

    def row(self, name, url="/products/"):
        return by_name(self.rows(url))[name]

    def page(self, url="/products/"):
        return self.client.get(url).content.decode("utf-8")

    def detail_rating(self, product):
        return " ".join(RATING_HEAD.search(self.page(f"/products/{product.slug}/")).group(1).split())


class ProductSelectionTests(ListTestCase):
    # 기능: 판매 중인 상품만 목록에 보인다 (R1) · F-CATALOG-001 · T-CATALOG-001-FUNC-001
    # 경우: 판매 중 5개 + 판매 중지 1개 → 5줄만 보이고 판매 중지 상품은 없다
    def test_r1_only_active(self):
        cake = make_category("케이크", "cake")
        for i in range(1, 6):
            make_product(f"판매 {i}", cake)
        make_product("판매 중지", cake, is_active=False)
        for url in ["/products/", "/products/?category=cake"]:
            with self.subTest(url=url):
                self.assertEqual(names(self.rows(url)), [f"판매 {i}" for i in range(1, 6)])

    # 기능: 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다 (R2) · F-CATALOG-002 · T-CATALOG-002-FUNC-001
    # 경우: 식빵(2) 우유 식빵 + 케이크(1) 호두 롤 · 녹차 롤 → 녹차 롤, 호두 롤, 우유 식빵
    def test_r2_category_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        cake = make_category("케이크", "cake", display_order=1)
        make_product("우유 식빵", bread)
        make_product("호두 롤", cake)
        make_product("녹차 롤", cake)
        self.assertEqual(names(self.rows()), ["녹차 롤", "호두 롤", "우유 식빵"])
        self.assertEqual(names(self.rows("/products/?category=cake")), ["녹차 롤", "호두 롤"])


class IngredientTests(ListTestCase):
    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-001
    # 경우: 이름순과 다르게 넣은 재료 3개 · 4개 → 「밀가루, 버터, 호두」 · 「달걀, 밀가루, 버터 외 1개」
    def test_r3_three_and_four(self):
        cake = make_category()
        make_product("셋", cake, ingredients=["호두", "버터", "밀가루"])
        make_product("넷", cake, ingredients=["호두", "버터", "밀가루", "달걀"])
        rows = by_name(self.rows())
        self.assertEqual(rows["셋"]["ingredients"], "밀가루, 버터, 호두")
        self.assertEqual(rows["넷"]["ingredients"], "달걀, 밀가루, 버터 외 1개")

    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-002
    # 경우: 재료 5개 → 「달걀, 밀가루, 버터 외 2개」
    def test_r3_five(self):
        make_product("다섯", make_category(), ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])
        self.assertEqual(self.row("다섯")["ingredients"], "달걀, 밀가루, 버터 외 2개")


class StockTests(ListTestCase):
    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001
    # 경우: 영업 매장 재고 0개 · 1개 · 재고 행 없음 → 「품절」 · 「1개」 · 「품절」
    def test_r4_soldout_boundary(self):
        cake = make_category()
        store = make_store("본점")
        make_product("영", cake, stocks=[(store, 0)])
        make_product("하나", cake, stocks=[(store, 1)])
        make_product("재고 행 없음", cake)
        rows = by_name(self.rows())
        self.assertEqual(rows["영"]["stock"], "품절")
        self.assertEqual(rows["하나"]["stock"], "1개")
        self.assertEqual(rows["재고 행 없음"]["stock"], "품절")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-002
    # 경우: 영업 3 · 4 + 휴업 10, 휴업만 5 → 「7개」 · 「품절」
    def test_r4_open_stores_only(self):
        cake = make_category()
        main, gangnam = make_store("본점"), make_store("강남점")
        closed = make_store("수원점", is_open=False)
        # 리뷰 · 재료가 여럿 있어도 재고 합계가 부풀려지면 안 된다
        make_product("합산", cake, stocks=[(main, 3), (gangnam, 4), (closed, 10)],
                     reviews=[5, 4], ingredients=["밀가루", "버터"])
        make_product("휴업만", cake, stocks=[(closed, 5)])
        rows = by_name(self.rows())
        self.assertEqual(rows["합산"]["stock"], "7개")
        self.assertEqual(rows["휴업만"]["stock"], "품절")


class RatingTests(ListTestCase):
    def make_rated(self):
        cake = make_category()
        return {
            "4.3 (4)": make_product("반올림", cake, reviews=[4, 4, 5, 4, (1, True)]),
            "리뷰 없음": make_product("없음", cake),
            "5.0 (1)": make_product("하나", cake, reviews=[5]),
        }

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-001
    # 경우: 목록에서 4 · 4 · 5 · 4점 + 숨김 1점, 리뷰 없음, 5점 1개, 숨김만 → 「4.3 (4)」 · 「리뷰 없음」 · 「5.0 (1)」 · 「리뷰 없음」
    def test_r5_list(self):
        products = self.make_rated()
        make_product("숨김만", products["5.0 (1)"].category, reviews=[(1, True)])
        rows = by_name(self.rows())
        for expected, product in products.items():
            with self.subTest(product=product.name):
                self.assertEqual(rows[product.name]["rating"], expected)
        self.assertEqual(rows["숨김만"]["rating"], "리뷰 없음")

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-002
    # 경우: 상세에서 4 · 4 · 5 · 4점 + 숨김 1점, 리뷰 없음, 5점 1개 → 「4.3 (4)」 · 「리뷰 없음」 · 「5.0 (1)」
    def test_r5_detail(self):
        for expected, product in self.make_rated().items():
            with self.subTest(product=product.name):
                self.assertEqual(self.detail_rating(product), expected)


class LinkTests(ListTestCase):
    # 기능: 상품명을 누르면 그 상품의 상세 화면으로 간다 (R6) · F-CATALOG-006 · T-CATALOG-006-FUNC-001
    # 경우: slug cake-001 · cake-002의 상품명 링크 → /products/cake-001/ · /products/cake-002/의 해당 상품 화면
    def test_r6_link(self):
        cake = make_category()
        make_product("호두 롤", cake, slug="cake-001")
        make_product("녹차 롤", cake, slug="cake-002")
        for name, slug in [("호두 롤", "cake-001"), ("녹차 롤", "cake-002")]:
            with self.subTest(name=name):
                href = self.row(name)["href"]
                self.assertEqual(href, f"/products/{slug}/")
                self.assertIn(f'<h1 id="product-name">{name}</h1>', self.page(href))


class FreshnessTests(ListTestCase):
    # 기능: 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) · F-CATALOG-007 · T-CATALOG-007-FUNC-001
    # 경우: 본점 3 + 강남점 4에서 본점을 8로 바꿈 → 「7개」에서 「12개」
    def test_r7_stock(self):
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("호두 롤", make_category(), stocks=[(main, 3), (gangnam, 4)])
        self.assertEqual(self.row("호두 롤")["stock"], "7개")
        Stock.objects.filter(product=product, store=main).update(quantity=8)
        self.assertEqual(self.row("호두 롤")["stock"], "12개")

    # 기능: 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) · F-CATALOG-007 · T-CATALOG-007-FUNC-002
    # 경우: 5점 리뷰에 4점을 더했다가 숨김 → 목록 · 상세가 「5.0 (1)」, 「4.5 (2)」, 「5.0 (1)」
    def test_r7_review(self):
        product = make_product("호두 롤", make_category(), reviews=[5])
        self.assertEqual(self.row("호두 롤")["rating"], "5.0 (1)")
        self.assertEqual(self.detail_rating(product), "5.0 (1)")
        added = Review.objects.create(product=product, rating=4)
        self.assertEqual(self.row("호두 롤")["rating"], "4.5 (2)")
        self.assertEqual(self.detail_rating(product), "4.5 (2)")
        added.is_hidden = True
        added.save()
        self.assertEqual(self.row("호두 롤")["rating"], "5.0 (1)")
        self.assertEqual(self.detail_rating(product), "5.0 (1)")


class ListScreenTests(ListTestCase):
    def make_two_categories(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 롤", cake)
        make_product("우유 식빵", bread)

    # 기능: 상품마다 자기 종류가 보인다 (R8) · F-CATALOG-008 · T-CATALOG-008-FUNC-001
    # 경우: 케이크의 호두 롤, 식빵의 우유 식빵 → 종류 칸 「케이크」 · 「식빵」
    def test_r8_category_column(self):
        self.make_two_categories()
        rows = by_name(self.rows())
        self.assertEqual(rows["호두 롤"]["category"], "케이크")
        self.assertEqual(rows["우유 식빵"]["category"], "식빵")
        self.assertEqual(self.row("우유 식빵", "/products/?category=bread")["category"], "식빵")

    # 기능: 종류를 고르면 그 종류만 보이고, 없는 종류는 404다 (R9) · F-CATALOG-009 · T-CATALOG-009-FUNC-001
    # 경우: ?category=cake · bread · none → 호두 롤만 · 우유 식빵만 · 404
    def test_r9_filter(self):
        self.make_two_categories()
        self.assertEqual(names(self.rows("/products/?category=cake")), ["호두 롤"])
        self.assertEqual(names(self.rows("/products/?category=bread")), ["우유 식빵"])
        self.assertEqual(self.client.get("/products/?category=none").status_code, 404)

    # 기능: 제목 옆의 상품 수는 목록에 보이는 상품 수다 (R10) · F-CATALOG-010 · T-CATALOG-010-FUNC-001
    # 경우: 상품 0개, 판매 중 2개 + 중지 1개, 케이크 선택 → 「0개」 · 「2개」 · 「1개」
    def test_r10_count(self):
        self.assertEqual(ROW_COUNT.search(self.page()).group(1), "0개")
        self.make_two_categories()
        make_product("판매 중지", make_category("기타", "etc", display_order=3), is_active=False)
        self.assertEqual(ROW_COUNT.search(self.page()).group(1), "2개")
        self.assertEqual(ROW_COUNT.search(self.page("/products/?category=cake")).group(1), "1개")

    # 기능: 정가는 세 자리마다 쉼표를 찍어 보인다 (R11) · F-CATALOG-011 · T-CATALOG-011-FUNC-001
    # 경우: 정가 990 · 1000 · 4350 → 「990원」 · 「1,000원」 · 「4,350원」
    def test_r11_price(self):
        cake = make_category()
        for name, price in [("가", 990), ("나", 1000), ("다", 4350)]:
            make_product(name, cake, price=price)
        self.assertEqual([row["price"] for row in self.rows()], ["990원", "1,000원", "4,350원"])

    # 기능: 골드 회원에게만 회원가 칸이 보이고, 값은 10% 할인 후 10원 미만을 버린 금액이다 (R12) · F-PRICING-008 · T-PRICING-008-FUNC-001
    # 경우: 정가 4350 · 4000을 일반, 골드로 보기 → 일반은 회원가 칸 없음, 골드는 「3,910원」 · 「3,600원」
    def test_r12_member_price(self):
        cake = make_category("케이크", "cake")
        make_product("가", cake, price=4350)
        make_product("나", cake, price=4000)
        self.assertNotIn("member_price", self.row("가"))
        self.client.post("/member/tier/", {"tier": "gold"})
        for url in ["/products/", "/products/?category=cake"]:
            with self.subTest(url=url):
                self.assertEqual([row.get("member_price") for row in self.rows(url)], ["3,910원", "3,600원"])

    # 기능: 판매 중인 상품이 없으면 안내 문구가 보인다 (R13) · F-CATALOG-012 · T-CATALOG-012-FUNC-001
    # 경우: 상품 0개, 판매 중지만, 판매 중 1개 → 안내 보임, 안내 보임, 안내 없음
    def test_r13_empty(self):
        cake = make_category()
        self.assertIn(EMPTY_MESSAGE, self.page())
        make_product("판매 중지", cake, is_active=False)
        self.assertIn(EMPTY_MESSAGE, self.page())
        make_product("판매", cake)
        self.assertNotIn(EMPTY_MESSAGE, self.page())
