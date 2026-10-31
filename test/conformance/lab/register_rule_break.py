"""줄 나눔 규칙 코어(rule_break.rs)와 엔진 연결을 스킬 패치와 setup.mjs 로 등록한다. 다시 돌려도 같다.

.build 소스에는 이미 들어가 있다. 코어 원본은 이 폴더 rule_break_new.rs 이고 패치 폴더와 작업 소스로 복사한다.
"""

import shutil
from pathlib import Path

H = Path.home()
E = H / ".claude/skills/hwpx/editor"
SRC = E / ".build/rhwp/src"
PATCHES = E / "patches"
LAB = Path(__file__).resolve().parent

BLOCKS = {
    "rule-break-text-measurement": (
        "src/renderer/layout/text_measurement.rs",
        [
            (
                "\nfn claude_hancom_advance_units(ch: char, style: &TextStyle)",
                "\npub(crate) fn claude_hancom_advance_units(ch: char, style: &TextStyle)",
            ),
            (
                "/// 줄 나눔용 전진 폭(px). 4 HWPUNIT 의 배수라 HWPUNIT 로 되돌리면 정수가 된다.",
                """/// 글꼴 표의 전진 폭과 EM. 표에 없으면 None
pub(crate) fn claude_font_advance_em(ch: char, style: &TextStyle) -> Option<(i64, i64)> {
    let chars = [ch];
    let cluster_len = build_cluster_len(&chars);
    let decision = char_width_decision(&chars, &cluster_len, 0, style);
    match (decision.width_source, decision.metric) {
        ("embeddedMetric", Some(lookup)) => lookup.metric.get_width(ch).map(|w| (i64::from(w), i64::from(lookup.metric.em_size))),
        _ => None,
    }
}

/// 줄 나눔용 전진 폭(px). 4 HWPUNIT 의 배수라 HWPUNIT 로 되돌리면 정수가 된다.""",
            ),
        ],
    ),
    "rule-break-layout": (
        "src/renderer/layout.rs",
        [("mod text_measurement;", "pub(crate) mod text_measurement;")],
    ),
    "rule-break-line-breaking": (
        "src/renderer/composer/line_breaking.rs",
        [
            (
                "pub(crate) fn is_line_start_forbidden(ch: char) -> bool {",
                '#[path = "rule_break.rs"]\npub mod rule_break;\npub use rule_break::diag as rule_break_diag;\n\npub(crate) fn is_line_start_forbidden(ch: char) -> bool {',
            ),
            (
                "// [claude-hwpx rule-lead] 맨 앞 개체 줄\n    let preserved = reflow_line_segs_inner(",
                """    let (rule_w, rule_s) = if paragraph_box.width_hwp() < 1440 { (1440, 0) } else { (paragraph_box.width_hwp(), paragraph_box.effective().start) };
    if styles.rule_lines()
        && !split_stale_cell_reflow
        && rule_break::rule_reflow(para, rule_w, rule_s, styles)
    {
        claude_set_line_head_flags(para, styles);
        return false;
    }
// [claude-hwpx rule-lead] 맨 앞 개체 줄
    let preserved = reflow_line_segs_inner(""",
            ),
        ],
    ),
    "rule-break-composer": (
        "src/renderer/composer.rs",
        [
            (
                "pub(crate) use line_breaking::claude_repair_line_head_flags;",
                "pub(crate) use line_breaking::rule_break_diag;\npub(crate) use line_breaking::rule_break;\npub(crate) use line_breaking::claude_repair_line_head_flags;",
            )
        ],
    ),
    "rule-break-rendering": (
        "src/document_core/queries/rendering.rs",
        [
            (
                "    fn fill_rule_lines(&mut self) {",
                """    /// 줄 나눔 규칙 코어 진단(개발용)
    pub fn claude_rule_break_diag(&self) -> Vec<String> {
        let mut out = Vec::new();
        for (i, s) in self.document.sections.iter().enumerate() {
            crate::renderer::composer::rule_break_diag(&s.paragraphs, &self.styles, &i.to_string(), &mut out);
        }
        out
    }

    fn fill_rule_lines(&mut self) {""",
            ),
            (
                "            if p.line_segs.is_empty() && p.rule_lines.is_empty() {",
                """            let synth = p.text.is_empty() && p.controls.len() > 1 && !p.line_segs_saved && !p.line_segs.is_empty();
            if synth && styles.rule_lines() && p.rule_lines.is_empty() {
                let mut copy = p.clone();
                copy.line_segs.clear();
                crate::renderer::composer::reflow_line_segs(&mut copy, width.clone(), styles, dpi);
                p.replace_line_segs(std::mem::take(&mut copy.line_segs));
            }
            if p.line_segs.is_empty() && p.rule_lines.is_empty() {""",
            ),
            (
                "                p.rule_lines = std::mem::take(&mut copy.line_segs);\n",
                "                p.rule_lines = copy.line_segs.clone();\n                if styles.rule_lines() {\n                    p.replace_line_segs(std::mem::take(&mut copy.line_segs));\n                }\n",
            ),
        ],
    ),
    "rule-break-style-resolver": (
        "src/renderer/style_resolver.rs",
        [
            (
                "    pub line_wrap_squeeze: bool,\n}\n",
                "    pub line_wrap_squeeze: bool,\n    /// 문단 모양 글꼴에 어울리는 줄 높이(attr1 비트 22)\n    pub font_line_height: bool,\n    /// HWPX 문서: 줄을 규칙 코어로 나눈다\n    pub rule_lines: bool,\n}\n\nimpl ResolvedStyleSet {\n    /// 줄을 규칙 코어로 나누는 문서인가\n    pub fn rule_lines(&self) -> bool {\n        self.para_styles.first().is_some_and(|p| p.rule_lines)\n    }\n}\n",
            ),
            ("            line_wrap_squeeze: false,\n", "            line_wrap_squeeze: false,\n            font_line_height: false,\n            rule_lines: false,\n"),
            (
                '        line_wrap_squeeze: ps.hwpx_line_wrap.as_deref() == Some("SQUEEZE"),\n',
                '        line_wrap_squeeze: ps.hwpx_line_wrap.as_deref() == Some("SQUEEZE"),\n        font_line_height: (ps.attr1 >> 22) & 1 != 0,\n        rule_lines: false,\n',
            ),
            ("    ResolvedStyleSet {\n        char_styles,\n", "    let mut para_styles = para_styles;\n    for p in &mut para_styles {\n        p.rule_lines = doc_info.rule_lines;\n    }\n\n    ResolvedStyleSet {\n        char_styles,\n"),
        ],
    ),
    "rule-break-tests": (
        "src/wasm_api/tests.rs",
        [
            (
                '        "hwpx" => 61,',
                '        // 한/글 2024 실측은 55회다. 시험에는 실제 글꼴 지표가 등록되지 않는다\n        "hwpx" => 56,',
            )
        ],
    ),
    "rule-break-model-document": (
        "src/model/document.rs",
        [
            (
                "pub struct DocInfo {\n",
                "pub struct DocInfo {\n    /// HWPX 문서: 줄을 규칙 코어로 나눈다\n    pub rule_lines: bool,\n",
            )
        ],
    ),
    "rule-break-raw-provenance": (
        "src/model/raw_provenance.rs",
        [("    let DocInfo {\n", "    let DocInfo {\n        rule_lines: _,\n")],
    ),
    "rule-break-document": (
        "src/document_core/commands/document.rs",
        [
            (
                "        let mut document = parsed.document;\n",
                '        let mut document = parsed.document;\n        document.doc_info.rule_lines = matches!(source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_OLD_LINES").is_err();\n',
            )
        ],
    ),
}

for pid, (rel, blocks) in BLOCKS.items():
    now = (E / ".build/rhwp" / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for _, r in blocks:
        assert r in now, (pid, r[:70])
    text = "\n// ==== next ====\n".join(
        f"{f.removesuffix(chr(10))}\n// ==== replace ====\n{r.removesuffix(chr(10))}"
        for f, r in blocks
    )
    (PATCHES / f"{pid}.rs").write_text(
        "// ==== find ====\n" + text + "\n", encoding="utf-8", newline="\n"
    )

core = LAB / "rule_break_new.rs"
shutil.copyfile(core, PATCHES / "rule_break_core.rs.txt")
shutil.copyfile(core, SRC / "renderer/composer/rule_break.rs")

s = E / "setup.mjs"
u = s.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in u else "\n"
if "rule-break-document" not in u:
    a = f"    ['rule-lead-line-breaking', 'src/renderer/composer/line_breaking.rs'],{nl}"
    assert u.count(a) == 1
    u = u.replace(
        a, a + "".join(f"    ['{pid}', '{v[0]}'],{nl}" for pid, v in BLOCKS.items())
    )
    a = "update(fs.readFileSync(path.join(HERE, 'patches', 'rule_flow_core.rs.txt')))"
    assert u.count(a) == 1
    u = u.replace(
        a,
        a
        + ".update(fs.readFileSync(path.join(HERE, 'patches', 'rule_break_core.rs.txt')))",
    )
    a = "  fs.copyFileSync(path.join(HERE, 'patches', 'rule_flow_core.rs.txt'), path.join(RHWP, 'src/renderer/rule_flow.rs'));"
    assert u.count(a) == 1
    u = u.replace(
        a,
        "  fs.copyFileSync(path.join(HERE, 'patches', 'rule_break_core.rs.txt'), path.join(RHWP, 'src/renderer/composer/rule_break.rs'));"
        + nl
        + a,
    )
    s.write_bytes(u.encode("utf-8"))
print("ok")
