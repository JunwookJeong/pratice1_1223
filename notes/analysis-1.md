# 문제 1 상품 목록 — 원인 분석

앱 코드는 고치지 않았다. 근거는 코드(파일:줄), `harness/CONTRACT-1.md` 「재현」, 서버의 `?sql=1` 쿼리 패턴이다.

## 1. 요청이 지나는 길

1. 주소: `catalog/urls.py:9` — `/products/` → `views.product_list`
2. 뷰: `catalog/views.py:27-40`
   - `:29` 판매 중 상품 쿼리를 만든다(`select_related` · `prefetch_related` 없음)
   - `:33` 종류를 골랐으면 종류 1건을 읽는다
   - `:37` `category_nav()`(`:9-13`) — 종류 필터, 쿼리 1번
   - 문맥 처리기 `catalog/context_processors.py:6-13`은 서명 쿠키 세션만 읽어 쿼리가 없다
3. 템플릿: `templates/catalog/product_list.html:17-28` — 상품마다 한 줄
4. 모델: `catalog/models.py:51-72` — 속성 세 개가 부를 때마다 쿼리를 낸다

## 2. 원인

목록의 상품 한 줄마다 쿼리가 5번 나간다(N+1 쿼리).

| 부르는 곳 (템플릿) | 쿼리를 내는 곳 | 상품당 |
|---|---|---|
| `product_list.html:20` `product.category.name` | `views.py:29`에 `select_related("category")`가 없다 | 1 |
| `product_list.html:23` `product.ingredient_names` | `models.py:54` `self.ingredients.order_by("name")` | 1 |
| `product_list.html:24` `product.stock_total` (`with`로 한 번) | `models.py:62` `filter(...).aggregate(...)` | 1 |
| `product_list.html:27` `product.rating_summary` (class 조건) | `models.py:68` `filter(...).aggregate(...)` | 1 |
| `product_list.html:27` `product.rating_summary` (칸의 글자) | 위와 같은 속성을 한 번 더 부른다(저장해 두지 않는다) | 1 |

`product.price|member_price:member_tier`(`:22`, `catalog/templatetags/member.py:14-18`)는 계산만 하고 쿼리가 없다.

### 계산과 측정 대조

- 고정 쿼리: 상품 목록 1 + 종류 필터 1 = 2. 종류를 골랐으면 종류 조회 1이 더해져 3.

| 화면 | 상품 수 | 계산 | 잰 값 |
|---|---|---|---|
| 케이크 | 20 | 5×20+3 = 103 | 103 |
| 식빵·하드빵 | 120 | 5×120+3 = 603 | 603 |
| 전체 | 600 | 5×600+2 = 3,002 | 3,002 |

`?sql=1`의 패턴별 횟수(전체): 리뷰 합계 1,200번(= 2×600), 종류 1건 600번, 재료 600번, 재고 합계 600번, 상품 목록 1번, 종류 필터 1번.

## 3. 고치는 방법 두 가지

| 비교 | A. 미리 읽기(prefetch) + 속성은 읽어 둔 값으로 계산 | B. DB에서 합계를 붙여 읽기(annotate · 서브쿼리) |
|---|---|---|
| 내용 | 뷰에 `select_related("category")`와 `prefetch_related`(재료 · 재고와 매장 · 리뷰). 속성 셋은 `.all()`을 Python에서 정렬 · 거르기 · 합산 | 뷰에서 재고 합계 · 별점 합계 · 리뷰 수를 서브쿼리로 붙이고, 재료는 따로 미리 읽는다 |
| 바꾸는 파일 | 2개: `catalog/views.py`, `catalog/models.py` | 3개: `views.py`, `models.py`, `product_list.html`(붙인 값의 이름이 읽기 전용 속성과 겹치면 오류라 새 이름이 필요하다) |
| 예상 쿼리 수(계산, 미확인) | 전체 5 · 종류 선택 6 | 전체 3 안팎 · 종류 선택 4 안팎 |
| 화면 글자 | 템플릿을 그대로 둔다. 반올림 코드(R5)도 그대로 | 템플릿과 속성의 연결을 다시 짜야 한다 |
| 주의점 | 목록 상품의 리뷰를 모두 메모리로 읽는다. 시간이 얼마나 줄지는 재 봐야 안다(추측) | 재고와 리뷰를 한 JOIN에서 합치면 합계가 부풀려진다 |

**추천: A.** 바꾸는 파일이 적고 템플릿을 그대로 두며, 완료 조건(상품 5개와 25개의 쿼리 수가 같고 8개 이하)을 만족할 것으로 계산된다.

A를 고를 때 지킬 것:

- 재료: Python `sorted()`는 지금의 SQLite 정렬(`order_by("name")`, 코드 값 순)과 순서가 같다.
- 재고: 매장까지 함께 읽어야 한다(`Stock` 쿼리에 `select_related("store")`). 아니면 재고마다 쿼리가 다시 생긴다.
- 별점: 숨김 리뷰를 Python에서 빼야 한다. `ROUND_HALF_UP`은 그대로 쓴다.
- 결과를 캐시에 저장하지 않는다(제약 2 · R7). 미리 읽기는 요청 한 번 안에서만 유지된다.
- 페이지를 나누지 않는다(제약 1).

## 4. 수정 범위

- 수정 파일: `catalog/views.py`, `catalog/models.py`
- 건드리지 않을 파일: `templates/`, `catalog/shop_views.py`, `catalog/templatetags/`, `catalog/context_processors.py`, `catalog/seeding.py`, `catalog/migrations/`, `reservations/`, `bakery/`, `harness/`, `docs/`

## 5. 영향이 가는 화면과 기능

- 상품 목록 `/products/`(전체 · 종류 선택): 표 전체가 새 쿼리에서 나온다.
- 상품 상세 `/products/<slug>/`: 리뷰 머리의 별점이 `rating_summary`를 함께 쓴다(`product_detail.html:21`). 아래 리뷰 글 목록은 `shop_views.py:26`의 별도 쿼리라 그대로다.
- `ingredient_names` · `stock_total`을 쓰는 곳은 목록 템플릿뿐이다(검색 결과). 상세의 재료 · 재고는 `shop_views.py:24-25`의 별도 쿼리다.
- 홈(`category_nav`), 장바구니, 주문, 픽업 예약은 바꿀 코드를 쓰지 않는다.

기능 목록과 근거는 `harness/CONTRACT-1.md` 「영향 범위」 표에 있다.

### 체크리스트(`notes/keep-1.md`)에 없는 기능

지금 체크리스트에는 「품절」(R4) 한 줄만 있다. 영향 범위 표의 나머지 기능(R1 · R2 · R3 · R5 · R6 · R7과 새 기능: 종류 칸, 종류 선택, 상품 수 표시, 정가 칸, 회원가 칸, 빈 목록 문구)은 없다.
