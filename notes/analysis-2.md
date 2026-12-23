# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

## 결론
회원가 계산이 네 곳에 따로 적혀 있다. 장바구니는 10원 단위 반올림을 쓰고, 장바구니 · 주문 · 배너는 할인율 설정을 읽지 않는다.

## 원인과 값 대조 (골드, 호두 깜빠뉴 정가 4,350원, 2개)

| 화면 | 코드 | 식 | 계산값 | 잰 값 |
|---|---|---|---|---|
| 목록 | `catalog/templatetags/member.py:16-18` | 4,350 × 90 // 100 = 3,915 → 3,915 − 5 | 3,910원 | 3,910원 |
| 상세 | `catalog/shop_views.py:17-19` | 같은 식 | 3,910원 | 3,910원 |
| 장바구니 | `catalog/shop_views.py:70` | Decimal(4,350 × 0.9 = 3915.0).quantize(1E1, ROUND_HALF_UP) = 3,920, × 2 | 3,920원 / 7,840원 | 3,920원 / 7,840원 |
| 주문 | `catalog/shop_views.py:92` | int(4,350 × 0.9) // 10 × 10 = 3,910, × 2 | 7,820원 | 7,820원 |
| 배너 | `templates/partials/header_extra.html:11` | 고정 글자 | 「골드 회원 10% 할인」 | 같음 |

- 업무 규칙 P2는 10원 미만 버림이므로 3,915 → 3,910원이 맞다. 틀린 곳은 장바구니다.
- 주문은 10%라서 규칙과 같을 뿐이고 설정은 따르지 않는다.

## 15%로 바꿀 때 고칠 곳 (지금 코드)

| 구분 | 곳 | 안 고치면 15%에서 보이는 값 |
|---|---|---|
| 설정 | `bakery/settings.py:69` | (운영팀이 바꾸는 한 곳) |
| 그 밖 | `catalog/shop_views.py:70` 장바구니 | 3,920원 (규칙 3,690원) |
| 그 밖 | `catalog/shop_views.py:92` 주문 | 3,910원 (규칙 3,690원) |
| 그 밖 | `templates/partials/header_extra.html:11` 배너 | 「골드 회원 10% 할인」 (규칙 15%) |

- 합계 4곳(설정 1 + 그 밖 3). `measure-repro.json`의 「15%로 바꿀 곳」 4, 「설정 반영 화면」 2/5(목록 · 상세만 3,690원), 「하드코딩」 3곳과 일치한다.
- 「설정 참조」는 2곳(`catalog/shop_views.py:17`, `catalog/templatetags/member.py:16`)이다. 목표(G2)는 1곳이다.
- `shop_views.py:69,92`의 「10%」 주석은 동작과 무관하지만 코드와 함께 지워진다.

## 검색어와 결과

| 검색어 | 결과 |
|---|---|
| `MEMBER_DISCOUNT_RATES` | `bakery/settings.py:69`, `catalog/shop_views.py:17`, `catalog/templatetags/member.py:16` |
| `0.9`, `10%` (화면 코드) | `catalog/shop_views.py:69(주석),70,92`, `templates/partials/header_extra.html:11` |
| `member_price` | `catalog/templatetags/member.py:14`, `templates/catalog/product_list.html:22`, `templates/catalog/product_detail.html:9`, `catalog/shop_views.py:19,22` |
| `header_extra` | `templates/base.html:57` (catalog · reservations 화면이 모두 base를 상속) |
| `member_tier` | `catalog/context_processors.py:7-9`, `catalog/shop_views.py:16,36,60,80`, `templates/partials/header_extra.html:6,7,11`, `templates/catalog/product_list.html:22` |

`reservations/`에서는 할인 계산을 찾지 못했다.

## 고칠 방법 두 가지

| 항목 | A. 기존 `templatetags/member.py`로 모으기 (추천) | B. 새 파일 `catalog/pricing.py` |
|---|---|---|
| 바꾸는 파일 | 3개: `member.py`, `shop_views.py`, `header_extra.html` | 5개: `pricing.py`(새 파일), `member.py`, `shop_views.py`, `context_processors.py`, `header_extra.html` |
| 10% 화면 값(예상) | 장바구니만 3,920 → 3,910원, 합계 7,840 → 7,820원 | 같음 |
| 15%(예상, 재지 않음) | 설정 반영 5/5, 설정 참조 1, 하드코딩 0 | 같음 |
| 제약 1~4 | 지킴 | 지킴 |
| 위험 | 뷰가 템플릿 태그 모듈을 import한다(계층이 어색함). 공용 머리글에 `load member`가 빠지면 등급과 관계없이 모든 화면이 오류(필터는 템플릿을 읽을 때 확인한다) | 구조는 더 깔끔하지만 공용 context processor까지 바뀐다 |

추천은 A다. 화면 값이 같고 바꾸는 파일이 적다.

A의 내용
- `member.py`: `discount_rate(tier)`를 필터로 등록하고 설정은 여기서만 읽는다. `member_price`가 이것을 쓴다.
- `shop_views.py`: 상세 · 장바구니 · 주문이 `member_price(product.price, tier)`를 부른다. 안 쓰는 `settings` · `Decimal` import를 지운다. `product_detail`의 지역 변수 `member_price`는 함수 이름을 가리므로 정리한다.
- `header_extra.html`: `{% load member %}`를 넣고 `골드 회원 {{ member_tier|discount_rate }}% 할인`으로 쓴다.
- 장바구니 · 주문의 일반 등급 갈래는 남긴다. `member_price`는 0%에도 10원 미만을 버리므로 일반 등급에 부르면 P1이 깨질 수 있다.
- `member.py`의 주석 문자열(docstring)에 `settings.MEMBER_DISCOUNT_RATES`를 그대로 쓰지 않는다. 검사 도구가 설정 참조로 센다.

## 수정 파일
catalog/templatetags/member.py · catalog/shop_views.py · templates/partials/header_extra.html

## 건드리지 않을 파일
`bakery/settings.py`(제약 3), `catalog/context_processors.py`, `catalog/models.py`, `catalog/views.py`, `catalog/urls.py`, `catalog/templatetags/bakery_format.py`, `templates/base.html`, `templates/catalog/*`, `reservations/`, `templates/reservations/`, seed, 진단, 검증 도구

## 함께 영향받는 화면
상품 목록의 회원가 칸, 머리글을 쓰는 모든 화면(홈 · 목록 · 상세 · 장바구니 · 주문 완료 · 픽업 예약 · 예약 완료)

## 영향을 받는 기능 (지킬 기능 후보)
- 일반 등급에는 모든 화면에서 정가가 보인다 (P1)
- 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2)
- 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3)
- 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4)
- 머리글에서 회원 등급을 고르면 그 등급이 화면에 반영된다 (새 기능)
- 주문하면 주문 금액이 저장되고 장바구니가 비워진다 (새 기능)
- 빈 장바구니에는 안내가 보이고 주문이 만들어지지 않는다 (새 기능)
- 장바구니 · 주문 완료 · 픽업 예약 화면이 머리글과 함께 열린다 (새 기능)
- 상품 상세의 재료 · 재고 · 리뷰 표시 (문제 1 매핑에 있음)

## 참고
- DB 마이그레이션은 필요 없다. 이미 저장된 주문의 금액은 바뀌지 않는다.
- 운영팀이 설정을 15%로 바꾸면, `override_settings` 없이 10% 금액을 기대하는 테스트(`catalog/tests/test_1_features.py`의 `test_r12_member_price`)는 실패할 것이다(추측).
- 수정 뒤의 값과 5/5 · 1곳 · 0곳은 코드로 예상한 것이고 재지 않았다(추측).
