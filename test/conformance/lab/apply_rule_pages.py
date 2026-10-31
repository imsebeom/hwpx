"""쪽 결정을 규칙 코어로 넘긴다. 옛 조판의 항목은 그대로 두고 항목마다 놓일 쪽을 규칙이 정한다(HWPX, 한 단).

코어, .build 소스, 스킬 패치(rule-pages-*), setup.mjs 를 함께 고친다. 다시 돌려도 같다.
"""

import shutil
from pathlib import Path

H = Path.home()
EDITOR = H / ".claude/skills/hwpx/editor"
SRC = EDITOR / ".build/rhwp/src"
PATCHES = EDITOR / "patches"
LAB = Path(__file__).resolve().parent
MARK = "// [claude-hwpx rule-pages] 쪽 결정을 규칙 코어로\n"

core = LAB / "rule_flow_new.rs"
s = core.read_bytes().decode("utf-8").replace("\r\n", "\n")


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


if "pub fn rebucket_pages" not in s:
    # 문단 줄마다 놓인 쪽을 모은다
    rep(
        """/// 문서 구역을 규칙으로 쌓는다. 반환: (쪽 수, 문단마다 (쪽, 첫 줄 위치)). 줄 배치 없는 문단이 있으면 None
pub fn simulate_section(doc: &Document, sec: &Section) -> Option<(u32, Vec<(u32, i32)>, Vec<RuleTop>)> {
""",
        """/// 문서 구역을 규칙으로 쌓는다. 반환: (쪽 수, 문단마다 (쪽, 첫 줄 위치)). 줄 배치 없는 문단이 있으면 None
pub fn simulate_section(doc: &Document, sec: &Section) -> Option<(u32, Vec<(u32, i32)>, Vec<RuleTop>)> {
    simulate_full(doc, sec).map(|x| (x.0, x.1, x.2))
}

/// 위에 더해 문단 줄마다 놓인 쪽을 낸다
fn simulate_full(doc: &Document, sec: &Section) -> Option<(u32, Vec<(u32, i32)>, Vec<RuleTop>, Vec<Vec<u32>>)> {
""",
    )
    rep(
        """    let mut out = Vec::with_capacity(sec.paragraphs.len());
    let ps = &sec.paragraphs;
""",
        """    let mut out = Vec::with_capacity(sec.paragraphs.len());
    let mut line_pages: Vec<Vec<u32>> = Vec::with_capacity(sec.paragraphs.len());
    let ps = &sec.paragraphs;
""",
    )
    rep(
        """            out.push((f.page, f.y + prev));
            continue;
""",
        """            out.push((f.page, f.y + prev));
            line_pages.push(vec![f.page]);
            continue;
""",
    )
    rep(
        """        out.push((f.page, ty));
""",
        """        out.push((f.page, ty));
        let mut this_lines: Vec<u32> = Vec::with_capacity(n);
""",
    )
    rep(
        """                    f.y = 0;
                    whole_moved = n == 1;
                    break;
""",
        """                    f.y = 0;
                    whole_moved = n == 1;
                    this_lines.resize(n, out[pi].0);
                    break;
""",
    )
    rep(
        """            f.note_used = cost(f.note_used, &notes[i]);
            f.y = cur + heights[i] + lines(p)[i].line_spacing;
""",
        """            this_lines.push(f.page);
            f.note_used = cost(f.note_used, &notes[i]);
            f.y = cur + heights[i] + lines(p)[i].line_spacing;
""",
    )
    rep(
        """        if whole_moved {
            continue;
        }
""",
        """        line_pages.push(this_lines);
        if whole_moved {
            continue;
        }
""",
    )
    rep(
        "    let tops = std::mem::take(&mut f.tops);\n    Some((f.page, out, tops))\n",
        "    let tops = std::mem::take(&mut f.tops);\n    Some((f.page, out, tops, line_pages))\n",
    )
    # 첫 조각을 못 놓은 표도 첫 조각이 놓인 쪽을 남긴다
    rep(
        """                        fragmented = true;
                        after_split = true;
""",
        """                        fragmented = true;
                        after_split = true;
                        if x[0] == 0 {
                            f.tops.push((pi, ci, f.page + 1 - x.len() as u32 + 1, a + top_cap));
                        }
""",
    )
    s += r"""
/// 옛 조판의 항목을 규칙이 정한 쪽으로 옮긴다. 항목(그리기 정보)은 그대로 쓴다
pub fn rebucket_pages(doc: &Document, sec: &Section, result: &mut crate::renderer::pagination::PaginationResult) {
    use crate::renderer::pagination::{FootnoteSource, PageItem};
    if result.pages.is_empty()
        || !result.endnotes.is_empty()
        || result.pages.iter().any(|p| p.column_contents.len() != 1 || p.column_contents[0].zone_layout.is_some())
    {
        return;
    }
    let Some((page_count, _, tops, line_pages)) = simulate_full(doc, sec) else { return };
    let table_page = |pi: usize, ci: usize| tops.iter().find(|t| t.0 == pi && t.1 == ci).map(|t| t.2);
    let para_page = |pi: usize| line_pages.get(pi).and_then(|v| v.first().copied());
    let mut buckets: Vec<Vec<PageItem>> = vec![Vec::new(); page_count as usize];
    let mut put = |b: &mut Vec<Vec<PageItem>>, page: u32, item: PageItem| {
        let i = (page.max(1) as usize - 1).min(page_count as usize - 1);
        b[i].push(item);
    };
    let mut seen_para = std::collections::HashSet::new();
    let mut frag_no: std::collections::HashMap<(usize, usize), u32> = std::collections::HashMap::new();
    let mut footnotes = vec![Vec::new(); page_count as usize];
    for page in &result.pages {
        for col in &page.column_contents {
            for item in &col.items {
                match item {
                    PageItem::FullParagraph { para_index } | PageItem::PartialParagraph { para_index, .. } => {
                        if !seen_para.insert(*para_index) {
                            continue;
                        }
                        let Some(pages) = line_pages.get(*para_index) else { continue };
                        if pages.first() == pages.last() {
                            put(&mut buckets, pages.first().copied().unwrap_or(1), PageItem::FullParagraph { para_index: *para_index });
                        } else {
                            let mut a = 0;
                            while a < pages.len() {
                                let mut e = a + 1;
                                while e < pages.len() && pages[e] == pages[a] {
                                    e += 1;
                                }
                                put(&mut buckets, pages[a], PageItem::PartialParagraph { para_index: *para_index, start_line: a, end_line: e });
                                a = e;
                            }
                        }
                    }
                    PageItem::Table { para_index, control_index } => {
                        let pg = table_page(*para_index, *control_index).or(para_page(*para_index)).unwrap_or(1);
                        put(&mut buckets, pg, item.clone());
                    }
                    PageItem::PartialTable { para_index, control_index, .. } => {
                        let k = frag_no.entry((*para_index, *control_index)).or_insert(0);
                        let pg = table_page(*para_index, *control_index).or(para_page(*para_index)).unwrap_or(1) + *k;
                        *k += 1;
                        put(&mut buckets, pg, item.clone());
                    }
                    PageItem::Shape { para_index, .. } => {
                        put(&mut buckets, para_page(*para_index).unwrap_or(1), item.clone());
                    }
                    other => put(&mut buckets, page_count, other.clone()),
                }
            }
        }
        for n in &page.footnotes {
            let (pi, _) = match &n.source {
                FootnoteSource::Body { para_index, control_index } => (*para_index, *control_index),
                FootnoteSource::TableCell { para_index, table_control_index, .. } => (*para_index, *table_control_index),
                #[allow(unreachable_patterns)]
                _ => (usize::MAX, 0),
            };
            let pg = para_page(pi).unwrap_or(page.page_index + 1 - result.pages[0].page_index);
            footnotes[(pg.max(1) as usize - 1).min(page_count as usize - 1)].push(n.clone());
        }
    }
    let _ = doc;
    let first_index = result.pages[0].page_index;
    let first_number = result.pages[0].page_number;
    let mut new_pages = Vec::with_capacity(page_count as usize);
    for (i, items) in buckets.into_iter().enumerate() {
        let mut pg = result.pages[i.min(result.pages.len() - 1)].clone();
        if i >= result.pages.len() {
            pg.page_index = first_index + i as u32;
            pg.page_number = first_number + i as u32;
        }
        pg.column_contents[0].items = items;
        pg.footnotes = std::mem::take(&mut footnotes[i]);
        new_pages.push(pg);
    }
    result.pages = new_pages;
}
"""
    core.write_bytes(s.encode("utf-8"))
shutil.copyfile(core, SRC / "renderer/rule_flow.rs")
shutil.copyfile(core, PATCHES / "rule_flow_core.rs.txt")

EDITS = {
    "document_core/queries/rendering.rs": [
        (
            "            if let Some(started) = issue2424_typeset_started {\n                issue2424_typeset_elapsed += started.elapsed();\n            }\n",
            '            if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_PAGES").is_err() {\n                crate::renderer::rule_flow::rebucket_pages(&self.document, section, &mut result);\n            }\n            if let Some(started) = issue2424_typeset_started {\n                issue2424_typeset_elapsed += started.elapsed();\n            }\n',
        )
    ],
    "renderer/typeset.rs": [
        (
            "                && x.1 as usize == st.pages.len() - 1\n",
            "",
        )
    ],
}
ids = []
for rel, blocks in EDITS.items():
    p = SRC / rel
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    t = raw.replace("\r\n", "\n")
    parts = []
    for i, (find, repl) in enumerate(blocks):
        marked = repl
        if i == 0:
            body = repl.lstrip()
            marked = (
                (repl[: len(repl) - len(body)] + MARK + repl[len(repl) - len(body) :])
                if body
                else "                // [claude-hwpx rule-pages] 규칙이 쪽을 다시 정하므로 쪽 대조를 하지 않는다\n"
            )
        if marked not in t:
            assert t.count(find) == 1, (rel, find[:70], t.count(find))
            t = t.replace(find, marked)
        parts.append((find, marked))
    p.write_bytes((t.replace("\n", "\r\n") if crlf else t).encode("utf-8"))
    pid = "rule-pages-" + rel.replace("/", "-").replace("_", "-").removesuffix(".rs")
    text = "\n// ==== next ====\n".join(
        f"{f.removesuffix(chr(10))}\n// ==== replace ====\n{r.removesuffix(chr(10))}"
        for f, r in parts
    )
    (PATCHES / f"{pid}.rs").write_text(
        "// ==== find ====\n" + text + "\n", encoding="utf-8", newline="\n"
    )
    ids.append((pid, f"src/{rel}"))

setup = EDITOR / "setup.mjs"
t = setup.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in t else "\n"
if "rule-pages-" not in t:
    a = f"    ['rule-lines-document-core-queries-rendering', 'src/document_core/queries/rendering.rs'],{nl}"
    assert t.count(a) == 1
    t = t.replace(a, a + "".join(f"    ['{i}', '{f}'],{nl}" for i, f in ids))
    setup.write_bytes(t.encode("utf-8"))
print(len(ids), "패치")
