"""ID 검사: 매핑(notes/FEATURE_MAP.md)과 reservations 테스트 주석의 어긋남. 형식 · 중복은 catalog의 test_2_ids.py가 본다."""

from django.test import SimpleTestCase

from catalog.tests import ids


class ReservationIdTests(SimpleTestCase):
    # 매핑과 reservations 테스트 주석의 어긋남
    def test_reservation_tests_match_mapping(self):
        errors = ids.app_errors(ids.read_map(), ids.collect_tests("reservations"), "reservations")
        self.assertEqual(errors, [], "\n" + "\n".join(errors))
