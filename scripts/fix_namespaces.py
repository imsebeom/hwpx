#!/usr/bin/env python3
"""
HWPX 네임스페이스 후처리 유틸리티

python-hwpx가 생성한 HWPX 파일의 XML 네임스페이스 프리픽스를
한컴오피스 표준 프리픽스로 교체한다.

이 스크립트를 실행하지 않으면 한글 Viewer(특히 macOS)에서
문서가 빈 페이지로 표시될 수 있다.

사용법:
  CLI:    python fix_namespaces.py <file.hwpx> [--no-layout]
  Import: exec(open("fix_namespaces.py").read())
          fix_hwpx_namespaces("output.hwpx")

명령줄로 실행하면 마지막에 rhwp 로 더미 줄 배치를 걷고 표 높이를 적는다(rhwp_convert.apply_layout).
스킬이 넣는 한 줄짜리 더미 줄 배치는 한글만 무시하고 rhwp 같은 다른 구현체는 그대로 믿어 문단이
한 줄로 눌리거나 표가 겹친다. 한글은 열 때 줄 배치를 다시 계산하므로 한글에서의 모양은 그대로다
(2026-10-02 공문 3건 한글 PDF 픽셀 동일). Node.js 가 없거나 실패하면 경고만 내고 파일은 그대로 둔다(더미 유지).
끄려면 --no-layout 또는 환경변수 HWPX_NO_LAYOUT=1. 가져다 쓰는 fix_hwpx_namespaces() 는 줄 배치를 넣지 않는다.
"""

import zipfile
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hwpx_helpers import fix_image_dims, force_default_print_method, image_pixel_sizes  # noqa: E402


def _fix_item_counts(header_xml):
    """header.xml의 itemCnt 속성을 실제 자식 요소 수와 일치시킨다.

    charPr, borderFill 등을 추가/삭제한 뒤 itemCnt가 불일치하면
    한컴 뷰어가 추가된 스타일을 무시하므로 반드시 보정해야 한다.
    """
    count_map = {
        "charProperties": r"<hh:charPr ",
        "borderFills": r"<hh:borderFill ",
        "paraProperties": r"<hh:paraPr ",
        "styles": r"<hh:style ",
    }
    for container, child_re in count_map.items():
        actual = len(re.findall(child_re, header_xml))
        if actual > 0:
            header_xml = re.sub(
                rf"(<hh:{container}\s+itemCnt=\")\d+(\")",
                rf"\g<1>{actual}\2",
                header_xml,
            )
    return header_xml


def fix_hwpx_namespaces(hwpx_path):
    """
    HWPX 파일의 ns0:/ns1: 등 자동 생성 프리픽스를
    한컴오피스 표준 프리픽스(hh/hc/hp/hs)로 교체한다.

    Args:
        hwpx_path: 수정할 .hwpx 파일 경로
    """
    NS_MAP = {
        "http://www.hancom.co.kr/hwpml/2011/head": "hh",
        "http://www.hancom.co.kr/hwpml/2011/core": "hc",
        "http://www.hancom.co.kr/hwpml/2011/paragraph": "hp",
        "http://www.hancom.co.kr/hwpml/2011/section": "hs",
    }

    tmp_path = hwpx_path + ".tmp"
    fixed_images = 0

    with zipfile.ZipFile(hwpx_path, "r") as zin:
        # 그림 원본 크기(imgDim)와 보일 범위(imgClip)를 그림 픽셀 수 x 75 로 바로잡는다(hwpx_helpers.fix_image_dims).
        # make_image_para 에 픽셀 크기를 주지 않은 빌드 스크립트가 표시 크기를 적어 한/글 2022 에서 그림이 안 보였다(2026-10-18)
        pixel_sizes = image_pixel_sizes(zin)
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)

                if item.filename.startswith("Contents/") and item.filename.endswith(
                    ".xml"
                ):
                    text = data.decode("utf-8")

                    ns_aliases = {}
                    for match in re.finditer(r'xmlns:(ns\d+)="([^"]+)"', text):
                        alias, uri = match.group(1), match.group(2)
                        if uri in NS_MAP:
                            ns_aliases[alias] = NS_MAP[uri]

                    for old_prefix, new_prefix in ns_aliases.items():
                        text = text.replace(
                            f"xmlns:{old_prefix}=", f"xmlns:{new_prefix}="
                        )
                        text = text.replace(f"<{old_prefix}:", f"<{new_prefix}:")
                        text = text.replace(f"</{old_prefix}:", f"</{new_prefix}:")

                    # header.xml의 itemCnt 보정 (charPr/borderFill 추가 시 필수)
                    if item.filename == "Contents/header.xml":
                        text = _fix_item_counts(text)
                        # 구역 수를 실제 section 파일 수에 맞춘다. 구역을 지우거나 떼어 낸 문서에서
                        # secCnt 가 옛 값으로 남으면 한/글이 열지 못한다(2026-12-13, validate.py 가 같은 것을 잡는다)
                        n_sec = sum(
                            1
                            for n in zin.namelist()
                            if re.match(r"Contents/section\d+\.xml$", n)
                        )
                        if n_sec:
                            text = re.sub(
                                r'secCnt="\d+"', f'secCnt="{n_sec}"', text, count=1
                            )
                    elif pixel_sizes and re.match(
                        r"Contents/section\d+\.xml$", item.filename
                    ):
                        text, n = fix_image_dims(text, pixel_sizes)
                        fixed_images += n

                    data = text.encode("utf-8")

                # 모아 찍기(PrintMethod=4)로 저장된 양식을 편집하면 PDF와 인쇄가
                # 한 장에 두 쪽으로 나온다. 기본 인쇄로 되돌린다.
                elif item.filename == "settings.xml":
                    text, fixed = force_default_print_method(data.decode("utf-8"))
                    if fixed:
                        data = text.encode("utf-8")

                # mimetype은 반드시 ZIP_STORED로 유지
                if item.filename == "mimetype":
                    zout.writestr(item, data, compress_type=zipfile.ZIP_STORED)
                else:
                    zout.writestr(item, data)

    os.replace(tmp_path, hwpx_path)
    if fixed_images:
        print(
            f"그림 원본 크기(imgDim, imgClip)를 픽셀 x 75 로 바로잡음: {fixed_images}개",
            file=sys.stderr,
        )


def apply_layout_if_possible(path):
    """rhwp 로 더미 줄 배치를 걷고 표 높이를 적는다. 할 수 없으면 경고만 내고 False."""
    if os.environ.get("HWPX_NO_LAYOUT") == "1":
        return False
    from rhwp_convert import RhwpError, apply_layout

    try:
        apply_layout(path)
        return True
    except RhwpError as e:
        print(
            f"WARNING: 줄 배치 보정을 하지 못했다({e}). 더미 줄 배치가 남아 rhwp 등에서 줄바꿈과 표 높이가 어긋날 수 있다(한글에서는 문제없다).",
            file=sys.stderr,
        )
        return False


if __name__ == "__main__":
    # 한국어 Windows 의 기본 출력(cp949)은 「—」, 「✅」에서 죽는다
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if a != "--no-layout"]
    if len(args) != 1:
        print("Usage: python fix_namespaces.py <file.hwpx> [--no-layout]")
        print("  Fixes namespace prefixes for Hangul Viewer compatibility,")
        print("  then fixes line layout with rhwp unless --no-layout.")
        sys.exit(1)

    path = args[0]
    if not os.path.exists(path):
        print(f"Error: File not found: {path}")
        sys.exit(1)

    fix_hwpx_namespaces(path)
    print(f"Fixed namespaces: {path}")
    if "--no-layout" not in sys.argv[1:] and apply_layout_if_possible(path):
        print(f"Laid out with rhwp: {path}")
