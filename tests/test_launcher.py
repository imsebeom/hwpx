"""설치한 사람이 쓰는 창구(hwpx.mjs)가 한국어 Windows 기본 설정(cp949)에서 도는지 본다.

python tests/test_launcher.py
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
MD = "# 통신문 — 시험 ①\n\n본문 ✅\n\n| 이름 |  | 학급 |  |\n|---|---|---|---|\n| 연락처 |  | 비고 |  |\n"


class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="한글 폴더 ")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def run_cli(self, *args, ok=True):
        r = subprocess.run(
            ["node", str(ROOT / "hwpx.mjs"), *args],
            cwd=self.dir, env=ENV, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_new_read_encodings(self):
        files = {
            "가 —.md": MD.encode(),
            "bom.md": b"\xef\xbb\xbf" + MD.encode(),
            "u16.md": MD.encode("utf-16"),
            "cp949.md": "# 통신문\n\n본문\n".encode("cp949"),
        }

        def check(name):
            (self.dir / name).write_bytes(files[name])
            self.run_cli("new", name)
            self.assertIn("본문", self.run_cli("read", name.replace(".md", ".hwpx")))

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(check, files))
        self.assertFalse(list(self.dir.glob("*.utf8.md")))
        self.run_cli("new", "가 —.md")
        self.assertTrue((self.dir / "가 —_2.hwpx").exists())
        self.run_cli("new", "가 —.md", "가 —.hwpx", ok=False)

    def test_fill_steps(self):
        (self.dir / "양식.md").write_text(MD, encoding="utf-8")
        self.run_cli("new", "양식.md")  # 기본 디자인은 첫 표가 제목 상자다
        self.run_cli("fill", "양식.hwpx")
        values = json.loads((self.dir / "양식_값.json").read_text(encoding="utf-8"))
        values["{{이름}}"] = "가온 <1번> & 나래\n둘째 줄"
        (self.dir / "v.json").write_text(json.dumps(values), encoding="utf-8")
        self.assertIn("확인 전", self.run_cli("fill", "양식_템플릿.hwpx", "v.json", ok=False))
        self.run_cli("fill", "양식_템플릿.hwpx", "--approve")
        self.run_cli("fill", "양식_템플릿.hwpx", "v.json")
        text = self.run_cli("read", "양식_완성.hwpx")
        self.assertIn("가온 <1번> & 나래", text)
        self.assertIn("둘째 줄", text)
        self.assertNotIn("{{", text)

    def test_ignores_files_in_work_folder(self):
        for name in ("lxml.py", "validate.py"):
            (self.dir / name).write_text("raise SystemExit('작업 폴더 파일이 실행됐다')", encoding="utf-8")
        (self.dir / "python.exe").write_bytes(b"")
        self.assertIn("usage", self.run_cli("py", "validate.py", "--help"))
        (self.dir / "내것.py").write_text("import hwpx_helpers; print('내 스크립트')", encoding="utf-8")
        (self.dir / "lxml.py").unlink()
        self.assertIn("내 스크립트", self.run_cli("py", "내것.py"))

    def test_fill_names_differ_between_tables(self):
        (self.dir / "두표.md").write_text(MD + "\n글\n\n" + MD.split("\n\n", 2)[2], encoding="utf-8")
        self.run_cli("new", "두표.md", "--template", "report")
        self.run_cli("fill", "두표.hwpx")
        names = json.loads((self.dir / "두표_값.json").read_text(encoding="utf-8"))
        self.assertEqual(len(names), 8)
        self.assertIn("{{이름_2}}", names)

    def test_wrappers_for_pc_without_node(self):
        for name in ("hwpx.ps1", "hwpx.sh"):
            data = (ROOT / name).read_bytes()
            self.assertTrue(data.isascii() and b"\r" not in data, name)
        if os.name != "nt":
            return
        (self.dir / "글 —.md").write_text(MD, encoding="utf-8")
        ps = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "hwpx.ps1")]
        for args in (["new", "글 —.md", "-o", "결과 1.hwpx", "--template", "report"], ["read", "결과 1.hwpx"]):
            r = subprocess.run([*ps, *args], cwd=self.dir, env=ENV, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("본문 ✅", r.stdout)
        r = subprocess.run([*ps, "read", "없음.hwpx"], cwd=self.dir, env=ENV, capture_output=True)
        self.assertEqual(r.returncode, 1)

    def test_editor_refuses_inside_sandbox(self):
        # Codex 샌드박스 안에서 띄운 앱 창은 흰 화면만 나온다. 창을 띄우기 전에 멈추고 승인을 받으라고 안내한다
        (self.dir / "home").mkdir()
        env = {**ENV, "CODEX_SANDBOX": "seatbelt", "USERPROFILE": str(self.dir / "home"), "HOME": str(self.dir / "home")}
        r = subprocess.run(
            ["node", str(ROOT / "editor" / "cli.mjs"), "state"], env=env, capture_output=True, text=True, encoding="utf-8", timeout=30
        )
        self.assertEqual(r.returncode, 1)
        self.assertIn("escalated permissions", r.stderr)

    def test_webview2_folder_when_registered_version_is_missing(self):
        with tempfile.TemporaryDirectory() as d:
            for v in ("159.0.4402.9", "159.0.4402.78", "SetupMetrics"):
                (Path(d) / v).mkdir()
                if v[0] == "1":
                    (Path(d) / v / "msedgewebview2.exe").touch()
            code = (
                "const { webView2Folder: f } = await import(process.argv[1]);"
                "const at = (pv, location) => f({ pv, location });"
                "console.log(JSON.stringify([at('158.0.4370.61', process.argv[2]), at('159.0.4402.9', process.argv[2]), at('1.0', 'Z:/none')]))"
            )
            r = subprocess.run(
                ["node", "--input-type=module", "-e", code, (ROOT / "python.mjs").as_uri(), d],
                capture_output=True,
                encoding="utf-8",
            )
            self.assertEqual(
                [str(Path(d) / "159.0.4402.78"), None, None], json.loads(r.stdout), r.stderr
            )

    def test_skill_head_is_ascii(self):
        """Windows PowerShell 의 Get-Content 는 UTF-8 한글을 깨뜨린다. 첫 안내는 깨지지 않아야 한다."""
        body = (ROOT / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
        head = body.split("# HWPX 통합 문서 스킬")[0]
        self.assertTrue(head.isascii() and "hwpx.mjs" in head)

    def test_scripts_fix_output_encoding(self):
        tracked = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "scripts/*.py"], capture_output=True, text=True
        ).stdout.split()
        self.assertTrue(tracked)
        for p in (ROOT / rel for rel in tracked):
            s = p.read_text(encoding="utf-8")
            if re.search(r"^if __name__ == ", s, re.M) and "print(" in s:
                self.assertTrue('stdout.reconfigure(encoding="utf-8")' in s, p.name)


if __name__ == "__main__":
    unittest.main()
