"""문제 3 재현 테스트: 받으면 안 되는 픽업 예약이 들어온다. 고치기 전에는 실패하는 것이 맞다.

지금 시각은 2026-12-01(화) 14:00으로 고정한다. 매장은 본점(08:00~20:00, 월요일 휴무), 상품은 호두 깜빠뉴(하루 한도 12개)다.
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일
SLUG = "walnut-campagne"

DONE = "예약 완료"  # 접수되면 결과 문구가 이 말로 시작하고 확인 번호가 붙는다
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_CLOSED_MAIN = "선택한 날(월요일)은 본점 휴무일입니다."
MSG_CLOSED_GANGNAM = "선택한 날(일요일)은 강남점 휴무일입니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupProblemCase(TestCase):
    def setUp(self):
        self.enterContext(frozen_now(NOW))
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        self.product = make_product("호두 깜빠뉴", make_category("식빵", "bread"), slug=SLUG)
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)

    def prepare(self, prior=()):
        """subTest 한 행의 시작 상태: 예약을 비우고 먼저 있던 예약 [(픽업 일시, 수량)]만 넣는다."""
        Reservation.objects.all().delete()
        for when, quantity in prior:
            Reservation.objects.create(store=self.store, product=self.product, quantity=quantity, pickup_at=at(when), created_at=at(NOW))

    def assert_outcome(self, shown, expected, prior_count=0):
        """화면 문구와 저장된 수: 접수면 예약 · 알림이 1건씩 늘고, 거절이면 아무것도 늘지 않는다."""
        accepted = expected == DONE
        same = bool(re.fullmatch(r"예약 완료: 확인 번호 P\d{5}", shown)) if accepted else shown == expected
        self.assertTrue(same, f"규칙 「{expected}」 / 화면 「{shown}」")
        counts = saved_counts()
        want = {"reservations": prior_count + accepted, "notifications": int(accepted)}
        self.assertTrue(counts == want, f"저장된 수가 다르다: 기대 {want} / 실제 {counts}")


class ClosedWeekdayTests(PickupProblemCase):
    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    # 경우: 본점(월요일 휴무) 12-07(월) 11:00 · 12-06(일) 11:00 · 12-07(월) 07:59 · 12-07(월) 11개 → 휴무 안내 · 「예약 완료」 · 휴무 안내 · 수량 안내
    def test_c1_main_store_monday(self):
        rows = [
            ("2026-12-07", "11:00", 2, MSG_CLOSED_MAIN),
            ("2026-12-06", "11:00", 2, DONE),
            ("2026-12-07", "07:59", 2, MSG_CLOSED_MAIN),  # 휴무가 영업시간보다 먼저다(제약 1)
            ("2026-12-07", "11:00", 11, MSG_QUANTITY),  # 수량이 휴무보다 먼저다(제약 1)
        ]
        for pickup_date, pickup_time, quantity, expected in rows:
            with self.subTest(date=pickup_date, time=pickup_time, quantity=quantity):
                self.prepare()  # Given
                shown = reserve(self.client, self.store, SLUG, quantity, pickup_date, pickup_time)["message"]  # When
                self.assert_outcome(shown, expected)  # Then

    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-002
    # 경우: 강남점(일요일 휴무) 12-06(일) 11:00 · 12-05(토) 11:00 → 「선택한 날(일요일)은 강남점 휴무일입니다.」 · 「예약 완료」
    def test_c1_other_store_sunday(self):
        store = make_pickup_store("강남점", opens=8, closes=20, closed_weekday=6)
        for pickup_date, expected in [("2026-12-06", MSG_CLOSED_GANGNAM), ("2026-12-05", DONE)]:
            with self.subTest(date=pickup_date):
                self.prepare()  # Given
                shown = reserve(self.client, store, SLUG, 2, pickup_date, "11:00")["message"]  # When
                self.assert_outcome(shown, expected)  # Then


class DailyLimitTests(PickupProblemCase):
    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    # 경우: 12-02 12:00 예약, 같은 날 11:00 10개에 3개 · 2개, 08:00 10개에 3개, 다른 날 10개에 10개 → 「남은 수량 2개」 안내 · 「예약 완료」 · 「남은 수량 2개」 안내 · 「예약 완료」
    def test_c2_day_total(self):
        rows = [
            ("같은 날 11:00 10개", [("2026-12-02 11:00", 10)], 3, MSG_OVER),
            ("같은 날 11:00 10개", [("2026-12-02 11:00", 10)], 2, DONE),
            ("같은 날 08:00 10개", [("2026-12-02 08:00", 10)], 3, MSG_OVER),  # 저장 시각(UTC)으로는 전날이다
            ("다른 날 11:00 10개", [("2026-12-03 11:00", 10)], 10, DONE),
            ("다른 날 08:00 10개", [("2026-12-03 08:00", 10)], 10, DONE),  # 저장 시각(UTC)으로는 12-02다
        ]
        for case, prior, quantity, expected in rows:
            with self.subTest(case=case, quantity=quantity):
                self.prepare(prior)  # Given
                shown = reserve(self.client, self.store, SLUG, quantity, "2026-12-02", "12:00")["message"]  # When
                self.assert_outcome(shown, expected, prior_count=len(prior))  # Then
