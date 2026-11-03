"""hwpx, hwp 를 한글(한컴오피스) COM 으로 열어 PDF 로 저장하고 쪽수를 출력한다. 포커스를 빼앗지 않는다.

    python hangul_pdf.py <입력.hwpx|hwp> [-o 출력.pdf] [--timeout 초]

출력을 주지 않으면 입력 옆에 <이름>_한글.pdf 로 저장한다(rhwp 미리보기 PDF 를 덮지 않게).
쪽수와 줄 끝을 한글 기준으로 맞춰야 하는 제출 서식의 확인용이다(SKILL.md 44). 한글이 설치된 Windows 에서만 돈다.

왜 이 스크립트를 쓰나: 한글은 COM 으로 띄워도 「빈 문서 1 - 한글」이 뜰 때와 종료될 때 전경을 가져가고,
종료될 때는 직전 앱이 앞으로 나와 사용자 작업 창을 빼앗는다(Visible=False 로는 막지 못한다).
그래서 ~/.claude/references/hidden_desktop.py 의 숨은 데스크톱 자식 프로세스에서 연다.
세션마다 COM 코드를 새로 짜다 숨은 데스크톱을 빠뜨린 일이 반복돼 스킬에 둔다(2026-11-04).
"""

import argparse
import os
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REFERENCES = Path(__file__).resolve().parents[3] / "references"  # hidden_desktop.py


def save_pdf_here(src: Path, pdf: Path) -> None:
    import win32com.client

    hwp = win32com.client.DispatchEx(
        "HWPFrame.HwpObject"
    )  # 새 인스턴스라 Quit 이 사용자 문서를 닫지 않는다
    try:
        hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModule")
        # 형식을 비워 두면 깨진 파일을 텍스트 문서로 열어 PDF 를 만들어 버린다(2026-11-04 실측)
        # 확장자가 아니라 내용으로 고른다. 내용이 HWPX(ZIP)인 .hwp 가 섞여 있다(SKILL.md 확장자 위장 함정)
        fmt = "HWPX" if zipfile.is_zipfile(src) else "HWP"
        ok = hwp.Open(str(src), fmt, "forceopen:true")
        # 열기에 실패해도 SaveAs 는 빈 문서로 성공한다. 열린 문서가 입력인지 확인한다
        if not ok or os.path.normcase(
            os.path.abspath(hwp.Path or "")
        ) != os.path.normcase(str(src)):
            raise RuntimeError(f"한글이 문서를 열지 못했다: {src}")
        print("쪽수:", hwp.PageCount)
        hwp.SaveAs(str(pdf), "PDF", "")
        hwp.Clear(1)
    finally:
        hwp.Quit()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src")
    ap.add_argument("-o", "--out")
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument(
        "--here", action="store_true", help=argparse.SUPPRESS
    )  # 숨은 데스크톱의 자식
    a = ap.parse_args()
    src = Path(
        a.src
    ).resolve()  # 한글 COM 서버는 cwd 가 한컴 폴더라 절대 경로가 필요하다
    pdf = Path(a.out).resolve() if a.out else src.with_name(src.stem + "_한글.pdf")
    if a.here:
        save_pdf_here(src, pdf)
        return
    if sys.platform != "win32":
        sys.exit("한글 COM 은 Windows 에서만 쓸 수 있다.")
    if not src.exists():
        sys.exit(f"입력이 없다: {src}")
    pdf.unlink(missing_ok=True)  # 남은 옛 PDF 를 결과로 착각하지 않게
    sys.path.insert(0, str(REFERENCES))
    try:
        import hidden_desktop
    except ImportError:
        hidden_desktop = None
    if hidden_desktop and hidden_desktop.available():
        try:
            hidden_desktop.delegate(
                __file__, "--here", src, "-o", pdf, timeout=a.timeout
            )
        except RuntimeError as e:
            sys.exit(str(e))
    else:
        print(
            "[경고] hidden_desktop.py 가 없어 현재 데스크톱에서 한글을 띄운다. 포커스가 넘어갈 수 있다."
        )
        save_pdf_here(src, pdf)
    if not pdf.exists() or pdf.stat().st_size == 0:
        sys.exit(f"PDF 가 만들어지지 않았다: {pdf}")
    print("PDF:", pdf)


if __name__ == "__main__":
    main()
