"""ID 검사: 매핑(notes/FEATURE_MAP.md)의 형식 · 중복, catalog 테스트 주석과의 어긋남(문제 1 · 2 · 공통), 검사기 자체의 동작."""

from django.test import SimpleTestCase

from catalog.tests import ids

HEADER = "## 기능 매핑\n\n| 기능 ID | 기능 | 코드 | 테스트 | 번호 |\n|---|---|---|---|---|\n"
NAME = "골드 회원가는 할인한 값이다"
CASE = "정가 4350, 골드 → 「3,910원」"
LABEL = "catalog.tests.test_1_features.PriceTests.test_r12_price"
FIRST = f"# 기능: {NAME} (R12) · F-PRICING-008 · T-PRICING-008-FUNC-001"
SECOND = f"# 경우: {CASE}"
ENTRY = f"T-PRICING-008-FUNC-001 → {LABEL} ({CASE})"
SMOKE = "catalog.tests.test_smoke.SmokeTest.test_pages_open"


def row(feature_id="F-PRICING-008", tests=ENTRY, contract="CONTRACT-1 R12", name=NAME):
    return f"| {feature_id} | {name} | 코드 | {tests} | {contract} |\n"


def rows(*lines):
    return ids.load_rows(HEADER + "".join(lines))


class MappingTests(SimpleTestCase):
    def assertNoErrors(self, errors):
        self.assertEqual(errors, [], "\n" + "\n".join(errors))

    # 매핑의 ID 형식 · 중복 · 「경우 → 정답」
    def test_mapping_format_and_duplicates(self):
        self.assertNoErrors(ids.mapping_errors(ids.read_map()))

    # 매핑과 catalog 테스트 주석의 어긋남
    def test_catalog_tests_match_mapping(self):
        self.assertNoErrors(ids.app_errors(ids.read_map(), ids.collect_tests("catalog"), "catalog"))


class CheckerTests(SimpleTestCase):
    def assertFound(self, errors, text):
        self.assertTrue(any(text in error for error in errors), f"「{text}」를 잡지 못했다: {errors}")

    def errors_for(self, comment, mapping=None, label=LABEL):
        return ids.app_errors(mapping or rows(row()), {label: comment}, "catalog")

    # 통과: 문제 1 테스트의 주석 두 줄이 매핑과 같다
    def test_accepts_problem_1(self):
        good = rows(row())
        self.assertEqual(ids.mapping_errors(good), [])
        self.assertEqual(self.errors_for([FIRST, SECOND], good), [])

    # 통과: 두 줄 위의 다른 주석은 상관없고, 검증 기준에 없는 공통 기능은 (번호)가 없다
    def test_accepts_extra_comment_and_common(self):
        self.assertEqual(self.errors_for(["# 설명", FIRST, SECOND]), [])
        common = rows(row("F-COMMON-001", f"T-COMMON-001-FUNC-001 → {SMOKE} (화면 열기 → 200)", "—", "화면이 열린다"))
        self.assertEqual(ids.mapping_errors(common), [])
        comment = ["# 기능: 화면이 열린다 · F-COMMON-001 · T-COMMON-001-FUNC-001", "# 경우: 화면 열기 → 200"]
        self.assertEqual(self.errors_for(comment, common, SMOKE), [])

    # 통과: 테스트 칸이 빈 행은 건너뛴다
    def test_skips_empty_rows(self):
        empty = rows(row(tests=""))
        self.assertEqual(ids.mapping_errors(empty), [])
        self.assertEqual(ids.app_errors(empty, {}, "catalog"), [])

    # 잡음: 주석이 없는 문제 1 테스트, 「경우」 줄이 없는 테스트
    def test_rejects_missing_comment(self):
        self.assertFound(self.errors_for([]), "「# 경우:」 줄이 없다")
        self.assertFound(self.errors_for([FIRST]), "「# 경우:」 줄이 없다")
        self.assertFound(self.errors_for([f"# 기능: {NAME} (R12)"]), "「# 경우:」 줄이 없다")

    # 잡음: 주석의 ID · 기능 이름 · 번호 · 경우가 매핑과 다르다
    def test_rejects_comment_mismatch(self):
        for comment in ([FIRST.replace("FUNC-001", "FUNC-002"), SECOND],
                        [FIRST.replace("F-PRICING-008", "F-PRICING-009"), SECOND],
                        [FIRST.replace(NAME, "다른 이름"), SECOND],
                        [FIRST.replace("(R12)", "(R11)"), SECOND],
                        [FIRST, "# 경우: 정가 4350 → 「3,920원」"],
                        [SECOND, FIRST]):
            with self.subTest(comment=comment):
                self.assertFound(self.errors_for(comment), "매핑과 다르다")

    # 잡음: 함수 이름과 검증 기준 번호, 매핑에만 있거나 파일에만 있는 테스트
    def test_rejects_name_and_presence(self):
        self.assertFound(self.errors_for([FIRST, SECOND], rows(row(contract="CONTRACT-1 R11"))), "테스트 이름이 어긋난다")
        self.assertFound(ids.app_errors(rows(row()), {}, "catalog"), "매핑의 테스트가 없다")
        self.assertFound(self.errors_for([FIRST, SECOND], rows(row(tests=""))), "매핑에 없는 테스트")

    # 잡음: 매핑의 틀린 형식 · 빠진 「경우 → 정답」 · 빠진 검증 기준 번호
    def test_rejects_bad_mapping(self):
        self.assertFound(ids.mapping_errors(rows(row("F-PRICE-1", ""))), "기능 ID 형식")
        self.assertFound(ids.mapping_errors(rows(row(tests=ENTRY.replace("FUNC", "UNIT")))), "테스트 ID 형식")
        self.assertFound(ids.mapping_errors(rows(row(tests=f"T-PRICING-008-FUNC-001 → {LABEL}"))), "(경우 → 정답)이 없다")
        self.assertFound(ids.mapping_errors(rows(row(contract="—"))), "검증 기준 번호")

    # 잡음: 중복과 다른 기능의 테스트 ID
    def test_rejects_duplicates(self):
        self.assertFound(ids.mapping_errors(rows(row(), row())), "기능 ID 중복")
        self.assertFound(ids.mapping_errors(rows(row("F-PRICING-002"))), "다른 기능의 테스트 ID")
