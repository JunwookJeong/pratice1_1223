"""ID 검사 공통 로직: notes/FEATURE_MAP.md 와 테스트 주석의 기능 ID · 테스트 ID(CLAUDE.md 「ID 규칙」).

테스트 하나의 주석은 함수(데코레이터) 바로 위의 두 줄이다.

    # 기능: <매핑의 기능 이름> (<검증 기준 번호>) · <기능 ID> · <테스트 ID>     검증 기준에 없는 공통 기능은 (번호)가 없다
    # 경우: <매핑의 테스트 이름 뒤 괄호와 같은 글 — 입력 → 정답>

파일을 읽기만 한다. 결과는 사람이 읽는 오류 줄의 목록이고, 빈 목록이면 어긋난 곳이 없다.
"""

import ast
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAP_PATH = ROOT / "notes" / "FEATURE_MAP.md"

_DOMAIN = r"(?:CATALOG|PRICING|PICKUP|COMMON)"
_NNN = r"(?!000)\d{3}"
FEATURE_ID = re.compile(rf"F-{_DOMAIN}-{_NNN}")
TEST_ID = re.compile(rf"T-({_DOMAIN}-{_NNN})-(?:FUNC|REG|INT|PERF)-{_NNN}")
ID_TOKEN = re.compile(r"\b[FT]-[A-Z]+-[A-Za-z0-9-]+")  # 형식이 틀린 ID까지 주석에서 찾는다
CONTRACT_NUMBER = re.compile(r"CONTRACT-(\d) ([A-Z]+\d*)")
NO_CONTRACT = "—"  # 검증 기준에 번호가 없는 공통(COMMON) 기능
ENTRY = re.compile(r"(?P<test_id>[^→]+?)\s*→\s*`?(?P<label>[\w.]+)`?(?:\s+\((?P<case>.*)\))?")


def load_rows(text):
    """「## 기능 매핑」 표의 행: {"id", "name", "tests": [(테스트 ID, 라벨, 경우)], "contract", "bad": [읽지 못한 것]}."""
    rows, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip() == "기능 매핑"
            continue
        if not (inside and line.startswith("|")):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] == "기능 ID" or all(set(cell) <= set("-: ") for cell in cells):
            continue
        if len(cells) != 5:
            rows.append({"id": cells[0], "name": "", "tests": [], "contract": "",
                         "bad": [f"칸이 5개가 아니다({len(cells)}개)"]})
            continue
        row = {"id": cells[0], "name": cells[1], "tests": [], "contract": cells[4], "bad": []}
        for entry in filter(None, (part.strip() for part in cells[3].split("<br>"))):
            match = ENTRY.fullmatch(entry)
            if match:
                row["tests"].append((match["test_id"], match["label"], (match["case"] or "").strip()))
            else:
                row["bad"].append(f"「테스트 ID → 이름 (경우 → 정답)」 꼴이 아니다: {entry}")
        rows.append(row)
    return rows


def mapping_errors(rows):
    """매핑 표만 보고 알 수 있는 것: 형식 · 중복 · 「경우 → 정답」 · 기능 ID와 테스트 ID의 어긋남."""
    errors = [] if rows else ["매핑에 「## 기능 매핑」 표의 행이 없다"]
    for row in rows:
        errors += [f"{row['id']}: {bad}" for bad in row["bad"]]
        if not FEATURE_ID.fullmatch(row["id"]):
            errors.append(f"기능 ID 형식이 틀렸다: {row['id']}")
        common = row["id"].startswith("F-COMMON-") and row["contract"] == NO_CONTRACT
        if row["tests"] and not (common or CONTRACT_NUMBER.fullmatch(row["contract"])):
            errors.append(f"{row['id']}: 검증 기준 번호가 「CONTRACT-N 번호」 꼴이 아니다: {row['contract']}")
        for test_id, label, case in row["tests"]:
            match = TEST_ID.fullmatch(test_id)
            if not match:
                errors.append(f"{row['id']}: 테스트 ID 형식이 틀렸다: {test_id}")
            elif f"F-{match.group(1)}" != row["id"]:
                errors.append(f"{row['id']}: 다른 기능의 테스트 ID다: {test_id}")
            if "→" not in case:
                errors.append(f"{row['id']}: 테스트 이름 뒤에 (경우 → 정답)이 없다: {label}")
    entries = [entry for row in rows for entry in row["tests"]]
    for title, values in (("기능 ID", [row["id"] for row in rows]),
                          ("테스트 ID", [test_id for test_id, _, _ in entries]),
                          ("테스트 이름", [label for _, label, _ in entries])):
        errors += [f"{title} 중복: {value}" for value, count in Counter(values).items() if count > 1]
    return errors


def collect_tests(app, root=ROOT):
    """{라벨: [테스트 바로 위에 이어진 주석 줄]} — <app>/tests/test_*.py를 읽는다. ID 검사 파일(*_ids.py)은 뺀다."""
    found = {}
    for file in sorted((root / app / "tests").glob("test_*.py")):
        if file.stem.endswith("_ids"):
            continue
        source = file.read_text(encoding="utf-8")
        lines = source.splitlines()
        for cls in (node for node in ast.parse(source).body if isinstance(node, ast.ClassDef)):
            for func in cls.body:
                if not (isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) and func.name.startswith("test_")):
                    continue
                above = min([func.lineno, *(d.lineno for d in func.decorator_list)]) - 2  # def(데코레이터) 바로 윗줄
                comment = []
                while above >= 0 and lines[above].strip().startswith("#"):
                    comment.insert(0, lines[above].strip())
                    above -= 1
                found[f"{app}.tests.{file.stem}.{cls.name}.{func.name}"] = comment
    return found


def expected_comment(row, test_id, case):
    """매핑의 그 테스트에 맞는 주석 두 줄."""
    number = CONTRACT_NUMBER.fullmatch(row["contract"])
    suffix = f" ({number.group(2)})" if number else ""
    return [f"# 기능: {row['name']}{suffix} · {row['id']} · {test_id}", f"# 경우: {case}"]


def app_errors(rows, tests, app):
    """한 앱의 테스트와 매핑을 맞춰 본다: 주석 ID ↔ 매핑 ↔ 함수 이름 ↔ 「경우」 줄. 테스트 칸이 빈 행은 건너뛴다."""
    errors, mapped = [], {}
    for row in rows:
        for test_id, label, case in row["tests"]:
            if not label.startswith(f"{app}."):
                continue
            mapped[label] = expected_comment(row, test_id, case)
            if label not in tests:
                errors.append(f"{row['id']}: 매핑의 테스트가 없다: {label}")
                continue
            number = CONTRACT_NUMBER.fullmatch(row["contract"])
            if number:
                _, _, module, _, name = label.split(".")  # <app>.tests.<파일>.<클래스>.<테스트>
                if not (module.startswith(f"test_{number.group(1)}_") and name.startswith(f"test_{number.group(2).lower()}_")):
                    errors.append(f"{row['id']}: 검증 기준 번호 {row['contract']}와 테스트 이름이 어긋난다: {label}")

    in_comments = Counter()
    for label, comment in tests.items():
        ids = [token for line in comment for token in ID_TOKEN.findall(line)]
        in_comments.update(token for token in ids if token.startswith("T-"))
        errors += [f"{label}: 주석의 ID 형식이 틀렸다: {token}" for token in ids
                   if not (FEATURE_ID.fullmatch(token) or TEST_ID.fullmatch(token))]
        if label not in mapped:
            errors.append(f"{label}: 매핑에 없는 테스트다")
        elif not any(line.startswith("# 경우:") for line in comment):
            errors.append(f"{label}: 「# 경우:」 줄이 없다")
        elif comment[-2:] != mapped[label]:
            errors.append(f"{label}: 주석 두 줄이 매핑과 다르다. 맞는 주석: {' / '.join(mapped[label])}")
    errors += [f"주석의 테스트 ID 중복: {test_id}" for test_id, count in in_comments.items() if count > 1]
    return errors


def read_map():
    return load_rows(MAP_PATH.read_text(encoding="utf-8"))
