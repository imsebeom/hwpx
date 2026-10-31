//! [claude-hwpx rule-flow] 규칙 기반 조판 코어. 문서별 예외를 두지 않는다.
//! 조건에는 HWPX 속성과 측정값만 쓴다. 저장 vertpos, vertsize, 표 sz height 는 읽지 않는다.
//! 규칙과 근거: test/conformance/lab/rule_flow.py, rule_sim.py(한/글 저장값과 대조).
use crate::model::control::Control;
use crate::model::document::Document;
use crate::model::paragraph::Paragraph;
use crate::model::document::Section;
use crate::model::paragraph::ColumnBreakType;
use crate::model::shape::{CaptionDirection, CommonObjAttr, HorzAlign, HorzRelTo, TextWrap, VertAlign, VertRelTo};
use crate::model::table::{Cell, Table, TablePageBreak};

/// 문단 위아래 간격(HWPUNIT)
fn para_spacing(doc: &Document, p: &Paragraph) -> (i32, i32) {
    doc.doc_info
        .para_shapes
        .get(p.para_shape_id as usize)
        // 모델은 문단 간격을 2배로 저장한다
        .map(|s| (s.spacing_before / 2, s.spacing_after / 2))
        .unwrap_or((0, 0))
}

/// 줄 목록. 어울림 개체 옆 조각은 줄 첫 조각(비트 17)만 센다
fn lines(p: &Paragraph) -> Vec<&crate::model::paragraph::LineSeg> {
    let v: Vec<_> = p.line_segs.iter().filter(|s| s.tag & (1 << 17) != 0).collect();
    if v.is_empty() {
        p.line_segs.iter().collect()
    } else {
        v
    }
}

/// 빈 앵커 줄도 개체 아래로 미는 호환 설정
fn no_adjust_anchor(doc: &Document) -> bool {
    doc.doc_info.hwpx_head_tail.as_deref().is_some_and(|t| t.contains("doNotAdjustEmptyAnchorLine"))
}

/// 글자도 개체도 없고 구역, 단 정의 컨트롤만 있을 수 있는 문단
fn strict_empty(p: &Paragraph) -> bool {
    !has_text(p) && p.controls.iter().all(|c| matches!(c, Control::SectionDef(_) | Control::ColumnDef(_)))
}

/// 개체 안 각주까지 모아 높이를 낸다
fn nested_notes(doc: &Document, c: &Control, out: &mut Vec<i32>) {
    match c {
        Control::Footnote(f) => out.push(stack(doc, &f.paragraphs).unwrap_or(0)),
        Control::Table(t) => {
            for cell in &t.cells {
                for q in &cell.paragraphs {
                    for k in &q.controls {
                        nested_notes(doc, k, out);
                    }
                }
            }
        }
        Control::Shape(x) => {
            if let Some(tb) = x.drawing().and_then(|d| d.text_box.as_ref()) {
                for q in &tb.paragraphs {
                    for k in &q.controls {
                        nested_notes(doc, k, out);
                    }
                }
            }
        }
        _ => {}
    }
}

fn signed(v: u32) -> i32 {
    v as i32
}

fn has_text(p: &Paragraph) -> bool {
    p.text.chars().any(|c| c >= ' ' || c == '\t' || c == '\n')
}

fn object_common(c: &Control) -> Option<&CommonObjAttr> {
    match c {
        Control::Table(t) => Some(&t.common),
        Control::Picture(x) => Some(&x.common),
        Control::Shape(x) => Some(x.common()),
        Control::Equation(x) => Some(&x.common),
        _ => None,
    }
}

/// 위아래 캡션이 더하는 높이: 내용(마지막 줄 뒤 간격 제외) + 간격
fn caption_extra(doc: &Document, t: &Table) -> i32 {
    let Some(c) = &t.caption else { return 0 };
    if !matches!(c.direction, CaptionDirection::Top | CaptionDirection::Bottom) {
        return 0;
    }
    stack(doc, &c.paragraphs).unwrap_or(0) + c.spacing as i32
}

/// 줄 높이: 글자처럼 취급 표만 든 줄은 표 + 바깥 여백 + 캡션, 그 밖은 저장 글자 높이
fn line_height(doc: &Document, p: &Paragraph, i: usize) -> Option<i32> {
    let tacs: Vec<&Table> = p
        .controls
        .iter()
        .filter_map(|c| match c {
            Control::Table(t) if t.common.treat_as_char => Some(&**t),
            _ => None,
        })
        .collect();
    if !tacs.is_empty() && i < tacs.len() && lines(p).len() == tacs.len() {
        let t = tacs[i];
        // 줄 높이는 표와 그 줄 글자 크기 중 큰 값이다
        let size = p
            .char_shapes
            .iter()
            .filter_map(|r| doc.doc_info.char_shapes.get(r.char_shape_id as usize))
            .map(|c| c.base_size)
            .max()
            .unwrap_or(0);
        return Some(
            (table_height(doc, t)?
                + t.outer_margin_top as i32
                + t.outer_margin_bottom as i32
                + caption_extra(doc, t))
            .max(size),
        );
    }
    Some(lines(p)[i].text_height)
}

/// 문단을 위에서부터 쌓아 내용 바닥을 낸다. 마지막 줄 뒤 간격은 넣지 않는다. 줄 배치가 없으면 None
pub fn stack(doc: &Document, paras: &[Paragraph]) -> Option<i32> {
    let mut y = 0i32;
    let mut bottom = 0i32;
    let mut floats: Vec<(i32, i32)> = Vec::new();
    for p in paras {
        let (prev, next) = para_spacing(doc, p);
        if lines(p).is_empty() {
            return None;
        }
        let anchor = y;
        // 빈 문단 첫 줄은 자기 개체에만 비키지 않는다
        let mut empty_anchor = false;
        for c in &p.controls {
            let Some(cm) = object_common(c) else { continue };
            if cm.treat_as_char
                || !matches!(cm.vert_rel_to, VertRelTo::Para)
                || !matches!(cm.text_wrap, TextWrap::TopAndBottom | TextWrap::Square)
                || !cm.flow_with_text
            {
                continue;
            }
            let (a, b, h) = match c {
                Control::Table(t) => (
                    t.outer_margin_top as i32,
                    t.outer_margin_bottom as i32,
                    table_height(doc, t)?,
                ),
                _ => (cm.margin.top as i32, cm.margin.bottom as i32, cm.height as i32),
            };
            let mut top = (anchor + signed(cm.vertical_offset).max(0)).max(0);
            // 어울림 개체는 줄을 막지 않아도 칸을 키운다
            if matches!(cm.text_wrap, TextWrap::Square) {
                bottom = bottom.max(top + a + h + b);
                continue;
            }
            floats.sort();
            for &(fa, fb) in &floats {
                if top < fb && top + a + h + b > fa {
                    top = fb;
                }
            }
            floats.push((top, top + a + h + b));
            bottom = bottom.max(top + a + h + b);
            empty_anchor = !has_text(p);
        }
        floats.sort();
        for i in 0..lines(p).len() {
            let h = line_height(doc, p, i)?;
            let mut top = if i == 0 { y + prev } else { y };
            if !(i == 0 && empty_anchor) {
                for &(fa, fb) in &floats {
                    if top < fb && top + h > fa {
                        top = fb;
                    }
                }
            }
            bottom = bottom.max(top + h);
            y = top + h + lines(p)[i].line_spacing;
        }
        y += next;
    }
    Some(bottom)
}

fn cell_padding(t: &Table, c: &Cell) -> i32 {
    // 칸 여백 표지가 켜지면 칸 값, 꺼지면 표 값을 통째로 고른다
    let m = if c.apply_inner_margin { &c.padding } else { &t.padding };
    m.top as i32 + m.bottom as i32
}

/// 행 수가 있고 모든 칸이 그 안에서 시작하는 표만 규칙으로 잰다
fn table_ok(t: &Table) -> bool {
    let rows = t.row_count as usize;
    rows > 0 && t.cells.iter().all(|c| (c.row as usize) < rows)
}

/// 표 높이: 행을 위에서부터 확정한다. 병합 칸의 모자란 몫은 그 칸이 끝나는 행에 붙는다
pub fn table_height(doc: &Document, t: &Table) -> Option<i32> {
    if !table_ok(t) {
        return None;
    }
    let rows = t.row_count as usize;
    let cs = t.cell_spacing as i32;
    let u = if t.raw_table_record_attr & 0x08 != 0 { 1 } else { 100 };
    let mut ends: Vec<Vec<(usize, i32)>> = vec![Vec::new(); rows];
    for c in &t.cells {
        let r0 = c.row as usize;
        let r1 = (r0 + c.row_span.max(1) as usize - 1).min(rows.saturating_sub(1));
        let pad = cell_padding(t, c);
        let content = stack(doc, &c.paragraphs)?;
        let need = (c.height as i32).max(u.max(pad)).max(pad + content);
        ends[r1].push((r0, need));
    }
    let mut tops = vec![cs; rows + 1];
    for r in 0..rows {
        let mut nxt = tops[r] + u;
        for &(r0, need) in &ends[r] {
            nxt = nxt.max(tops[r0] + need + cs);
        }
        tops[r + 1] = nxt;
    }
    Some(tops[rows])
}

fn walk_table(doc: &Document, t: &Table, out: &mut Vec<Option<i32>>) {
    out.push(table_height(doc, t));
    for c in &t.cells {
        for p in &c.paragraphs {
            for ctl in &p.controls {
                if let Control::Table(n) = ctl {
                    walk_table(doc, n, out);
                }
            }
        }
    }
}

/// 문서의 모든 표 높이(문서 순서, 칸 안 표 포함). 파이썬 시제품과 값을 대조하는 데 쓴다
pub fn all_table_heights(doc: &Document) -> Vec<Option<i32>> {
    let mut out = Vec::new();
    for s in &doc.sections {
        for p in &s.paragraphs {
            for ctl in &p.controls {
                if let Control::Table(t) = ctl {
                    walk_table(doc, t, &mut out);
                }
            }
        }
    }
    out
}

/// 칸 한 줄: (줄 높이, 뒤 간격, 앞 문단 위 간격)
type CellLine = (i32, i32, i32);

pub use crate::model::paragraph::RuleFrag;

struct RowCell {
    col: u16,
    pad: i32,
    decl: i32,
    rs: usize,
    lines: Option<Vec<CellLine>>,
    header: bool,
}

fn cell_lines(doc: &Document, c: &Cell) -> Option<Vec<CellLine>> {
    let mut out = Vec::new();
    for p in &c.paragraphs {
        let (prev, next) = para_spacing(doc, p);
        if lines(p).is_empty() {
            return None;
        }
        // 칸 안 위아래 개체는 앵커 앞에 흐름 단위로 놓는다. 표는 행 단위로 잘리고 그림은 통째다
        let mut floats = false;
        for x in &p.controls {
            let Some(m) = object_common(x) else { continue };
            if m.treat_as_char {
                continue;
            }
            if !matches!(m.text_wrap, TextWrap::TopAndBottom) || !matches!(m.vert_rel_to, VertRelTo::Para) {
                return None;
            }
            floats = true;
            if let Control::Table(t) = x {
                let (oa, ob) = (t.outer_margin_top as i32, t.outer_margin_bottom as i32);
                let rows = row_heights(doc, t)?;
                let cs = t.cell_spacing as i32;
                let last = rows.len().saturating_sub(1);
                for (i, h) in rows.iter().enumerate() {
                    out.push((h + cs + if i == 0 { oa } else { 0 } + if i == last { ob } else { 0 }, 0, 0));
                }
            } else {
                out.push((m.height as i32 + m.margin.top as i32 + m.margin.bottom as i32, 0, 0));
            }
        }
        let n = lines(p).len();
        for i in 0..n {
            if floats && i == 0 && !has_text(p) {
                continue;
            }
            out.push((
                line_height(doc, p, i)?,
                lines(p)[i].line_spacing + if i == n - 1 { next } else { 0 },
                if i == 0 { prev } else { 0 },
            ));
        }
    }
    Some(out)
}

/// 표를 나눠 조각 높이 목록을 낸다. 첫 원소 0 이면 첫 조각을 놓지 못한 것이다
fn split_table(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<Vec<i32>> {
    split_table_frags(doc, t, first_room, page_room).map(|x| x.0)
}

/// 조각 높이와 조각마다의 행, 칸 줄 범위
fn split_table_frags(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<(Vec<i32>, Vec<RuleFrag>)> {
    if !table_ok(t) {
        return None;
    }
    let rows = t.row_count as usize;
    let cs = t.cell_spacing as i32;
    let u = if t.raw_table_record_attr & 0x08 != 0 { 1 } else { 100 };
    let mut ends: Vec<Vec<(usize, i32)>> = vec![Vec::new(); rows];
    let mut cells: Vec<Vec<RowCell>> = (0..rows).map(|_| Vec::new()).collect();
    for c in &t.cells {
        let r0 = c.row as usize;
        let rs = c.row_span.max(1) as usize;
        let r1 = (r0 + rs - 1).min(rows.saturating_sub(1));
        let pad = cell_padding(t, c);
        let content = stack(doc, &c.paragraphs)?;
        let decl = c.height as i32;
        ends[r1].push((r0, decl.max(u.max(pad)).max(pad + content)));
        cells[r0].push(RowCell { col: c.col, pad, decl, rs, lines: cell_lines(doc, c), header: c.is_header });
    }
    let mut tops = vec![cs; rows + 1];
    for r in 0..rows {
        let mut nxt = tops[r] + u;
        for &(r0, need) in &ends[r] {
            nxt = nxt.max(tops[r0] + need + cs);
        }
        tops[r + 1] = nxt;
    }
    for row in &mut cells {
        row.sort_by_key(|c| c.col);
    }
    // 표 전체가 들어가면 나누지 않는다
    if tops[rows] <= first_room + 1 {
        return Some((vec![tops[rows]], Vec::new()));
    }
    let mut head_end = 0;
    if t.repeat_header {
        while head_end < rows && cells[head_end].iter().any(|c| c.header) {
            head_end += 1;
        }
    }
    let head = if head_end > 0 { tops[head_end] - tops[0] } else { 0 };
    let mut block_start: Vec<usize> = (0..rows).collect();
    for r0 in 0..rows {
        for i in 0..cells[r0].len() {
            let rs = cells[r0][i].rs;
            for r in r0 + 1..(r0 + rs).min(rows) {
                block_start[r] = block_start[r].min(block_start[r0]);
            }
        }
    }
    // 파서는 HWPX pageBreak=TABLE 을 CellBreak 로 옮긴다
    let table_only = matches!(t.page_break, TablePageBreak::CellBreak);
    let mut frags = Vec::new();
    let mut descs: Vec<RuleFrag> = Vec::new();
    let mut consumed: Vec<Vec<usize>> = cells.iter().map(|row| vec![0; row.iter().filter(|c| c.rs == 1).count()]).collect();
    let mut next_start_cut: Vec<usize> = Vec::new();
    let (mut r, mut continued, mut room, mut first, mut guard) = (0usize, false, first_room, true, 0);
    while r < rows {
        guard += 1;
        if guard > 5000 {
            return None;
        }
        let mut y = cs + if !first && r >= head_end { head } else { 0 };
        let start = r;
        let mut cut = false;
        let start_cut = std::mem::take(&mut next_start_cut);
        let mut start_h: Option<i32> = None;
        let mut end_h: Option<i32> = None;
        let mut end_cut: Vec<usize> = Vec::new();
        let mut end_row: Option<usize> = None;
        while r < rows {
            let row_h = if continued {
                // 이어지는 행: 남은 칸 줄과 남은 선언 높이로 다시 잰다
                let mut h = u;
                for c in cells[r].iter().filter(|c| c.rs == 1) {
                    let ls: &[CellLine] = c.lines.as_deref().unwrap_or(&[]);
                    let body: i32 = ls.iter().map(|l| l.0 + l.1 + l.2).sum::<i32>()
                        - ls.last().map_or(0, |l| l.1);
                    h = h.max(c.pad + body).max(c.decl).max(c.pad);
                }
                if r == start {
                    start_h = Some(h);
                }
                h + cs
            } else {
                tops[r + 1] - tops[r]
            };
            let limit = room - y - cs - u;
            if row_h - cs <= limit {
                y += row_h;
                r += 1;
                continued = false;
                continue;
            }
            if table_only {
                // 병합 묶음 시작까지 되돌려 넘긴다
                while r > start && block_start[r] < r {
                    y -= tops[r] - tops[r - 1];
                    r -= 1;
                }
                break;
            }
            let forced = r == start && !first;
            let own: Vec<usize> = (0..cells[r].len()).filter(|&i| cells[r][i].rs == 1).collect();
            if own.is_empty() || own.iter().any(|&i| cells[r][i].lines.is_none()) {
                break;
            }
            let decl_max = own.iter().map(|&i| cells[r][i].decl).max().unwrap_or(0);
            let (mut placed, mut any) = (0, false);
            for (oi, &i) in own.iter().enumerate() {
                let c = &mut cells[r][i];
                let lim = limit - c.pad;
                let ls = c.lines.as_mut().unwrap();
                let (mut body, mut n) = (0, 0usize);
                for &(h, sp, pv) in ls.iter() {
                    if body + pv + h > lim && !(forced && n == 0) {
                        break;
                    }
                    body += pv + h + sp;
                    n += 1;
                }
                if n > 0 {
                    any = true;
                    placed = placed.max(c.pad + body - ls[n - 1].1);
                }
                ls.drain(0..n);
                consumed[r][oi] += n;
            }
            if any {
                let h = placed.max(decl_max.min(limit));
                y += h + cs;
                let rest = own.iter().map(|&i| cells[r][i].decl).max().unwrap_or(0) - h;
                for &i in &own {
                    let c = &mut cells[r][i];
                    c.decl = c.pad.max(c.decl - h);
                }
                continued = true;
                cut = true;
                end_h = Some(h);
                end_cut = consumed[r].clone();
                end_row = Some(r + 1);
                next_start_cut = end_cut.clone();
                // 내용이 다 놓였고 남은 선언 높이가 작으면 다음 조각에 이어지지 않는다
                let done = own.iter().all(|&i| cells[r][i].lines.as_ref().is_some_and(|l| l.is_empty()));
                if done && rest < 1283 {
                    r += 1;
                    continued = false;
                    next_start_cut.clear();
                }
            }
            break;
        }
        if r == start && !cut {
            if first {
                frags.push(0);
                first = false;
                room = page_room;
                continue;
            }
            y += tops[r + 1] - tops[r];
            r += 1;
            continued = false;
        }
        descs.push(RuleFrag { start_row: start, end_row: end_row.unwrap_or(r), start_cut, end_cut, start_h, end_h });
        frags.push(y);
        first = false;
        room = page_room;
    }
    Some((frags, descs))
}

/// 컨트롤마다 그 컨트롤이 든 줄 번호. 앞 글자 끝에 같은 자리 앞 컨트롤 8칸씩 더한 위치를 줄 시작과 비교한다
fn control_lines(p: &Paragraph) -> Vec<usize> {
    let chars: Vec<char> = p.text.chars().collect();
    let mut last = (usize::MAX, 0u32);
    p.control_text_positions()
        .iter()
        .map(|&pos| {
            // 글 없는 문단은 위치가 컨트롤 순번이다
            if p.char_offsets.is_empty() {
                let off = pos as u32 * 8;
                return lines(p).iter().rposition(|s| s.text_start <= off).unwrap_or(0);
            }
            let base = if pos == 0 {
                0
            } else {
                let i = (pos - 1).min(chars.len().saturating_sub(1));
                p.char_offsets.get(i).copied().unwrap_or(0) + chars.get(i).map_or(0, |c| c.len_utf16() as u32)
            };
            last = if last.0 == pos { (pos, last.1 + 8) } else { (pos, 0) };
            let off = base + last.1;
            lines(p).iter().rposition(|s| s.text_start <= off).unwrap_or(0)
        })
        .collect()
}

/// 표 아닌 개체의 위아래 캡션이 더하는 높이
fn object_caption_extra(doc: &Document, c: &Control) -> i32 {
    let cap = match c {
        Control::Picture(x) => x.caption.as_ref(),
        Control::Shape(x) => x.drawing().and_then(|d| d.caption.as_ref()),
        _ => None,
    };
    let Some(c) = cap else { return 0 };
    if !matches!(c.direction, CaptionDirection::Top | CaptionDirection::Bottom) {
        return 0;
    }
    stack(doc, &c.paragraphs).unwrap_or(0) + c.spacing as i32
}

/// 표 위치: (문단, 컨트롤, 쪽, 위치)
pub type RuleTop = (usize, usize, u32, i32);

thread_local! {
    /// 쌓는 동안 나뉜 표의 조각을 모은다: (문단, 컨트롤, 0부터 센 쪽, 바깥 위, 바깥 아래, 마지막 조각 높이, 조각들)
    static SPLITS: std::cell::RefCell<Vec<(usize, usize, u32, i32, i32, i32, Vec<RuleFrag>)>> = const { std::cell::RefCell::new(Vec::new()) };
}

/// 쌓는 중의 쪽 상태
struct Flow {
    page: u32,
    y: i32,
    note_used: i32,
    floats: Vec<(i32, i32)>,
    /// 다음 쪽 맨 위에 놓일 개체: (조각 수 - 1, 바닥, 표 위치 기록(문단, 컨트롤, 바깥 위 + 캡션))
    carried: Vec<(u32, i32, Option<(usize, usize, i32)>)>,
    tops: Vec<RuleTop>,
}

impl Flow {
    fn next_page(&mut self) {
        self.page += 1;
        self.floats.clear();
        self.note_used = 0;
        self.y = 0;
        for (extra, bot, rec) in std::mem::take(&mut self.carried) {
            self.page += extra;
            if extra > 0 {
                self.floats.clear();
            }
            let top = self.floats.last().map_or(0, |f| f.1);
            self.floats.push((top, top + bot));
            if let (0, Some((pi, ci, inset))) = (extra, rec) {
                self.tops.push((pi, ci, self.page, top + inset));
            }
        }
    }

    fn below(&self, mut top: i32, h: i32) -> i32 {
        let mut f = self.floats.clone();
        f.sort();
        for (a, b) in f {
            if top < b && top + h > a {
                top = b;
            }
        }
        top
    }
}

/// 개체 바깥 여백과 캡션
fn object_box(doc: &Document, c: &Control, cm: &CommonObjAttr) -> (i32, i32) {
    match c {
        Control::Table(t) => (t.outer_margin_top as i32, t.outer_margin_bottom as i32 + caption_extra(doc, t)),
        _ => (cm.margin.top as i32, cm.margin.bottom as i32 + object_caption_extra(doc, c)),
    }
}

/// 문서 구역을 규칙으로 쌓는다. 반환: (쪽 수, 문단마다 (쪽, 첫 줄 위치)). 줄 배치 없는 문단이 있으면 None
pub fn simulate_section(doc: &Document, sec: &Section) -> Option<(u32, Vec<(u32, i32)>, Vec<RuleTop>)> {
    let pd = &sec.section_def.page_def;
    let paper_h = if pd.landscape { pd.width } else { pd.height } as i32;
    let bh = paper_h - (pd.margin_top + pd.margin_bottom + pd.margin_header + pd.margin_footer) as i32;
    let width = if pd.landscape { pd.height } else { pd.width } as i32;
    let margin_x = (pd.margin_left + pd.margin_gutter) as i32;
    let col_w = width - margin_x - pd.margin_right as i32;
    let margin_top = (pd.margin_top + pd.margin_header) as i32;
    let fs = &sec.section_def.footnote_shape;
    // HWPX 파서: aboveLine = separator_margin_top, belowLine = note_spacing, betweenNotes = raw_unknown
    let note_first = fs.separator_margin_top as i32 + fs.note_spacing as i32;
    let note_gap = fs.raw_unknown as i32;
    let mut f = Flow { page: 1, y: 0, note_used: 0, floats: Vec::new(), carried: Vec::new(), tops: Vec::new() };
    let mut after_split = false;
    let mut hidden: std::collections::HashMap<u32, u32> = std::collections::HashMap::new();
    let no_adjust = no_adjust_anchor(doc);
    let mut out = Vec::with_capacity(sec.paragraphs.len());
    let ps = &sec.paragraphs;
    for (pi, p) in ps.iter().enumerate() {
        let (prev, next) = para_spacing(doc, p);
        let attr = doc.doc_info.para_shapes.get(p.para_shape_id as usize).map_or(0, |s| s.attr1);
        if lines(p).is_empty() {
            return None;
        }
        let page_break = matches!(p.column_type, ColumnBreakType::Page);
        // 쪽을 넘겨 나뉜 표 바로 다음 문단의 단 나누기는 쓰지 않는다
        let col_break = matches!(p.column_type, ColumnBreakType::Column) && !after_split;
        after_split = false;
        if pi > 0 && (page_break || col_break || attr & (1 << 19) != 0) && (f.y > 0 || !f.floats.is_empty()) {
            f.next_page();
        }
        let n = lines(p).len();
        let mut heights = Vec::with_capacity(n);
        for i in 0..n {
            heights.push(line_height(doc, p, i)?);
        }
        let lines_of = control_lines(p);
        // 줄마다 각주 높이
        let mut notes: Vec<Vec<i32>> = vec![Vec::new(); n];
        for (ci, c) in p.controls.iter().enumerate() {
            nested_notes(doc, c, &mut notes[lines_of.get(ci).copied().unwrap_or(0).min(n - 1)]);
        }
        let cost = |used: i32, lst: &[i32]| -> i32 {
            let mut u = used;
            for &h in lst {
                u += (if u > 0 { note_gap } else { note_first }) + h;
            }
            u
        };
        let mut ty = f.below(f.y + prev, heights[0]);
        let mut fit = 0;
        let mut cur = ty;
        for i in 0..n {
            if i > 0 {
                cur = f.below(cur, heights[i]);
            }
            // 각주는 줄을 놓은 뒤 등록하므로 자기 줄 각주는 판정에 넣지 않는다
            if cur + heights[i] + f.note_used >= bh {
                break;
            }
            fit += 1;
            cur += heights[i] + lines(p)[i].line_spacing;
        }
        let at_top = f.y == 0 && f.floats.is_empty();
        // 빈 줄 감추기: 안 들어가는 완전히 빈 문단은 쪽마다 둘까지 높이 0 으로 그 쪽에 남는다
        if sec.section_def.hide_empty_line && fit == 0 && !at_top && strict_empty(p) && hidden.get(&f.page).copied().unwrap_or(0) < 2 {
            *hidden.entry(f.page).or_insert(0) += 1;
            out.push((f.page, f.y + prev));
            continue;
        }
        let mut move_all = false;
        if fit < n && !at_top {
            if attr & (1 << 18) != 0 || (attr & (1 << 16) != 0 && (n < 4 || fit <= 1)) || fit == 0 {
                move_all = true;
            }
        }
        // 다음 문단과 함께: 이어진 문단들 뒤 첫 줄이 이 쪽에 안 들면 처음부터 넘긴다
        if !move_all && !at_top && attr & (1 << 17) != 0 {
            let mut c2 = f.y;
            for q in &ps[pi..] {
                let aq = doc.doc_info.para_shapes.get(q.para_shape_id as usize).map_or(0, |s| s.attr1);
                let (pq, nq) = para_spacing(doc, q);
                if lines(q).is_empty() {
                    break;
                }
                if aq & (1 << 17) == 0 {
                    if c2 + pq + line_height(doc, q, 0)? + f.note_used >= bh {
                        move_all = true;
                    }
                    break;
                }
                c2 += pq;
                for k in 0..lines(q).len() {
                    c2 += line_height(doc, q, k)? + lines(q)[k].line_spacing;
                }
                c2 += nq;
            }
        }
        if move_all {
            f.next_page();
            ty = f.below(prev, heights[0]);
        }
        let empty = !has_text(p);
        // 줄을 막는 개체를 줄별로
        let mut tb: Vec<Vec<usize>> = vec![Vec::new(); n];
        for (ci, c) in p.controls.iter().enumerate() {
            let Some(cm) = object_common(c) else { continue };
            if cm.treat_as_char {
                continue;
            }
            let blocks = match cm.text_wrap {
                TextWrap::TopAndBottom => true,
                // 어울림 개체는 양옆 빈 폭이 모두 최소 구간 폭보다 좁으면 줄을 막는다
                TextWrap::Square => {
                    let (ml, mr) = match c {
                        Control::Table(t) => (t.outer_margin_left as i32, t.outer_margin_right as i32),
                        _ => (cm.margin.left as i32, cm.margin.right as i32),
                    };
                    let w = cm.width as i32 + ml + mr;
                    let is_left = matches!(cm.horz_align, HorzAlign::Left);
                    let mut left = if is_left { signed(cm.horizontal_offset).max(0) } else { col_w - w };
                    if is_left && matches!(cm.horz_rel_to, HorzRelTo::Paper) {
                        left -= margin_x;
                    }
                    left.max(col_w - left - w) < 1440
                }
                _ => false,
            };
            if blocks {
                tb[lines_of.get(ci).copied().unwrap_or(0).min(n - 1)].push(ci);
            }
        }
        out.push((f.page, ty));
        let has_tac = p.controls.iter().any(|c| object_common(c).is_some_and(|m| m.treat_as_char));
        let mut cur = ty;
        let mut whole_moved = false;
        for i in 0..n {
            let base = if i == 0 { cur - prev } else { cur };
            let mut fragmented = false;
            let mut own_carried = false;
            let mut last_off = 0;
            for &ci in &tb[i] {
                let c = &p.controls[ci];
                let cm = object_common(c)?;
                let (a, b) = object_box(doc, c, cm);
                let off = signed(cm.vertical_offset).max(0);
                last_off = off;
                let tbl = if let Control::Table(t) = c { Some(&**t) } else { None };
                // 위 캡션은 표 위에 놓이므로 표 위치에 더한다
                let top_cap = tbl.filter(|t| t.caption.as_ref().is_some_and(|c| matches!(c.direction, CaptionDirection::Top))).map_or(0, |t| caption_extra(doc, t));
                let h = match tbl {
                    Some(t) => table_height(doc, t)?,
                    None => cm.height as i32,
                };
                // 쪽 기준 개체는 앵커와 무관하게 놓인다
                if !matches!(cm.vert_rel_to, VertRelTo::Para) {
                    let is_paper = matches!(cm.vert_rel_to, VertRelTo::Paper);
                    let mut org = if is_paper { -margin_top } else { 0 };
                    let area = if is_paper { paper_h } else { bh };
                    match cm.vert_align {
                        VertAlign::Bottom => org += area - (a + h + b) - 2 * off,
                        VertAlign::Center => org += (area - (a + h + b)) / 2 - off,
                        _ => {}
                    }
                    f.floats.push((org + off, org + off + a + h + b));
                    if tbl.is_some() {
                        f.tops.push((pi, ci, f.page, org + off + a + top_cap));
                    }
                    continue;
                }
                let top = f.below(base + off, a + b + 1);
                let Some(t) = tbl else {
                    f.floats.push((top, top + a + h + b));
                    continue;
                };
                let can_split = !matches!(t.page_break, TablePageBreak::None);
                // 함께 앵커된 뒤 표도 쪼개지 않고 다음 쪽으로 간다
                let tables_here = tb[i].iter().filter(|&&k| matches!(p.controls[k], Control::Table(_))).count();
                if f.carried.is_empty() && tables_here >= 2 && tb[i][0] != ci && top + a + h + b >= bh {
                    f.carried.push((0, a + h + b, Some((pi, ci, a + top_cap))));
                    own_carried = true;
                    continue;
                }
                if !f.carried.is_empty() {
                    // 앞 개체가 다음 쪽으로 넘어갔으면 이 표도 그 아래부터 놓인다
                    let ch: i32 = f.carried.iter().map(|x| x.1).sum();
                    let fr = if can_split { split_table(doc, t, bh - 1 - ch - a - b, bh - 1 - a - b) } else { None };
                    let (extra, last) = fr.as_ref().map_or((0, h), |x| (x.len() as u32 - 1, x[x.len() - 1]));
                    f.carried.push((extra, a + last + b, Some((pi, ci, a + top_cap))));
                    own_carried = true;
                    continue;
                }
                let fr = if can_split { split_table(doc, t, bh - 1 - top - a - b, bh - 1 - a - b) } else { None };
                match fr {
                    None if top + a + h + b >= bh && top > 0 => {
                        if cm.flow_with_text {
                            // 나눌 수 없는 표가 안 들어가면 다음 쪽 맨 위로 간다
                            f.carried.push((0, a + h + b, Some((pi, ci, a + top_cap))));
                            own_carried = true;
                        } else {
                            // 본문과 함께 움직이지 않는 표는 쪽 안으로 올라온다
                            let t2 = (bh - (a + h + b)).max(0);
                            f.floats.push((t2, t2 + a + h + b));
                            f.tops.push((pi, ci, f.page, t2 + a + top_cap));
                        }
                    }
                    None => {
                        f.floats.push((top, top + a + h + b));
                        f.tops.push((pi, ci, f.page, top + a + top_cap));
                    }
                    Some(x) if x.len() == 1 => {
                        f.floats.push((top, top + a + x[0] + b));
                        f.tops.push((pi, ci, f.page, top + a + top_cap));
                    }
                    Some(x) => {
                        // 쪽보다 큰 조각은 규칙이 줄로 자르지 못한 행이다(칸 안 떠 있는 개체 등). 이 뒤 위치를 알 수 없다
                        if x.iter().any(|&h| h > bh - 1 - a - b) {
                            return None;
                        }
                        if x[0] > 0 {
                            f.tops.push((pi, ci, f.page, top + a + top_cap));
                            // 칸 안에 떠 있는 개체가 있으면 엔진 칸 줄 단위와 달라 조각은 옛 경로에 맡긴다
                            let cell_float = t.cells.iter().any(|k| k.paragraphs.iter().any(|q| q.controls.iter().any(|y| object_common(y).is_some_and(|m| !m.treat_as_char))));
                            if let (false, Some((_, d))) = (cell_float, split_table_frags(doc, t, bh - 1 - top - a - b, bh - 1 - a - b)) {
                                SPLITS.with(|v| v.borrow_mut().push((pi, ci, f.page - 1, a, b, x[x.len() - 1], d)));
                            }
                        }
                        // 앞서 넘어온 개체가 있으면 그 아래에 놓는다
                        f.page += x.len() as u32 - 2;
                        f.next_page();
                        let st = if x.len() == 2 { f.floats.last().map_or(0, |v| v.1) } else { 0 };
                        f.floats = vec![(0, st + a + x[x.len() - 1] + b)];
                        fragmented = true;
                        after_split = true;
                    }
                }
            }
            if own_carried && !empty {
                f.next_page();
                cur = 0;
                if i == 0 {
                    out[pi] = (f.page, 0);
                }
            }
            if fragmented {
                cur = if i > 0 { f.floats.last().map_or(0, |v| v.1) } else { 0 };
                // 빈 앵커 줄이거나 첫 조각이 줄 아래에서 시작하면 줄은 앞쪽에 남는다
                if i == 0 && ((empty && !has_tac && tb[0].len() < 2 && !no_adjust) || last_off >= prev + heights[0]) {
                    // 앵커 줄은 앞쪽에 남았다. 새 쪽 커서는 맨 위이고 다음 줄은 조각 바닥에 비킨다
                    f.y = 0;
                    whole_moved = n == 1;
                    break;
                }
            }
            // 빈 앵커 줄은 자기 개체에 비키지 않는다. 글자처럼 취급 개체가 든 줄은 빈 줄이 아니다
            // 위아래 표가 둘 이상 앵커된 줄도 첫 표 아래로 밀린다
            let own_para = tb[0].len() < 2 && tb[0].iter().any(|&ci| {
                object_common(&p.controls[ci]).is_some_and(|m| matches!(m.vert_rel_to, VertRelTo::Para))
            }) && !has_tac;
            if !(i == 0 && empty && own_para && !no_adjust) {
                cur = f.below(cur, heights[i]);
                if i == 0 {
                    out[pi] = (f.page, cur);
                }
            }
            if cur + heights[i] + f.note_used >= bh && (i > 0 || cur > 0) {
                f.next_page();
                cur = 0;
                if i == 0 {
                    out[pi] = (f.page, cur);
                }
            }
            // 글자처럼 취급 표는 그 줄 위에 바깥 위 여백을 더한 자리다
            for (ci, c) in p.controls.iter().enumerate() {
                if let Control::Table(t) = c {
                    if t.common.treat_as_char && lines_of.get(ci).copied().unwrap_or(0) == i {
                        let cap = if t.caption.as_ref().is_some_and(|k| matches!(k.direction, CaptionDirection::Top)) { caption_extra(doc, t) } else { 0 };
                        f.tops.push((pi, ci, f.page, cur + t.outer_margin_top as i32 + cap));
                    }
                }
            }
            f.note_used = cost(f.note_used, &notes[i]);
            f.y = cur + heights[i] + lines(p)[i].line_spacing;
            cur = f.y;
        }
        if whole_moved {
            continue;
        }
        f.y += next;
    }
    let tops = std::mem::take(&mut f.tops);
    Some((f.page, out, tops))
}

/// 행마다 높이(칸 간격 제외). 위에서부터 확정한다
pub fn row_heights(doc: &Document, t: &Table) -> Option<Vec<i32>> {
    if !table_ok(t) {
        return None;
    }
    let rows = t.row_count as usize;
    let cs = t.cell_spacing as i32;
    let u = if t.raw_table_record_attr & 0x08 != 0 { 1 } else { 100 };
    let mut ends: Vec<Vec<(usize, i32)>> = vec![Vec::new(); rows];
    for c in &t.cells {
        let r0 = c.row as usize;
        let r1 = (r0 + c.row_span.max(1) as usize - 1).min(rows.saturating_sub(1));
        let pad = cell_padding(t, c);
        let content = stack(doc, &c.paragraphs)?;
        ends[r1].push((r0, (c.height as i32).max(u.max(pad)).max(pad + content)));
    }
    let mut tops = vec![cs; rows + 1];
    for r in 0..rows {
        let mut nxt = tops[r] + u;
        for &(r0, need) in &ends[r] {
            nxt = nxt.max(tops[r0] + need + cs);
        }
        tops[r + 1] = nxt;
    }
    Some((0..rows).map(|r| tops[r + 1] - tops[r] - cs).collect())
}

fn collect_rows(doc: &Document, ps: &[Paragraph], out: &mut Vec<Option<Vec<i32>>>) {
    for p in ps {
        for c in &p.controls {
            if let Control::Table(t) = c {
                out.push(row_heights(doc, t));
                for cell in &t.cells {
                    collect_rows(doc, &cell.paragraphs, out);
                }
            }
        }
    }
}

fn assign_rows(ps: &mut [Paragraph], it: &mut std::vec::IntoIter<Option<Vec<i32>>>) {
    for p in ps {
        for c in &mut p.controls {
            if let Control::Table(t) = c {
                t.rule_rows = it.next().flatten();
                for cell in &mut t.cells {
                    assign_rows(&mut cell.paragraphs, it);
                }
            }
        }
    }
}

/// 본문 표(칸 안 표 포함)에 규칙 행 높이를 적어 둔다
pub fn fill_rule_rows(doc: &mut Document) {
    let mut vals = Vec::new();
    for sec in &doc.sections {
        collect_rows(doc, &sec.paragraphs, &mut vals);
    }
    let mut it = vals.into_iter();
    for sec in &mut doc.sections {
        assign_rows(&mut sec.paragraphs, &mut it);
    }
}

/// 나뉠 표의 조각을 문단에 적는다. 쪽 나누기 전에 부른다
pub fn fill_rule_split(doc: &mut Document) {
    for si in 0..doc.sections.len() {
        SPLITS.with(|v| v.borrow_mut().clear());
        let done = simulate_section(doc, &doc.sections[si]).is_some();
        let got = SPLITS.with(|v| std::mem::take(&mut *v.borrow_mut()));
        for p in &mut doc.sections[si].paragraphs {
            p.rule_split.clear();
        }
        if done {
            for (pi, ci, page, a, b, last, frags) in got {
                doc.sections[si].paragraphs[pi].rule_split.push((ci, page, a, b, last, frags));
            }
        }
    }
}
