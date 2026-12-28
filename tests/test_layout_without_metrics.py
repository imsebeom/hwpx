"""한/글 실측 자료(~/.claude/cache/hwpx-editor/metrics)가 없는 PC 에서도 줄 배치 보정이 멈추지 않는지 본다.

2026-12-29: 자료 폴더가 없으면 fallback-faces.json 의 missingFace 가 undefined 라 font-metrics.mjs 가
TypeError 로 멈췄고, 모든 문서에서 표 높이 보정이 빠졌다(경고만 나와 눈에 띄지 않았다).

    python tests/test_layout_without_metrics.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "editor" / "tests" / "시험문서.hwpx"


def test_layout_without_metrics():
    with tempfile.TemporaryDirectory() as home:
        out = Path(home) / "out.hwpx"
        env = {**os.environ, "USERPROFILE": home, "HOME": home}
        r = subprocess.run(
            ["node", str(ROOT / "editor" / "rhwp_layout.mjs"), str(DOC), str(out)],
            env=env,
            capture_output=True,
            timeout=100,
            check=False,
        )
        assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-600:]
        assert out.stat().st_size > 0


if __name__ == "__main__":
    test_layout_without_metrics()
    sys.stdout.reconfigure(encoding="utf-8")
    print("통과: 실측 자료 없이도 줄 배치 보정이 끝난다")
