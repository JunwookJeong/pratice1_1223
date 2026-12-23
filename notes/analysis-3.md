# 문제 3 원인 분석 — 받으면 안 되는 픽업 예약

## 결론
증상 둘(요일 · 한도)의 원인은 서로 다르다. 둘 다 `reservations/views.py`의 `reservation_new`에 있다.

## 요청 경로
`/reservations/new/` → `bakery/urls.py:5` → `reservations/urls.py:8` → `views.reservation_new` → 규칙 판단(`views.py:46-70`) → 거절이면 `reservations/new.html`, 접수면 저장 · 알림(`views.py:78-83`) 후 `reservations/done.html`. 두 화면 모두 `reservations/_status.html`(「예약 현황」 표, `status.daily_status`)을 포함한다.

## 원인 1 — 휴무 요일의 번호 체계가 다르다
- `views.py:51`: `elif int(pickup_date.strftime("%w")) == setting.closed_weekday:`
- `%w`는 0=일, 1=월 … 6=토다. 설정 `closed_weekday`는 0=월 … 6=일이다(`models.py:14`, `seeding.py:11`).
- `views.py:52`의 안내는 `WEEKDAYS[setting.closed_weekday]`(0=월)라서 문구에는 「월」이 나온다.

## 원인 2 — 하루 합계를 같은 시각의 예약만으로 낸다
- `views.py:66`: `Reservation.objects.filter(store=store, product=product, pickup_at=pickup_at)`
- `pickup_at`은 날짜 + 시각이다(`views.py:42`). 규칙 RP6은 그날 하루 합계다.

## 본 것과 대조 (본점: 휴무 설정 0, 호두 깜빠뉴 한도 12)

| 본 것 | 코드대로 계산 | 결과 |
|---|---|---|
| 월요일(12-07) 예약이 받아짐 | `%w` = 1, 1 == 0 거짓 → 영업시간 · 2시간 · 한도 통과 | 예약 완료. 일치 |
| 일요일(12-06)이 「월요일 휴무」로 거절 | `%w` = 0, 0 == 0 참, `WEEKDAYS[0]` = 「월」 | 「선택한 날(월요일)은 본점 휴무일입니다.」 일치 |
| 시각만 바꿔 20개 접수 | 11:00: already 0, 0+10 ≤ 12 접수. 12:00: `pickup_at`=12:00인 예약 0건, 0+10 ≤ 12 접수 | 합계 20 > 12, 현황 표 「한도 초과」(`status.py:39`). 일치 |

`harness/CONTRACT-3.md` 「재현」의 5개 경우도 같은 식으로 설명된다.

| 경우 | 계산 | 잰 값 |
|---|---|---|
| 월요일 2개 | 1 ≠ 0 | 예약 완료(다름) |
| 일요일 2개 | 0 = 0 | 휴무 거절(다름) |
| 11:00 10개 있음, 12:00 3개 | already 0, 3 ≤ 12 | 예약 완료(다름) |
| 11:00 10개 있음, 12:00 2개 | already 0, 2 ≤ 12 | 예약 완료(우연히 같음) |
| 12-03에 10개 있음, 12-02 10개 | already 0, 10 ≤ 12 | 예약 완료(우연히 같음) |

## 한 원인인가
아니다. 두 조건은 다른 줄이고 서로의 값을 쓰지 않는다.
- 요일(51줄)만 고치면: 66줄이 그대로라 11:00 10개 + 12:00 10개가 계속 접수된다.
- 한도(66줄)만 고치면: 51줄이 그대로라 월요일 접수와 일요일 거절이 남는다.

## 다른 매장에도 같은 요일 오류가 있다 (코드로 계산, 화면 확인은 안 함)
설정값 c일 때 거절되는 날은 실제 휴무일의 전날이다.

| 매장 | 설정 휴무 | 지금 거절되는 요일 | 지금 잘못 받는 요일 |
|---|---|---|---|
| 본점 등 설정 0 | 월 | 일 | 월 |
| 강남점(6) | 일 | 토 | 일 |
| 판교점(1) | 화 | 월 | 화 |
| 일산점(2) | 수 | 화 | 수 |

## 검색어와 결과
- `closed_weekday|weekday`: `views.py:51-52`(판단), `models.py:14,18`(정의 · 표시), `status.py:30`(날짜의 요일 표시, `weekday()` 사용), `seeding.py:34,43`, `tests/flow.py:40,42`, `migrations/0001_initial.py:31`. 휴무 판단은 `views.py:51` 한 곳이다.
- `pickup_at`: `views.py:42,60,66,78,82`, `models.py:36`, `status.py:23,25`, `done.html:8`. 한도 합계 판단은 `views.py:66` 한 곳이다. `status.py:25-26`은 이미 서울 시각 날짜로 묶는다.
- `daily_status`: `views.py:13,26,38,74,84`, `status.py:15`.
- `reservation_new`: `urls.py:8`, `views.py:18`, `status.py:3`(설명 글).

## 고칠 방법 비교

| 항목 | A. views.py의 두 조건만 수정 (추천) | B. 판단을 공용 코드로 옮김 |
|---|---|---|
| 내용 | 51줄 `pickup_date.weekday()`, 66줄 `pickup_at__date=pickup_date` | 휴무 판단을 `PickupSetting` 메서드로, 그날 합계를 `status.py` 함수로 만들어 판단과 표가 함께 씀 |
| 바꾸는 파일 | 1개(views.py) | 3개(views.py, models.py, status.py) |
| 재현 5건(추측, 손계산) | 2 → 5 | 2 → 5 |
| 화면 문구 · 우선순위 | 그대로 | 그대로여야 함 |
| 마이그레이션 | 없음 | 없음(메서드만 추가) |
| 제약 1~3 | 지킴 | 지킬 수 있음 |
| 위험 | 작음 | 표시 전용인 `status.py`가 판단에 들어오고 영향 범위가 커짐 |

추천: A. 화면 값과 구조를 그대로 두고 바꾸는 파일이 적다.

A의 손계산: 월요일 `weekday()` = 0 = 0 → 거절. 일요일 6 ≠ 0 → 접수. 10+3 = 13 > 12 → 「남은 수량 2개」. 10+2 = 12 → 접수. 다른 날 예약은 합산에서 빠져 접수.
`pickup_at__date`는 USE_TZ에서 현재 시간대(`TIME_ZONE` = Asia/Seoul)의 날짜로 비교한다. 별도 시간대 활성화 코드는 읽은 파일에서 보지 못했다.

## 범위
- 수정 파일: `reservations/views.py`
- 건드리지 않을 파일: `reservations/status.py`, `models.py`, `urls.py`, `migrations/`, `seeding.py`, `templates/`, `bakery/`, `catalog/`, `harness/*.py`, 테스트 폴더
- 함께 영향받는 화면: 다른 화면은 없음. `/reservations/new/`의 거절 안내 · 예약 완료 · 「예약 현황」 표만 해당. 이미 저장된 한도 초과 예약은 남는다.

## 영향을 받는 기능 (지킬 기능 후보)
- 휴무 요일 판단(C1), 하루 한도(C2, RP6)
- 접수 · 저장 · 알림(OK), 영업시간(RP2), 2시간(RP3)
- 안내 우선순위(PRIO), 같은 함수의 수량(RP5) · 날짜 범위(RP4)
- 「예약 현황」 표(새 기능)

## 그 밖 (이번 범위 밖)
- `mutate.py`가 찾는 줄(`p3_pickup.py:94-124`)은 A에서 바뀌지 않는다.
- 추측: 한도 확인과 저장 사이에 잠금이 없어(`views.py:65-78`) 동시에 들어온 두 예약이 한도를 넘을 수 있다. 본 세 결과의 원인은 아니고 재현하지 않았다.
