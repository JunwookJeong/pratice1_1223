"""문제 3 회귀 테스트: 픽업 예약에서 고친 뒤에도 그대로여야 하는 기능. 고치기 전후 모두 통과해야 한다.

지금 시각은 2026-12-01(화) 14:00으로 고정한다. 매장은 본점(08:00~20:00, 월요일 휴무), 상품은 호두 깜빠뉴(하루 한도 12개)다.
휴무 요일 판단(재현 테스트 C1)에 기대지 않도록 접수 · 영업시간 · 2시간 규칙은 화~토요일 픽업으로 확인한다.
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
MSG_RANGE = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."


def msg_over(left):
    return f"선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 {left}개)."


def status_rows(response):
    """화면 아래 「예약 현황」 표의 행: (픽업 날짜, 매장, 상품, 예약 합계, 하루 한도, 상태)."""
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", response.content.decode("utf-8"), flags=re.S):
        cells = re.findall(r'<td[^>]*data-col="\w+"[^>]*>(.*?)</td>', tr, flags=re.S)
        if cells:
            rows.append(tuple(" ".join(re.sub(r"<[^>]+>", "", cell).split()) for cell in cells))
    return rows


class PickupCase(TestCase):
    def setUp(self):
        self.enterContext(frozen_now(NOW))
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        self.product = make_product("호두 깜빠뉴", make_category("식빵", "bread"), slug=SLUG)

    def add_reservation(self, when, quantity, store=None, product=None):
        Reservation.objects.create(
            store=store or self.store, product=product or self.product, quantity=quantity,
            pickup_at=at(when), created_at=at(NOW),
        )

    def prepare(self, prior=(), limit=12):
        """subTest 한 행의 시작 상태: 예약과 한도를 비우고 한도(None이면 한도 행 없음)와 먼저 있던 예약만 넣는다."""
        Reservation.objects.all().delete()
        DailyCapacity.objects.all().delete()
        if limit is not None:
            DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=limit)
        for reservation in prior:
            self.add_reservation(*reservation)

    def book(self, quantity, pickup_date, pickup_time):
        return reserve(self.client, self.store, SLUG, quantity, pickup_date, pickup_time)["message"]

    def assert_outcome(self, shown, expected, prior_count=0):
        """화면 문구와 저장된 수: 접수면 예약 · 알림이 1건씩 늘고, 거절이면 아무것도 늘지 않는다."""
        accepted = expected == DONE
        same = bool(re.fullmatch(r"예약 완료: 확인 번호 P\d{5}", shown)) if accepted else shown == expected
        self.assertTrue(same, f"규칙 「{expected}」 / 화면 「{shown}」")
        counts = saved_counts()
        want = {"reservations": prior_count + accepted, "notifications": int(accepted)}
        self.assertTrue(counts == want, f"저장된 수가 다르다: 기대 {want} / 실제 {counts}")


class AcceptTests(PickupCase):
    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    # 경우: 12-02(수) 11:00, 2개 → 「예약 완료: 확인 번호」 · 예약 1건 · 알림 1건
    def test_ok_accept_and_save(self):
        self.prepare()  # Given
        shown = self.book(2, "2026-12-02", "11:00")  # When
        self.assert_outcome(shown, DONE)  # Then


class TimeTests(PickupCase):
    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    # 경우: 12-02(수) 19:30 · 19:31 · 08:00 · 07:59 → 19:30 · 08:00은 「예약 완료」, 19:31 · 07:59는 「픽업 시각은 08:00~19:30 사이여야 합니다.」
    def test_rp2_opening_hours(self):
        for pickup_time, expected in [("19:30", DONE), ("19:31", MSG_HOURS), ("08:00", DONE), ("07:59", MSG_HOURS)]:
            with self.subTest(time=pickup_time):
                self.prepare()  # Given
                shown = self.book(2, "2026-12-02", pickup_time)  # When
                self.assert_outcome(shown, expected)  # Then

    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    # 경우: 지금이 14:00일 때 오늘 16:00 · 15:59 → 「예약 완료」 · 「픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다.」
    def test_rp3_lead_time(self):
        for pickup_time, expected in [("16:00", DONE), ("15:59", MSG_LEAD)]:
            with self.subTest(time=pickup_time):
                self.prepare()  # Given
                shown = self.book(2, "2026-12-01", pickup_time)  # When
                self.assert_outcome(shown, expected)  # Then

    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    # 경우: 7일째(12-08) · 8일째(12-09) · 오늘(12-01) · 어제(11-30) → 7일째 · 오늘은 「예약 완료」, 8일째 · 어제는 「픽업은 오늘부터 7일 이내로만 예약할 수 있습니다.」
    def test_rp4_date_range(self):
        rows = [
            ("2026-12-08", "11:00", DONE),
            ("2026-12-09", "11:00", MSG_RANGE),
            ("2026-12-01", "16:00", DONE),
            ("2026-11-30", "11:00", MSG_RANGE),  # 월요일이지만 날짜 범위가 휴무보다 먼저다(제약 1)
        ]
        for pickup_date, pickup_time, expected in rows:
            with self.subTest(date=pickup_date):
                self.prepare()  # Given
                shown = self.book(2, pickup_date, pickup_time)  # When
                self.assert_outcome(shown, expected)  # Then


class QuantityTests(PickupCase):
    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    # 경우: 1개 · 10개 · 0개 · 11개 → 1개 · 10개는 「예약 완료」, 0개 · 11개는 「한 번에 1~10개까지 예약할 수 있습니다.」
    def test_rp5_quantity(self):
        for quantity, expected in [(1, DONE), (10, DONE), (0, MSG_QUANTITY), (11, MSG_QUANTITY)]:
            with self.subTest(quantity=quantity):
                self.prepare()  # Given
                shown = self.book(quantity, "2026-12-02", "11:00")  # When
                self.assert_outcome(shown, expected)  # Then


class CapacityTests(PickupCase):
    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    # 경우: 한도 12개, 같은 시각에 10개가 있을 때 2개 · 3개, 12개가 있을 때 1개 → 「예약 완료」 · 「남은 수량 2개」 안내 · 「남은 수량 0개」 안내
    def test_rp6_same_time_limit(self):
        for already, quantity, expected in [(10, 2, DONE), (10, 3, msg_over(2)), (12, 1, msg_over(0))]:
            with self.subTest(already=already, quantity=quantity):
                self.prepare([("2026-12-02 12:00", already)])  # Given
                shown = self.book(quantity, "2026-12-02", "12:00")  # When
                self.assert_outcome(shown, expected, prior_count=1)  # Then

    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-002
    # 경우: 한도 행 없이 19개가 있을 때 1개 · 2개, 다른 날 · 다른 매장 · 다른 상품의 10개가 있을 때 10개 → 「예약 완료」 · 「남은 수량 1개」 안내 · 나머지는 「예약 완료」
    def test_rp6_default_limit_and_scope(self):
        other_store = make_pickup_store("강남점", opens=8, closes=20, closed_weekday=6)
        other_product = make_product("우유 식빵", self.product.category, slug="milk-bread")
        rows = [
            ("기본 한도를 딱 채움", None, [("2026-12-02 12:00", 19)], 1, DONE),
            ("기본 한도를 넘음", None, [("2026-12-02 12:00", 19)], 2, msg_over(1)),
            ("다른 날", 12, [("2026-12-03 12:00", 10)], 10, DONE),
            ("다른 매장", 12, [("2026-12-02 12:00", 10, other_store)], 10, DONE),
            ("다른 상품", 12, [("2026-12-02 12:00", 10, None, other_product)], 10, DONE),
        ]
        for case, limit, prior, quantity, expected in rows:
            with self.subTest(case=case):
                self.prepare(prior, limit=limit)  # Given
                shown = self.book(quantity, "2026-12-02", "12:00")  # When
                self.assert_outcome(shown, expected, prior_count=len(prior))  # Then


class PriorityTests(PickupCase):
    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    # 경우: 11개+8일째+07:59 · 8일째+07:59 · 오늘 07:59 · 오늘 15:59+한도 초과 · 19:31+한도 초과 → 차례로 수량 · 날짜 범위 · 영업시간 · 2시간 · 영업시간 안내 하나만
    def test_prio_first_message_only(self):
        rows = [
            ("수량 + 날짜 + 시각", 11, "2026-12-09", "07:59", [], MSG_QUANTITY),
            ("날짜 + 시각", 2, "2026-12-09", "07:59", [], MSG_RANGE),
            ("영업시간 + 2시간", 2, "2026-12-01", "07:59", [], MSG_HOURS),
            ("2시간 + 한도", 3, "2026-12-01", "15:59", [("2026-12-01 15:59", 10)], MSG_LEAD),
            ("영업시간 + 한도", 3, "2026-12-02", "19:31", [("2026-12-02 19:31", 10)], MSG_HOURS),
        ]
        for case, quantity, pickup_date, pickup_time, prior, expected in rows:
            with self.subTest(case=case):
                self.prepare(prior)  # Given
                shown = self.book(quantity, pickup_date, pickup_time)  # When
                self.assert_outcome(shown, expected, prior_count=len(prior))  # Then


class StatusTableTests(PickupCase):
    STORE = "본점 (08:00~20:00, 월요일 휴무)"

    # 기능: 예약 현황 표는 픽업 날짜 · 매장 · 상품별 예약 합계와 하루 한도를 보여 주고, 넘으면 「한도 초과」로 표시한다 (ST1) · F-PICKUP-010 · T-PICKUP-010-FUNC-001
    # 경우: 12-02 11:00 10개와 12-03 08:00 1개가 있을 때 12-02 11:00에 2개 접수 후 3개 거절 → 완료 화면과 거절 화면 모두 12-02 「12개」 · 12-03 「1개」, 한도 「12개」, 「정상」
    def test_st1_table_after_accept_and_reject(self):
        self.prepare([("2026-12-02 11:00", 10), ("2026-12-03 08:00", 1)])  # Given
        data = {"store": self.store.pk, "product": SLUG, "quantity": 2, "pickup_date": "2026-12-02", "pickup_time": "11:00"}
        done = self.client.post("/reservations/new/", data)  # When
        rejected = self.client.post("/reservations/new/", {**data, "quantity": 3})
        expected = [
            ("12-02(수)", self.STORE, "호두 깜빠뉴", "12개", "12개", "정상"),
            ("12-03(목)", self.STORE, "호두 깜빠뉴", "1개", "12개", "정상"),
        ]
        self.assertContains(done, "예약 완료: 확인 번호")  # Then
        self.assertContains(rejected, msg_over(0))
        for screen, response in [("완료 화면", done), ("거절 화면", rejected)]:
            with self.subTest(screen=screen):
                rows = status_rows(response)
                self.assertTrue(rows == expected, f"{screen}의 현황 표: {rows}")

    # 기능: 예약 현황 표는 픽업 날짜 · 매장 · 상품별 예약 합계와 하루 한도를 보여 주고, 넘으면 「한도 초과」로 표시한다 (ST1) · F-PICKUP-010 · T-PICKUP-010-FUNC-002
    # 경우: 같은 날 두 시각의 합계 12개 · 13개(한도 12) · 20개 · 21개(한도 행 없음) → 「정상」 · 「한도 초과」 · 「정상」 · 「한도 초과」
    def test_st1_table_limit_state(self):
        rows = [
            (12, 10, 2, "12개", "12개", "정상"),
            (12, 10, 3, "13개", "12개", "한도 초과"),
            (None, 10, 10, "20개", "20개", "정상"),
            (None, 10, 11, "21개", "20개", "한도 초과"),
        ]
        for limit, first, second, total, shown_limit, state in rows:
            with self.subTest(total=total, limit=shown_limit):
                self.prepare([("2026-12-02 11:00", first), ("2026-12-02 12:00", second)], limit=limit)  # Given
                response = self.client.get("/reservations/new/")  # When
                seen = status_rows(response)  # Then
                expected = [("12-02(수)", self.STORE, "호두 깜빠뉴", total, shown_limit, state)]
                self.assertTrue(seen == expected, f"현황 표: {seen}")
