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
    let src = if p.line_segs.is_empty() { &p.rule_lines } else { &p.line_segs };
    let v: Vec<_> = src.iter().filter(|s| s.tag & (1 << 17) != 0).collect();
    if v.is_empty() {
        src.iter().collect()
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
/// 그 줄 모든 글자(문단 끝 포함) 크기의 최대
fn line_char_size(doc: &Document, p: &Paragraph, i: usize) -> i32 {
    let v = lines(p);
    let start = v[i].text_start;
    let end = v.get(i + 1).map_or(u32::MAX, |s| s.text_start);
    let mut size = 0;
    for (k, r) in p.char_shapes.iter().enumerate() {
        let next = p.char_shapes.get(k + 1).map_or(u32::MAX, |x| x.start_pos);
        if r.start_pos < end && next > start {
            if let Some(c) = doc.doc_info.char_shapes.get(r.char_shape_id as usize) {
                size = size.max(c.base_size);
            }
        }
    }
    size
}

/// 줄 뒤 간격. 엔진 값을 쓰되 문단 끝 글자가 줄을 키웠으면 비율 간격을 그 크기로 다시 낸다
fn line_gap(doc: &Document, p: &Paragraph, i: usize) -> i32 {
    use crate::model::style::LineSpacingType;
    let v = lines(p);
    if p.line_segs_saved {
        return v[i].line_spacing;
    }
    let size = line_char_size(doc, p, i);
    match doc.doc_info.para_shapes.get(p.para_shape_id as usize) {
        Some(ps) if size > v[i].text_height && matches!(ps.line_spacing_type, LineSpacingType::Percent) => {
            4 * (((size / 4) as i64 * (ps.line_spacing - 100) as i64 + 50) / 100) as i32
        }
        _ => v[i].line_spacing,
    }
}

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
    // 글자처럼 취급 개체가 든 줄은 개체 높이가 들어가므로 저장 또는 엔진 값을 쓴다
    let v = lines(p);
    // 저장 줄은 그 값을 쓴다. 식은 엔진이 만든 줄에만 쓴다
    if p.line_segs_saved {
        return Some(v[i].text_height);
    }
    // 줄 높이 = 글자 크기와 그 줄 글자처럼 취급 개체(높이 + 바깥 여백)의 최대
    let mut h = line_char_size(doc, p, i);
    let mut has_object = false;
    for (&l, c) in control_lines(p).iter().zip(&p.controls) {
        if l != i {
            continue;
        }
        let Some(m) = object_common(c) else { continue };
        if !m.treat_as_char {
            continue;
        }
        let obj = match c {
            Control::Table(t) => table_height(doc, t)? + t.outer_margin_top as i32 + t.outer_margin_bottom as i32 + caption_extra(doc, t),
            _ => m.height as i32 + m.margin.top as i32 + m.margin.bottom as i32 + object_caption_extra(doc, c),
        };
        has_object = true;
        h = h.max(obj);
    }
    // 글자 줄은 엔진 값(글꼴 지표 경로 포함)과 글자 크기 중 큰 값이다
    Some(if has_object { h } else { h.max(v[i].text_height) })
}

/// 문단을 위에서부터 쌓아 내용 바닥을 낸다. 마지막 줄 뒤 간격은 넣지 않는다. 줄 배치가 없으면 None
pub fn stack(doc: &Document, paras: &[Paragraph]) -> Option<i32> {
    stack_items(doc, paras, &mut None)
}

/// stack 과 같이 쌓으며 줄과 떠 있는 개체의 위치를 적는다
fn stack_items(doc: &Document, paras: &[Paragraph], items: &mut Option<Vec<RuleCellItem>>) -> Option<i32> {
    let mut y = 0i32;
    let mut bottom = 0i32;
    let mut floats: Vec<(i32, i32)> = Vec::new();
    for (pi, p) in paras.iter().enumerate() {
        let (prev, next) = para_spacing(doc, p);
        if lines(p).is_empty() {
            return None;
        }
        let anchor = y;
        // 빈 문단 첫 줄은 자기 개체에만 비키지 않는다
        let mut empty_anchor = false;
        for (ci, c) in p.controls.iter().enumerate() {
            let Some(cm) = object_common(c) else { continue };
            if cm.treat_as_char {
                continue;
            }
            if !matches!(cm.vert_rel_to, VertRelTo::Para) || !cm.flow_with_text {
                if let Some(v) = items {
                    v.push(RuleCellItem::Object { para: pi, control: ci, y: anchor, rows: None });
                }
                continue;
            }
            let (a, b, h) = match c {
                Control::Table(t) => (
                    t.outer_margin_top as i32,
                    t.outer_margin_bottom as i32 + caption_extra(doc, t),
                    table_height(doc, t)?,
                ),
                _ => (cm.margin.top as i32, cm.margin.bottom as i32 + object_caption_extra(doc, c), cm.height as i32),
            };
            let mut top = (anchor + signed(cm.vertical_offset).max(0)).max(0);
            // 위아래 아닌 개체는 줄을 막지 않아도 칸을 키운다
            if !matches!(cm.text_wrap, TextWrap::TopAndBottom) {
                if let Some(v) = items {
                    v.push(RuleCellItem::Object { para: pi, control: ci, y: top, rows: None });
                }
                bottom = bottom.max(top + a + h + b);
                continue;
            }
            floats.sort();
            for &(fa, fb) in &floats {
                if top < fb && top + a + h + b > fa {
                    top = fb;
                }
            }
            if let Some(v) = items {
                v.push(RuleCellItem::Object { para: pi, control: ci, y: top, rows: None });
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
            if let Some(v) = items {
                v.push(RuleCellItem::Line { para: pi, line: i, y: top });
            }
            bottom = bottom.max(top + h);
            y = top + h + line_gap(doc, p, i);
        }
        y += next;
    }
    Some(bottom)
}

/// 칸 안 여백 (왼, 오, 위, 아래). 칸 여백 표지가 켜지면 칸 값, 꺼지면 표 값을 통째로 고른다
pub fn cell_margins(t: &Table, c: &Cell) -> (i32, i32, i32, i32) {
    let m = if c.apply_inner_margin { &c.padding } else { &t.padding };
    (m.left as i32, m.right as i32, m.top as i32, m.bottom as i32)
}

fn cell_padding(t: &Table, c: &Cell) -> i32 {
    let m = cell_margins(t, c);
    m.2 + m.3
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

pub use crate::model::paragraph::{RuleCellItem, RuleFrag, RuleFragCell};

/// 칸 흐름 단위가 무엇인가
#[derive(Clone, Copy)]
enum UnitKind {
    Line(usize),
    Row(usize, usize),
    Object(usize),
}

/// para_lines 와 같은 순서의 단위 정체
fn para_kinds(doc: &Document, p: &Paragraph) -> Option<Vec<UnitKind>> {
    let mut out = Vec::new();
    let mut floats = false;
    for (ci, x) in p.controls.iter().enumerate() {
        let Some(m) = object_common(x) else { continue };
        if m.treat_as_char {
            continue;
        }
        floats = true;
        if let Control::Table(t) = x {
            for r in 0..row_heights(doc, t)?.len() {
                out.push(UnitKind::Row(ci, r));
            }
        } else {
            out.push(UnitKind::Object(ci));
        }
    }
    for i in 0..lines(p).len() {
        if floats && i == 0 && !has_text(p) {
            continue;
        }
        out.push(UnitKind::Line(i));
    }
    Some(out)
}

/// 문단 하나의 칸 흐름 단위. 위아래 개체는 앵커 앞에 놓는다. 표는 행 단위로 잘리고 그림은 통째다
fn para_lines(doc: &Document, p: &Paragraph) -> Option<Vec<CellLine>> {
    let mut out = Vec::new();
    let (prev, next) = para_spacing(doc, p);
    if lines(p).is_empty() {
        return None;
    }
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
            line_gap(doc, p, i) + if i == n - 1 { next } else { 0 },
            if i == 0 { prev } else { 0 },
        ));
    }
    Some(out)
}

/// 나누기 중인 칸
struct FlowCell {
    /// 표의 칸 순서
    index: usize,
    row: usize,
    col: u16,
    rs: usize,
    pad: i32,
    decl: i32,
    min_h: i32,
    header: bool,
    /// 문단별 (줄들, 문단 모양 속성)
    paras: Vec<(Vec<CellLine>, u32)>,
    /// 다음에 놓을 문단과 줄
    pi: usize,
    li: usize,
    /// 앞 조각들이 이 칸에 쓴 높이
    used: i32,
    /// 칸 내용 바닥(개체, 캡션 포함)
    whole: i32,
    /// 문단별 단위의 정체. 줄로 못 자르는 칸은 비어 있다
    kinds: Vec<Vec<UnitKind>>,
    /// 줄로 못 자르는 칸의 배치
    whole_items: Vec<RuleCellItem>,
}

impl FlowCell {
    /// 두 위치 사이 단위의 배치. 위치는 조각 내용 위 끝 기준
    fn items(&self, a: (usize, usize), b: (usize, usize)) -> Vec<RuleCellItem> {
        if self.kinds.is_empty() {
            return if a == (0, 0) && b != a { self.whole_items.clone() } else { Vec::new() };
        }
        let mut out: Vec<RuleCellItem> = Vec::new();
        let mut y = 0;
        let (mut pi, mut li) = a;
        while (pi, li) < b && pi < self.paras.len() {
            let ls = &self.paras[pi].0;
            if li >= ls.len() {
                pi += 1;
                li = 0;
                continue;
            }
            let (h, sp, pv) = ls[li];
            y += pv;
            match self.kinds[pi][li] {
                UnitKind::Line(line) => out.push(RuleCellItem::Line { para: pi, line, y }),
                UnitKind::Object(control) => out.push(RuleCellItem::Object { para: pi, control, y, rows: None }),
                UnitKind::Row(control, r) => match out.last_mut() {
                    Some(RuleCellItem::Object { para, control: c, rows: Some(v), .. }) if *para == pi && *c == control => v.1 = r + 1,
                    _ => out.push(RuleCellItem::Object { para: pi, control, y, rows: Some((r, r + 1)) }),
                },
            }
            y += h + sp;
            li += 1;
        }
        out
    }

    /// 지금까지 놓은 줄 수
    fn consumed(&self) -> usize {
        self.paras[..self.pi.min(self.paras.len())].iter().map(|p| p.0.len()).sum::<usize>() + self.li
    }

    /// 두 위치 사이 줄을 쌓은 높이(마지막 줄 뒤 간격 제외)
    fn body(&self, a: (usize, usize), b: (usize, usize)) -> i32 {
        let (mut used, mut last) = (0, 0);
        let (mut pi, mut li) = a;
        while (pi, li) < b && pi < self.paras.len() {
            let ls = &self.paras[pi].0;
            if li >= ls.len() {
                pi += 1;
                li = 0;
                continue;
            }
            let (h, sp, pv) = ls[li];
            used += pv + h + sp;
            last = sp;
            li += 1;
        }
        used - last
    }

    /// 한계 안에 내용을 흘린다. 한계 None 이면 끝까지 놓는다.
    /// 반환: (Done | Partial | Nothing, 이 조각 내용 높이)
    fn flow(&mut self, limit: Option<i32>, continuing: bool) -> (FlowEnd, i32) {
        const KEEP_LINES: u32 = 1 << 18;
        const KEEP_NEXT: u32 = 1 << 17;
        const WIDOW: u32 = 1 << 16;
        let inner = limit.map(|l| (l - self.pad).max(0));
        let start = (self.pi, self.li);
        let (mut pi, mut li) = start;
        let (mut used, mut last_sp, mut placed) = (0, 0, 0);
        while pi < self.paras.len() {
            let n = self.paras[pi].0.len();
            let attr = self.paras[pi].1;
            while li < n {
                let (h, sp, pv) = self.paras[pi].0[li];
                let over = inner.is_some_and(|i| used + pv + h > i);
                if over && !(placed == 0 && continuing) {
                    let first = pi == start.0;
                    let run = li - if first { start.1 } else { 0 };
                    let mut back = false;
                    if !first && li > 0 && attr & KEEP_LINES != 0 {
                        back = true;
                    } else if li > 0 && attr & WIDOW != 0 {
                        if n < 4 || li == 1 {
                            back = !first;
                        } else if li == n - 1 && run > 1 {
                            li -= 1;
                        }
                    }
                    if !back && li == 0 && !first {
                        back = true;
                    }
                    if back {
                        let mut q = pi;
                        while q > start.0 && self.paras[q - 1].1 & KEEP_NEXT != 0 {
                            q -= 1;
                        }
                        if q > start.0 {
                            pi = q;
                        }
                        li = 0;
                    }
                    self.pi = pi;
                    self.li = li;
                    let end = if (pi, li) != start { FlowEnd::Partial } else { FlowEnd::Nothing };
                    return (end, self.pad + self.body(start, (pi, li)));
                }
                used += pv + h + sp;
                placed += 1;
                last_sp = sp;
                li += 1;
            }
            pi += 1;
            li = 0;
        }
        self.pi = pi;
        self.li = 0;
        // 처음부터 끝까지 다 놓았으면 내용은 칸 내용 바닥이다
        let body = used - last_sp;
        (FlowEnd::Done, self.pad + if start == (0, 0) { body.max(self.whole) } else { body })
    }
}

#[derive(Clone, Copy, PartialEq)]
enum FlowEnd {
    Done,
    Partial,
    Nothing,
}

/// 한 조각에 놓인 칸 하나
#[derive(Clone)]
struct Placed {
    cell: usize,
    y: i32,
    h: i32,
    content: i32,
    /// 앞 조각에서 이어진 칸
    continued: bool,
    /// 내용을 못 놓았거나 이미 끝난 칸
    idle: bool,
    /// 내용을 다 놓은 칸
    done: bool,
    /// 다음 조각으로 이어지는 칸
    next: bool,
}

fn load_flow_cells(doc: &Document, t: &Table, u: i32) -> Option<Vec<FlowCell>> {
    let mut out = Vec::with_capacity(t.cells.len());
    for (index, c) in t.cells.iter().enumerate() {
        let pad = cell_padding(t, c);
        let mut plan = Some(Vec::new());
        let whole = stack_items(doc, &c.paragraphs, &mut plan)?;
        let mut paras = Vec::with_capacity(c.paragraphs.len());
        let mut ok = true;
        for p in &c.paragraphs {
            let attr = doc.doc_info.para_shapes.get(p.para_shape_id as usize).map_or(0, |s| s.attr1);
            match para_lines(doc, p) {
                Some(ls) => paras.push((ls, attr)),
                None => {
                    ok = false;
                    break;
                }
            }
        }
        let mut kinds = Vec::new();
        if ok {
            for p in &c.paragraphs {
                kinds.push(para_kinds(doc, p)?);
            }
        } else {
            // 줄로 못 자르는 칸은 내용 전체를 한 단위로 본다
            paras = vec![(vec![(whole, 0, 0)], 0)];
        }
        out.push(FlowCell {
            index,
            row: c.row as usize,
            col: c.col,
            rs: c.row_span.max(1) as usize,
            pad,
            decl: c.height as i32,
            min_h: u.max(pad),
            header: c.is_header,
            paras,
            pi: 0,
            li: 0,
            used: 0,
            whole,
            kinds,
            whole_items: plan.unwrap_or_default(),
        });
    }
    out.sort_by_key(|c| (c.row, c.col));
    Some(out)
}

/// 표를 나눠 조각 높이 목록을 낸다. 첫 원소 0 이면 첫 조각을 놓지 못한 것이다
fn split_table(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<Vec<i32>> {
    split_table_frags(doc, t, first_room, page_room).map(|x| x.0)
}

/// 조각 높이와 조각마다의 행, 칸 줄 범위.
/// 조각은 행을 위에서부터 놓아 만든다. 칸은 한계까지 줄을 놓고, 못 다 놓은 칸은 다음 조각으로 이어진다.
fn split_table_frags(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<(Vec<i32>, Vec<RuleFrag>)> {
    /// 내용을 다 놓은 칸의 남은 선언이 이 값 미만이면 버린다: 1mm(283) + 10pt(1000)
    const DROP_REST: i32 = 1283;
    if !table_ok(t) {
        return None;
    }
    let rows = t.row_count as usize;
    let cs = t.cell_spacing as i32;
    let u = if t.raw_table_record_attr & 0x08 != 0 { 1 } else { 100 };
    // 파서는 HWPX pageBreak=TABLE 을 CellBreak, CELL 을 RowBreak 로 옮긴다
    let whole_rows = matches!(t.page_break, TablePageBreak::CellBreak);
    let line_cut = matches!(t.page_break, TablePageBreak::RowBreak);
    let mut cells = load_flow_cells(doc, t, u)?;

    // 병합 묶음: block[r] = r 에서 시작하는 칸이 걸친 끝 행, block_start[r] = r 이 든 묶음의 시작 행
    let mut block: Vec<usize> = (1..=rows).collect();
    for c in &cells {
        block[c.row] = block[c.row].max(c.row + c.rs);
    }
    let block_end = |r: usize| {
        let mut e = block[r];
        let mut q = r + 1;
        while q < e && q < rows {
            e = e.max(block[q]);
            q += 1;
        }
        e
    };
    let mut block_start: Vec<usize> = (0..rows).collect();
    let mut head_n = 0;
    {
        let mut r = 0;
        let mut still_head = true;
        while r < rows {
            let e = block_end(r);
            for k in r..e.min(rows) {
                block_start[k] = r;
            }
            still_head = still_head && cells.iter().any(|c| c.row == r && c.header);
            if still_head {
                head_n = e;
            }
            r = e;
        }
    }
    let head_lim = if t.repeat_header { head_n } else { 0 };

    let mut frags: Vec<i32> = Vec::new();
    let mut descs: Vec<RuleFrag> = Vec::new();
    let mut head_h = 0;
    let mut start_row = 0usize;
    let mut conts: Vec<(usize, bool)> = Vec::new();
    let mut room = first_room;
    let mut forced = false;
    let mut fi = 0usize;
    let mut guard = 0;
    loop {
        guard += 1;
        if guard > 5000 {
            return None;
        }
        let snap: Vec<(usize, usize, i32)> = cells.iter().map(|c| (c.pi, c.li, c.used)).collect();
        let mut y = cs + if head_h > 0 { cs + head_h } else { 0 };
        let mut placed: Vec<Placed> = Vec::new();
        let mut row_of: Vec<(usize, usize)> = Vec::new(); // (행, 그 행 첫 Placed 번호)
        let mut row_ys: Vec<i32> = Vec::new();
        let mut stop_at: Option<usize> = None;
        let mut r = start_row;
        let mut first_entry = true;
        let mut failed = false;
        loop {
            if !first_entry && stop_at.is_some_and(|s| s <= r) {
                break;
            }
            let at = placed.len();
            if first_entry {
                for &(i, was_done) in &conts {
                    let c = &cells[i];
                    let h0 = c.min_h.max(c.decl.max(c.min_h) - c.used);
                    placed.push(Placed { cell: i, y, h: h0, content: 0, continued: true, idle: false, done: was_done, next: false });
                }
            }
            if r < rows {
                for i in 0..cells.len() {
                    if cells[i].row == r && !(first_entry && conts.iter().any(|x| x.0 == i)) {
                        let h = cells[i].decl.max(cells[i].min_h);
                        placed.push(Placed { cell: i, y, h, content: 0, continued: false, idle: false, done: false, next: false });
                    }
                }
            } else if placed.len() == at {
                break;
            }
            row_of.push((r, at));
            row_ys.push(y);
            let limit = if head_lim > 0 && r < head_lim { None } else { Some((room - u - cs - y).max(0)) };
            let is_last = r + 1 >= rows;
            let tbl_limit = if whole_rows && limit.is_some() && block_start[r.min(rows - 1)] <= start_row && forced { None } else { limit };
            let table_mode = whole_rows && tbl_limit.is_some();
            let cell_mode = line_cut && limit.is_some();
            enum Fail {
                Nothing,
                Back(usize),
                Drop,
            }
            let mut fail: Option<Fail> = None;
            let mut any_next = false;
            for k in at..placed.len() {
                let i = placed[k].cell;
                if (table_mode && tbl_limit.unwrap_or(0) < placed[k].h) || placed[k].done {
                    placed[k].idle = true;
                } else {
                    let (res, content) = cells[i].flow(if cell_mode { limit } else { None }, placed[k].continued);
                    match res {
                        FlowEnd::Done => placed[k].done = true,
                        FlowEnd::Partial => placed[k].next = true,
                        FlowEnd::Nothing => {
                            placed[k].next = true;
                            placed[k].idle = true;
                        }
                    }
                    placed[k].content = content;
                }
                let val = if placed[k].idle { cells[i].min_h } else { placed[k].content };
                if table_mode && (placed[k].idle || tbl_limit.unwrap_or(0) < val) {
                    fail = Some(if start_row < block_start[r.min(rows - 1)] { Fail::Back(block_start[r.min(rows - 1)]) } else { Fail::Nothing });
                    break;
                }
                if cell_mode && placed[k].idle && !placed[k].continued {
                    if start_row < r {
                        fail = Some(Fail::Drop);
                        break;
                    }
                    if !forced {
                        fail = Some(Fail::Nothing);
                        break;
                    }
                }
                if val < placed[k].h {
                    let lim = limit.unwrap_or(i32::MAX);
                    if cell_mode && lim < placed[k].h {
                        let x = lim.max(val);
                        placed[k].next = !placed[k].done || DROP_REST <= placed[k].h - x;
                        placed[k].h = x;
                    }
                } else {
                    placed[k].h = val;
                }
                if placed[k].next {
                    let e = cells[i].row + cells[i].rs;
                    stop_at = Some(stop_at.map_or(e, |s| s.min(e)));
                    any_next = true;
                }
            }
            match fail {
                Some(Fail::Nothing) => {
                    failed = true;
                    break;
                }
                Some(Fail::Back(to)) => {
                    while row_of.last().is_some_and(|x| x.0 >= to) {
                        let (_, a) = row_of.pop().unwrap();
                        placed.truncate(a);
                    }
                    for (i, s) in snap.iter().enumerate() {
                        if !placed.iter().any(|x| x.cell == i) {
                            cells[i].pi = s.0;
                            cells[i].li = s.1;
                        }
                    }
                    stop_at = Some(to);
                    break;
                }
                Some(Fail::Drop) => {
                    let (_, a) = row_of.pop().unwrap();
                    let dropped: Vec<usize> = placed[a..].iter().map(|x| x.cell).collect();
                    placed.truncate(a);
                    for i in dropped {
                        if !placed.iter().any(|x| x.cell == i) {
                            cells[i].pi = snap[i].0;
                            cells[i].li = snap[i].1;
                        }
                    }
                    break;
                }
                None => {}
            }
            if is_last && !any_next {
                break;
            }
            // 행 바닥: 이 행에서 끝나는 칸의 바닥이 정한다
            let mut bottom = y + u;
            for x in &placed {
                if cells[x.cell].row + cells[x.cell].rs == r + 1 {
                    bottom = bottom.max(x.y + x.h + cs);
                }
            }
            for x in &mut placed {
                if cells[x.cell].row + cells[x.cell].rs == r + 1 {
                    x.h = bottom - x.y - cs;
                }
            }
            y = bottom;
            r += 1;
            first_entry = false;
        }
        if failed {
            for (i, s) in snap.iter().enumerate() {
                cells[i].pi = s.0;
                cells[i].li = s.1;
                cells[i].used = s.2;
            }
            if fi == 0 && frags.is_empty() {
                // 첫 조각에 아무것도 못 놓음: 다음 쪽에서 다시
                frags.push(0);
                room = page_room;
                forced = true;
                continue;
            }
            if forced {
                return None;
            }
            forced = true;
            continue;
        }
        let (last, last_at) = *row_of.last()?;
        let ly = placed.get(last_at).map_or(y, |x| x.y);
        if !whole_rows {
            // 마지막 행 다음 행까지 걸친 칸은 이어진다
            let th = stop_at.map_or(last + 2, |s| s.min(last + 2));
            for x in &mut placed {
                if !x.next && cells[x.cell].row + cells[x.cell].rs >= th {
                    x.next = true;
                }
            }
        }
        let mut bottom = ly + u;
        for x in &placed {
            if x.next || cells[x.cell].row + cells[x.cell].rs == last + 1 {
                bottom = bottom.max(x.y + x.h + cs);
            }
        }
        for x in &mut placed {
            if x.next || cells[x.cell].row + cells[x.cell].rs == last + 1 {
                x.h = bottom - x.y - cs;
            }
        }
        let any_cont = placed.iter().any(|x| x.next);
        // 조각 높이: 마지막 행을 지나는 첫 열 칸의 바닥 + 칸 간격
        let base = placed
            .iter()
            .find(|x| cells[x.cell].col == 0 && cells[x.cell].row <= last && last < cells[x.cell].row + cells[x.cell].rs)
            .or(placed.last())?;
        let frag_h = base.y + base.h + cs;
        frags.push(frag_h);

        // 엔진에 넘길 조각 범위: 줄 수는 한 행 칸만 센다
        let row_cut = |cells: &[FlowCell], row: usize, pos: &[(usize, usize, i32)]| -> Vec<usize> {
            let own: Vec<usize> = (0..cells.len()).filter(|&i| cells[i].row == row && cells[i].rs == 1).collect();
            own.iter()
                .map(|&i| cells[i].paras[..pos[i].0.min(cells[i].paras.len())].iter().map(|p| p.0.len()).sum::<usize>() + pos[i].1)
                .collect()
        };
        let cont_own = conts.iter().any(|x| cells[x.0].rs == 1);
        let start_cut = if cont_own { row_cut(&cells, start_row, &snap) } else { Vec::new() };
        let last_cut = placed.iter().any(|x| x.next && cells[x.cell].rs == 1 && cells[x.cell].row == last);
        let end_cut = if last_cut {
            cells.iter().filter(|c| c.row == last && c.rs == 1).map(FlowCell::consumed).collect()
        } else {
            Vec::new()
        };
        descs.push(RuleFrag {
            start_row,
            end_row: last + 1,
            start_cut,
            end_cut,
            // 이어지는 첫 행의 높이는 그 행의 한 행 칸이 정한다
            start_h: placed.iter().filter(|x| x.continued && cells[x.cell].rs == 1).map(|x| x.h).max(),
            end_h: if last_cut { Some(bottom - ly - cs) } else { None },
            height: frag_h,
            rooms: (first_room, page_room),
            rows: row_of.iter().map(|x| x.0).zip(row_ys.iter().copied()).collect(),
            head_rows: if head_h > 0 { head_n } else { 0 },
            cells: placed
                .iter()
                .map(|x| {
                    let c = &cells[x.cell];
                    RuleFragCell {
                        cell: c.index,
                        y: x.y,
                        h: x.h,
                        items: if x.idle { Vec::new() } else { c.items((snap[x.cell].0, snap[x.cell].1), (c.pi, c.li)) },
                        content: if x.idle { 0 } else { x.content - c.pad },
                        idle: x.idle,
                        continued: x.continued,
                        next: x.next,
                    }
                })
                .collect(),
        });

        for x in &placed {
            cells[x.cell].used += x.h;
        }
        if fi == 0 && t.repeat_header && head_n > 0 && (any_cont || last + 1 < rows) {
            if let Some(hr) = placed.iter().find(|x| cells[x.cell].col == 0 && cells[x.cell].row < head_n && head_n - 1 < cells[x.cell].row + cells[x.cell].rs) {
                head_h = hr.y + hr.h - cs;
            }
        }
        if !any_cont && last + 1 >= rows {
            return Some((frags, descs));
        }
        // 다음 조각 시작 행
        let (mut max_end, mut max_cont) = (0usize, None::<usize>);
        conts.clear();
        for x in &placed {
            let c = &cells[x.cell];
            if c.row <= last && last < c.row + c.rs {
                if x.next {
                    max_cont = Some(max_cont.map_or(c.row, |m: usize| m.max(c.row)));
                    conts.push((x.cell, x.done));
                } else {
                    max_end = max_end.max(c.row + c.rs);
                }
            }
        }
        start_row = max_end.max(max_cont.unwrap_or(0));
        room = page_room;
        forced = false;
        fi += 1;
    }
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
    /// 줄을 막지 않는 어울림 개체: (위, 아래, 왼쪽, 오른쪽)
    squares: Vec<(i32, i32, i32, i32)>,
    col_w: i32,
}

impl Flow {
    fn next_page(&mut self) {
        self.page += 1;
        self.floats.clear();
        self.squares.clear();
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
        // 겹치는 어울림 개체를 모두 뺀 빈 띠가 최소 폭보다 좁으면 가장 먼저 끝나는 개체 바닥으로 내린다
        loop {
            let mut hit: Vec<(i32, i32, i32)> = self.squares.iter().filter(|q| top < q.1 && top + h > q.0).map(|q| (q.2, q.3, q.1)).collect();
            if hit.is_empty() {
                return top;
            }
            hit.sort();
            let (mut edge, mut widest) = (0, 0);
            for &(x0, x1, _) in &hit {
                widest = widest.max(x0 - edge);
                edge = edge.max(x1);
            }
            if widest.max(self.col_w - edge) >= 1440 {
                return top;
            }
            top = hit.iter().map(|x| x.2).min().unwrap_or(top);
        }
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
    simulate_full(doc, sec).map(|x| (x.0, x.1, x.2))
}

/// 위에 더해 문단 줄마다 놓인 쪽을 낸다
fn simulate_full(doc: &Document, sec: &Section) -> Option<(u32, Vec<(u32, i32)>, Vec<RuleTop>, Vec<Vec<u32>>)> {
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
    let mut f = Flow { page: 1, y: 0, note_used: 0, floats: Vec::new(), carried: Vec::new(), tops: Vec::new(), squares: Vec::new(), col_w };
    let mut after_split = false;
    let mut hidden: std::collections::HashMap<u32, u32> = std::collections::HashMap::new();
    let no_adjust = no_adjust_anchor(doc);
    let mut out = Vec::with_capacity(sec.paragraphs.len());
    let mut line_pages: Vec<Vec<u32>> = Vec::with_capacity(sec.paragraphs.len());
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
            cur += heights[i] + line_gap(doc, p, i);
        }
        let at_top = f.y == 0 && f.floats.is_empty();
        // 빈 줄 감추기: 안 들어가는 완전히 빈 문단은 쪽마다 둘까지 높이 0 으로 그 쪽에 남는다
        if sec.section_def.hide_empty_line && fit == 0 && !at_top && strict_empty(p) && hidden.get(&f.page).copied().unwrap_or(0) < 2 {
            *hidden.entry(f.page).or_insert(0) += 1;
            out.push((f.page, f.y + prev));
            line_pages.push(vec![f.page]);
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
                    c2 += line_height(doc, q, k)? + line_gap(doc, q, k);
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
        // 줄별 어울림 개체: (오프셋, 바깥 포함 높이, 왼쪽, 오른쪽)
        let mut sq: Vec<Vec<(i32, i32, i32, i32)>> = vec![Vec::new(); n];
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
                    let narrow = left.max(col_w - left - w) < 1440;
                    if !narrow && matches!(cm.vert_rel_to, VertRelTo::Para) {
                        let (oa, ob) = match c {
                            Control::Table(t) => (t.outer_margin_top as i32, t.outer_margin_bottom as i32),
                            _ => (cm.margin.top as i32, cm.margin.bottom as i32),
                        };
                        sq[lines_of.get(ci).copied().unwrap_or(0).min(n - 1)].push((signed(cm.vertical_offset).max(0), oa + cm.height as i32 + ob, left, left + w));
                    }
                    narrow
                }
                _ => false,
            };
            if blocks {
                tb[lines_of.get(ci).copied().unwrap_or(0).min(n - 1)].push(ci);
            }
        }
        out.push((f.page, ty));
        let mut this_lines: Vec<u32> = Vec::with_capacity(n);
        let has_tac = p.controls.iter().any(|c| object_common(c).is_some_and(|m| m.treat_as_char));
        let mut cur = ty;
        let mut whole_moved = false;
        for i in 0..n {
            let base = if i == 0 { cur - prev } else { cur };
            for &(off0, h0, x0, x1) in &sq[i] {
                f.squares.push((base + off0, base + off0 + h0, x0, x1));
            }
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
                // 세로쓰기 칸이 있는 표는 나누지 않는다
                let can_split = !matches!(t.page_break, TablePageBreak::None) && t.cells.iter().all(|k| k.text_direction == 0);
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
                    let fr = if can_split { split_table(doc, t, bh - 1 - ch - a - b, bh - 1 - a - b + top_cap) } else { None };
                    let (extra, last) = fr.as_ref().map_or((0, h), |x| (x.len() as u32 - 1, x[x.len() - 1]));
                    f.carried.push((extra, a + last + b, Some((pi, ci, a + top_cap))));
                    own_carried = true;
                    continue;
                }
                let fr = if can_split { split_table(doc, t, bh - 1 - top - a - b, bh - 1 - a - b + top_cap) } else { None };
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
                        if x[0] > 0 {
                            f.tops.push((pi, ci, f.page, top + a + top_cap));
                        }
                        if let Some((_, d)) = split_table_frags(doc, t, bh - 1 - top - a - b, bh - 1 - a - b + top_cap) {
                            SPLITS.with(|v| v.borrow_mut().push((pi, ci, f.page - 1, a, b, x[x.len() - 1], d)));
                        }
                        // 앞서 넘어온 개체가 있으면 그 아래에 놓는다
                        f.page += x.len() as u32 - 2;
                        f.next_page();
                        let st = if x.len() == 2 { f.floats.last().map_or(0, |v| v.1) } else { 0 };
                        f.floats = vec![(0, st + a + x[x.len() - 1] + b)];
                        fragmented = true;
                        after_split = true;
                        if x[0] == 0 {
                            f.tops.push((pi, ci, f.page + 1 - x.len() as u32 + 1, a + top_cap));
                        }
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
                    this_lines.resize(n, out[pi].0);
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
            this_lines.push(f.page);
            f.note_used = cost(f.note_used, &notes[i]);
            f.y = cur + heights[i] + line_gap(doc, p, i);
            cur = f.y;
        }
        line_pages.push(this_lines);
        if whole_moved {
            continue;
        }
        f.y += next;
    }
    let tops = std::mem::take(&mut f.tops);
    Some((f.page, out, tops, line_pages))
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

/// 칸마다 (내용 바닥, 배치). 칸 순서
fn cell_plans(doc: &Document, t: &Table) -> Option<Vec<(i32, Vec<RuleCellItem>)>> {
    t.cells
        .iter()
        .map(|c| {
            let mut v = Some(Vec::new());
            let b = stack_items(doc, &c.paragraphs, &mut v)?;
            Some((b, v.unwrap_or_default()))
        })
        .collect()
}

type RowPlan = (Option<Vec<i32>>, Option<Vec<(i32, Vec<RuleCellItem>)>>);

fn collect_shape(doc: &Document, s: &crate::model::shape::ShapeObject, out: &mut Vec<RowPlan>) {
    use crate::model::shape::ShapeObject;
    if let ShapeObject::Group(g) = s {
        for k in &g.children {
            collect_shape(doc, k, out);
        }
    } else if let Some(tb) = s.drawing().and_then(|d| d.text_box.as_ref()) {
        collect_rows(doc, &tb.paragraphs, out);
    }
}

fn collect_rows(doc: &Document, ps: &[Paragraph], out: &mut Vec<RowPlan>) {
    for p in ps {
        for c in &p.controls {
            match c {
                Control::Table(t) => {
                    out.push((row_heights(doc, t), cell_plans(doc, t)));
                    for cell in &t.cells {
                        collect_rows(doc, &cell.paragraphs, out);
                    }
                }
                Control::Header(h) => collect_rows(doc, &h.paragraphs, out),
                Control::Footer(h) => collect_rows(doc, &h.paragraphs, out),
                Control::Footnote(h) => collect_rows(doc, &h.paragraphs, out),
                Control::Endnote(h) => collect_rows(doc, &h.paragraphs, out),
                Control::Shape(s) => collect_shape(doc, s, out),
                _ => {}
            }
        }
    }
}

fn assign_shape(s: &mut crate::model::shape::ShapeObject, it: &mut std::vec::IntoIter<RowPlan>) {
    use crate::model::shape::ShapeObject;
    if let ShapeObject::Group(g) = s {
        for k in &mut g.children {
            assign_shape(k, it);
        }
    } else if let Some(tb) = s.drawing_mut().and_then(|d| d.text_box.as_mut()) {
        assign_rows(&mut tb.paragraphs, it);
    }
}

fn assign_rows(ps: &mut [Paragraph], it: &mut std::vec::IntoIter<RowPlan>) {
    for p in ps {
        for c in &mut p.controls {
            match c {
                Control::Table(t) => {
                    let (rows, plans) = it.next().unwrap_or((None, None));
                    t.rule_rows = rows;
                    t.rule_cells = plans;
                    for cell in &mut t.cells {
                        assign_rows(&mut cell.paragraphs, it);
                    }
                }
                Control::Header(h) => assign_rows(&mut h.paragraphs, it),
                Control::Footer(h) => assign_rows(&mut h.paragraphs, it),
                Control::Footnote(h) => assign_rows(&mut h.paragraphs, it),
                Control::Endnote(h) => assign_rows(&mut h.paragraphs, it),
                Control::Shape(s) => assign_shape(s, it),
                _ => {}
            }
        }
    }
}

/// 본문 표(칸 안 표 포함)에 규칙 행 높이를 적어 둔다
pub fn fill_rule_rows(doc: &mut Document) {
    let mut vals = Vec::new();
    for sec in &doc.sections {
        collect_rows(doc, &sec.paragraphs, &mut vals);
        for m in &sec.section_def.master_pages {
            collect_rows(doc, &m.paragraphs, &mut vals);
        }
    }
    let mut it = vals.into_iter();
    for sec in &mut doc.sections {
        assign_rows(&mut sec.paragraphs, &mut it);
        for m in &mut sec.section_def.master_pages {
            assign_rows(&mut m.paragraphs, &mut it);
        }
    }
}

/// 편집한 본문 표 하나의 규칙 값을 다시 잰다. 쪽 나누기를 미룬 동안 그리기가 이 값을 쓴다
pub fn refresh_table(doc: &mut Document, si: usize, pi: usize, ci: usize) {
    let p = &doc.sections[si].paragraphs[pi];
    let Some(Control::Table(t)) = p.controls.get(ci) else { return };
    let rows = row_heights(doc, t);
    let plans = cell_plans(doc, t);
    let rooms = p.rule_split.iter().find(|f| f.0 == ci).and_then(|f| f.5.first()).map(|f| f.rooms);
    let frags = rooms.and_then(|(a, b)| split_table_frags(doc, t, a, b)).map(|x| x.1);
    let p = &mut doc.sections[si].paragraphs[pi];
    if let (Some(d), Some(entry)) = (frags, p.rule_split.iter_mut().find(|f| f.0 == ci)) {
        entry.5 = d;
    }
    if let Some(Control::Table(t)) = p.controls.get_mut(ci) {
        t.rule_rows = rows;
        t.rule_cells = plans;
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

/// 문서 순서로 쪽 항목을 만든다. 글자처럼 취급 표는 글이 있으면 문단이 품고, 글이 없으면 표 항목이다.
fn direct_items(
    sec: &Section,
    page_count: u32,
    tops: &[RuleTop],
    line_pages: &[Vec<u32>],
) -> Vec<Vec<crate::renderer::pagination::PageItem>> {
    use crate::renderer::pagination::PageItem;
    let mut out = vec![Vec::new(); page_count as usize];
    let mut put = |page: u32, it: PageItem| {
        let i = (page.max(1) as usize - 1).min(page_count as usize - 1);
        out[i].push(it);
    };
    let px = |h: i32| crate::renderer::hwpunit_to_px(h, 96.0);
    for (pi, p) in sec.paragraphs.iter().enumerate() {
        let pages = line_pages.get(pi).cloned().unwrap_or_default();
        let first = pages.first().copied().unwrap_or(1);
        let blank = p.text.trim().is_empty();
        let table_only = blank && p.controls.iter().any(|c| matches!(c, Control::Table(_)));
        if table_only {
        } else if pages.first() == pages.last() {
            put(first, PageItem::FullParagraph { para_index: pi });
        } else {
            let mut a = 0;
            while a < pages.len() {
                let mut e = a + 1;
                while e < pages.len() && pages[e] == pages[a] {
                    e += 1;
                }
                put(pages[a], PageItem::PartialParagraph { para_index: pi, start_line: a, end_line: e });
                a = e;
            }
        }
        for (ci, c) in p.controls.iter().enumerate() {
            match c {
                Control::Table(t) => {
                    // 줄 폭의 90% 미만인 표는 문단이 품는다(그리기 쪽 판정과 같다)
                    let seg_w = lines(p).first().map_or(0, |g| g.segment_width);
                    if t.common.treat_as_char && !blank && crate::renderer::height_measurer::is_tac_table_inline_in_para(t, seg_w, p) {
                        continue;
                    }
                    let pg = tops.iter().find(|t| t.0 == pi && t.1 == ci).map_or(first, |t| t.2);
                    if let Some(f) = p.rule_split.iter().find(|f| f.0 == ci) {
                        for (k, fr) in f.5.iter().enumerate() {
                            put(
                                pg + k as u32,
                                PageItem::PartialTable {
                                    para_index: pi,
                                    control_index: ci,
                                    start_row: fr.start_row,
                                    end_row: fr.end_row,
                                    is_continuation: k > 0,
                                    start_cut: fr.start_cut.clone(),
                                    end_cut: fr.end_cut.clone(),
                                    is_block_split: false,
                                    row_cursor_is_nested: false,
                                    end_row_height_override: fr.end_h.map(px),
                                    start_row_height_override: fr.start_h.map(px),
                                },
                            );
                        }
                    } else {
                        put(pg, PageItem::Table { para_index: pi, control_index: ci });
                    }
                }
                Control::Picture(_) | Control::Shape(_) | Control::Equation(_) => put(first, PageItem::Shape { para_index: pi, control_index: ci }),
                _ => {}
            }
        }
    }
    out
}

/// 옛 조판의 항목을 규칙이 정한 쪽으로 옮긴다. 항목(그리기 정보)은 그대로 쓴다
pub fn rebucket_pages(doc: &Document, sec: &Section, result: &mut crate::renderer::pagination::PaginationResult) {
    use crate::renderer::pagination::{FootnoteSource, PageItem};
    let dep = std::env::var("CLAUDE_RDEP").is_ok();
    if result.pages.is_empty()
        || !result.endnotes.is_empty()
        || result.pages.iter().any(|p| p.column_contents.len() != 1 || p.column_contents[0].zone_layout.is_some())
    {
        if dep {
            println!("RDEP\tskip\t{}\t{}\t{}", result.pages.len(), result.endnotes.len(), result.pages.iter().filter(|p| p.column_contents.len() != 1 || p.column_contents[0].zone_layout.is_some()).count());
        }
        return;
    }
    let Some((page_count, _, tops, line_pages)) = simulate_full(doc, sec) else {
        if dep {
            println!("RDEP\tnone\t{}", result.pages.len());
        }
        return;
    };
    if dep {
        println!("RDEP\tok\t{}\t{}\t{}\t{}", page_count, result.wrap_around_paras.len(), result.hidden_empty_paras.len(), result.pre_emitted_host_paras.len());
    }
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
    if std::env::var("CLAUDE_OLD_ITEMS").is_err() {
        let direct = direct_items(sec, page_count, &tops, &line_pages);
        if dep {
            // 옛 조각을 쓰는 표: 쪽 항목에 규칙 조각 아닌 나뉜 표가 있으면 적는다
            for page in &direct {
                for item in page {
                    if let PageItem::PartialTable { para_index, control_index, .. } = item {
                        if !sec.paragraphs[*para_index].rule_split.iter().any(|f| f.0 == *control_index) {
                            println!("RDEP\toldsplit\t{}\t{}", para_index, control_index);
                        }
                    }
                }
            }
        }
        for (i, items) in direct.into_iter().enumerate() {
            // 미주 구분선 같은 그 밖의 항목은 옛 조판 것을 둔다
            let rest: Vec<PageItem> = buckets[i]
                .iter()
                .filter(|x| !matches!(x, PageItem::FullParagraph { .. } | PageItem::PartialParagraph { .. } | PageItem::Table { .. } | PageItem::PartialTable { .. } | PageItem::Shape { .. }))
                .cloned()
                .collect();
            buckets[i] = items;
            buckets[i].extend(rest);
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

