"""header.xml secCnt 와 실제 구역 파일 수가 어긋나면 한/글이 문서를 열지 못한다(2026-12-13 실측).

validate.py 가 INVALID 로 잡고, fix_namespaces.py 가 실제 구역 수로 맞추는지 본다.
"""

import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
TEMPLATE = ROOT / "assets" / "report-template.hwpx"
sys.path.insert(0, str(SCRIPTS))

from validate import validate


def _with_sec_cnt(src: Path, dst: Path, n: int) -> None:
    with (
        zipfile.ZipFile(src) as zin,
        zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout,
    ):
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "Contents/header.xml":
                data = re.sub(rb'secCnt="\d+"', f'secCnt="{n}"'.encode(), data, count=1)
            ctype = (
                zipfile.ZIP_STORED
                if item.filename in ("mimetype", "version.xml")
                else zipfile.ZIP_DEFLATED
            )
            zout.writestr(item.filename, data, compress_type=ctype)


def _sec_files(path: Path) -> int:
    with zipfile.ZipFile(path) as z:
        return sum(1 for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n))


def test_validate_flags_stale_sec_cnt(tmp_path):
    bad = tmp_path / "bad.hwpx"
    _with_sec_cnt(TEMPLATE, bad, _sec_files(TEMPLATE) + 1)
    errors = validate(str(bad))
    assert any("secCnt" in e for e in errors), errors


def test_fix_namespaces_restores_sec_cnt(tmp_path):
    bad = tmp_path / "bad.hwpx"
    _with_sec_cnt(TEMPLATE, bad, _sec_files(TEMPLATE) + 1)
    fixed = tmp_path / "fixed.hwpx"
    shutil.copy(bad, fixed)
    subprocess.run(
        [sys.executable, str(SCRIPTS / "fix_namespaces.py"), str(fixed), "--no-layout"],
        check=True,
        capture_output=True,
    )
    with zipfile.ZipFile(fixed) as z:
        m = re.search(rb'secCnt="(\d+)"', z.read("Contents/header.xml"))
    assert m and int(m.group(1)) == _sec_files(fixed)
    assert not any("secCnt" in e for e in validate(str(fixed)))
