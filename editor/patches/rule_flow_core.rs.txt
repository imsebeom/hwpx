//! [claude-hwpx rule-flow] 규칙 기반 조판 코어. 문서별 예외를 두지 않는다.
//! 조건에는 HWPX 속성과 측정값만 쓴다. 저장 vertpos, vertsize, 표 sz height 는 읽지 않는다.
//! 규칙과 근거: test/conformance/lab/rule_flow.py, rule_sim.py(한/글 저장값과 대조).
use crate::model::control::Control;
use crate::model::document::Document;
use crate::model::paragraph::Paragraph;
use crate::model::document::Section;
use crate::model::page::ColumnType;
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
/// 단 하나. 쌓는 동안 쪽 번호 자리에는 슬롯 번호를 쓴다. 한 단 구역에서는 슬롯이 곧 쪽이다
#[derive(Clone, Copy)]
struct Slot {
    page: u32,
    col: u16,
    base: i32,
    group: usize,
}

struct Flow {
    /// 슬롯 번호(1부터)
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
    /// 쪽 영역 높이
    page_h: i32,
    /// 지금 단의 판정 한계. 균형을 맞출 때는 시험 높이 + 1 이다
    bh: i32,
    slots: Vec<Slot>,
    /// 슬롯마다 내용 바닥(마지막 줄 뒤 간격 제외)
    bottoms: Vec<i32>,
    cols: u16,
    kind: ColumnType,
    /// 지금 묶음에 단 나눔 문단이 있었는가
    group_col_break: bool,
    /// 지금 쪽에 각주가 있는가
    page_notes: bool,
    /// 쪽과 묶음 바닥마다 균형 시험 높이: ((쪽, base), (시험 높이, 원래 최대))
    balance: BalanceMap,
    /// 통단, 오른쪽 단 각주: 쪽마다 예약한 높이(다시 흘려 맞춘다)
    note_reserve: std::collections::HashMap<u32, i32>,
    /// 지금 쪽에 쌓인 각주 높이
    page_note_h: i32,
    /// 0 단마다, 1 통단, 2 오른쪽 단
    note_mode: u8,
    reserve_dirty: bool,
}

type BalanceMap = std::collections::HashMap<(u32, i32), (i32, i32)>;

impl Flow {
    fn slot(&self) -> Slot {
        self.slots[self.page as usize - 1]
    }

    fn set_limit(&mut self) {
        let s = self.slot();
        let mut lim = self.page_h - s.base;
        if s.col + 1 < self.cols {
            if let Some(&(t, _)) = self.balance.get(&(s.page, s.base)) {
                lim = lim.min(t + 1);
            }
        }
        self.bh = lim;
    }

    /// 넘침: 다음 단, 없으면 새 쪽. 평행은 다음 쪽 같은 단이다
    fn step_slot(&mut self, new_page: bool) {
        let c = self.slot();
        let parallel = matches!(self.kind, ColumnType::Parallel);
        let s = if !new_page && !parallel && c.col + 1 < self.cols {
            Slot { col: c.col + 1, ..c }
        } else {
            Slot { page: c.page + 1, col: if parallel && !new_page { c.col } else { 0 }, base: 0, group: c.group }
        };
        if s.page != c.page {
            self.page_notes = false;
            self.check_reserve(c.page);
            self.page_note_h = 0;
        }
        self.slots.push(s);
        self.bottoms.push(0);
        self.page += 1;
        self.set_limit();
    }

    /// 쪽을 떠날 때 쌓인 각주 높이가 예약과 다르면 다시 흘린다
    fn check_reserve(&mut self, page: u32) {
        if self.note_mode != 0 && self.note_reserve.get(&page).copied().unwrap_or(0) != self.page_note_h {
            self.note_reserve.insert(page, self.page_note_h);
            self.reserve_dirty = true;
        }
    }

    /// 지금 단 판정에 들 각주 높이
    fn reserved_here(&self) -> i32 {
        let s = self.slot();
        let r = self.note_reserve.get(&s.page).copied().unwrap_or(0);
        match self.note_mode {
            1 => r,
            2 if s.col + 1 == self.cols => r,
            _ => 0,
        }
    }

    fn mark(&mut self, bottom: i32) {
        let i = self.page as usize - 1;
        self.bottoms[i] = self.bottoms[i].max(bottom);
    }

    fn enter_next(&mut self, new_page: bool) {
        for &(_, b) in &self.floats {
            let i = self.page as usize - 1;
            self.bottoms[i] = self.bottoms[i].max(b);
        }
        self.step_slot(new_page);
        self.floats.clear();
        self.squares.clear();
        self.note_used = self.reserved_here();
        self.y = 0;
        for (extra, bot, rec) in std::mem::take(&mut self.carried) {
            for _ in 0..extra {
                self.step_slot(false);
            }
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

    fn next_page(&mut self) {
        self.enter_next(false);
    }

    fn new_page(&mut self) {
        self.enter_next(true);
    }

    /// 지금 쪽 지금 묶음의 슬롯 바닥들
    fn group_bottoms(&self) -> Vec<i32> {
        let c = self.slot();
        let mut v: Vec<i32> = self.slots.iter().zip(&self.bottoms).filter(|(s, _)| s.page == c.page && s.base == c.base).map(|(_, b)| *b).collect();
        if let Some(l) = v.last_mut() {
            *l = (*l).max(self.floats.iter().map(|f| f.1).max().unwrap_or(0));
        }
        v
    }

    /// 균형(명세 3.3). 다시 흘려야 하면 true
    fn try_balance(&mut self) -> bool {
        let c = self.slot();
        let used = self.group_bottoms();
        let mx = used.iter().copied().max().unwrap_or(0);
        if let Some(e) = self.balance.get_mut(&(c.page, c.base)) {
            if mx <= e.0 || e.0 >= e.1 {
                return false;
            }
            e.0 = (e.0 + 1000).min(e.1);
            return true;
        }
        if self.cols < 2 || self.page_notes || mx < 1000 {
            return false;
        }
        let avg = used.iter().sum::<i32>() / self.cols as i32;
        if avg <= 0 || avg >= mx {
            return false;
        }
        self.balance.insert((c.page, c.base), (avg, mx));
        true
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
    simulate_full(doc, sec).map(|x| (x.slots.last().map_or(1, |s| s.page), x.pos, x.tops))
}

/// 본문 문단의 각주를 쪽마다 모은다. 표 칸 안 각주는 표 첫 조각 쪽이다
fn collect_notes(sec: &Section, tops: &[RuleTop], line_pages: &[Vec<u32>], page_count: u32) -> Vec<Vec<crate::renderer::pagination::FootnoteRef>> {
    use crate::renderer::pagination::{FootnoteRef, FootnoteSource};
    let mut out = vec![Vec::new(); page_count as usize];
    for (pi, p) in sec.paragraphs.iter().enumerate() {
        let pages = line_pages.get(pi);
        let ctl = control_lines(p);
        for (ci, c) in p.controls.iter().enumerate() {
            let line_page = pages.and_then(|v| v.get(ctl.get(ci).copied().unwrap_or(0)).or(v.first())).copied().unwrap_or(1);
            let idx = |pg: u32| (pg.max(1) as usize - 1).min(page_count as usize - 1);
            match c {
                Control::Footnote(f) => {
                    out[idx(line_page)].push(FootnoteRef { number: f.number, source: FootnoteSource::Body { para_index: pi, control_index: ci }, fragment: None });
                }
                Control::Table(t) => {
                    let pg = tops.iter().find(|x| x.0 == pi && x.1 == ci).map_or(line_page, |x| x.2);
                    for (cell_index, cell) in t.cells.iter().enumerate() {
                        for (cell_para_index, q) in cell.paragraphs.iter().enumerate() {
                            for (cell_control_index, k) in q.controls.iter().enumerate() {
                                if let Control::Footnote(f) = k {
                                    out[idx(pg)].push(FootnoteRef {
                                        number: f.number,
                                        source: FootnoteSource::TableCell { para_index: pi, table_control_index: ci, cell_index, cell_para_index, cell_control_index },
                                        fragment: None,
                                    });
                                }
                            }
                        }
                    }
                }
                Control::Shape(s) => {
                    if let Some(tb) = s.drawing().and_then(|d| d.text_box.as_ref()) {
                        for (tb_para_index, q) in tb.paragraphs.iter().enumerate() {
                            for (tb_control_index, k) in q.controls.iter().enumerate() {
                                if let Control::Footnote(f) = k {
                                    out[idx(line_page)].push(FootnoteRef {
                                        number: f.number,
                                        source: FootnoteSource::ShapeTextBox { para_index: pi, shape_control_index: ci, tb_para_index, tb_control_index },
                                        fragment: None,
                                    });
                                }
                            }
                        }
                    }
                }
                _ => {}
            }
        }
    }
    out
}

/// 나뉜 표의 조각 수. 나뉘지 않으면 1
pub fn table_fragment_count(p: &Paragraph, ci: usize) -> usize {
    p.rule_split.iter().find(|f| f.0 == ci).map_or(1, |f| f.5.len().max(1))
}

/// 구역의 쪽 결과를 규칙으로 만든다. 코어가 받지 않는 구역은 None
pub fn rule_pages(doc: &Document, sec: &Section, section_index: usize, layout: &crate::renderer::page_layout::PageLayoutInfo) -> Option<crate::renderer::pagination::PaginationResult> {
    use crate::renderer::pagination::{ColumnContent, EndnoteParaSource, EndnoteRef, PageContent, PageItem, PaginationResult};
    let Some(sim) = simulate_full(doc, sec) else {
        if std::env::var("CLAUDE_RDEP").is_ok() {
            println!("RDEP\tskip\t{}", section_index);
        }
        return None;
    };
    let slot_count = sim.slots.len() as u32;
    let page_count = sim.slots.last().map_or(1, |s| s.page);
    if std::env::var("CLAUDE_RDEP").is_ok() {
        println!("RDEP\tok\t{}", page_count);
    }
    let mut items = direct_items(sec, slot_count, &sim.tops, &sim.line_pages);
    // 미주 문단은 본문 뒤 가상 문단이다
    let shape = &sec.section_def.endnote_shape;
    let px = |h: i32| crate::renderer::hwpunit_to_px(h, 96.0);
    let mut endnote_paragraphs = Vec::new();
    let mut endnote_rule_pos = Vec::new();
    let mut endnote_para_sources = Vec::new();
    let mut endnotes = Vec::new();
    let mut sep_iter = sim.separators.iter().peekable();
    for rn in &sim.notes {
        let idx = sec.paragraphs.len() + endnote_paragraphs.len();
        let mut q = rn.note.paragraphs[rn.note_para].clone();
        if rn.note_para == 0 {
            crate::renderer::typeset::prepend_endnote_marker_text(&mut q, &rn.note);
            endnotes.push(EndnoteRef { number: rn.note.number, section_index: rn.section, para_index: rn.para, control_index: rn.control });
        }
        let spacing = doc.doc_info.para_shapes.get(q.para_shape_id as usize).map_or(0, |s| s.spacing_before / 2);
        let n = lines(&q).len();
        let mut acc = 0;
        for i in 0..q.line_segs.len() {
            q.line_segs[i].vertical_pos = acc;
            acc += line_height(doc, &q, i).unwrap_or(0) + line_gap(doc, &q, i);
        }
        endnote_rule_pos.push(rn.pieces.first().map(|a| (a.0, a.1 - spacing)));
        for &(slot, _, a, b) in &rn.pieces {
            let i = (slot.max(1) as usize - 1).min(items.len() - 1);
            if let Some(&&(sp, y)) = sep_iter.peek() {
                if sp == slot && rn.note_para == 0 && a == 0 {
                    items[i].push(PageItem::EndnoteSeparator {
                        separator_length: shape.separator_length,
                        margin_above: shape.separator_above_margin_hu(),
                        margin_below: shape.separator_below_margin_hu(),
                        line_type: shape.separator_line_type,
                        line_width: shape.separator_line_width,
                        color: shape.separator_color,
                        rule_y: Some(y),
                    });
                    sep_iter.next();
                }
            }
            items[i].push(if a == 0 && b == n {
                PageItem::FullParagraph { para_index: idx }
            } else {
                PageItem::PartialParagraph { para_index: idx, start_line: a, end_line: b }
            });
        }
        endnote_paragraphs.push(q);
        endnote_para_sources.push(EndnoteParaSource { section_index: rn.section, para_index: rn.para, control_index: rn.control, note_para_index: rn.note_para });
    }
    let slot_notes = collect_notes(sec, &sim.tops, &sim.line_pages, slot_count);
    let multi = sim.groups.len() > 1 || sim.groups[0].as_ref().is_some_and(|d| d.column_count > 1);
    let group_layout: Vec<_> = sim
        .groups
        .iter()
        .map(|d| {
            d.as_ref().map(|d| {
                let mut l = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&sec.section_def.page_def, d, 96.0);
                l.rule_col = Some((0, 0));
                l
            })
        })
        .collect();
    let mut pages: Vec<PageContent> = Vec::with_capacity(page_count as usize);
    for pn in 1..=page_count {
        let mut column_contents = Vec::new();
        let mut footnotes = Vec::new();
        let mut note_slots: Vec<(usize, usize)> = Vec::new();
        for (si, s) in sim.slots.iter().enumerate() {
            if s.page != pn {
                continue;
            }
            footnotes.extend(slot_notes[si].iter().cloned());
            if multi && !slot_notes[si].is_empty() {
                note_slots.push((si, slot_notes[si].len()));
            }
            let it = std::mem::take(&mut items[si]);
            if it.is_empty() {
                continue;
            }
            let zone_layout = if multi {
                let mut l = group_layout[s.group].clone().unwrap_or_else(|| {
                    let mut l = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&sec.section_def.page_def, &Default::default(), 96.0);
                    l.rule_col = Some((0, 0));
                    l
                });
                l.rule_col = Some((si as u32 - (pn - 1), s.base));
                Some(l)
            } else {
                None
            };
            column_contents.push(ColumnContent {
                column_index: s.col,
                start_height: 0.0,
                endnote_flow: false,
                items: it,
                zone_layout,
                zone_y_offset: px(s.base),
                wrap_around_paras: Vec::new(),
                used_height: 0.0,
                wrap_anchors: std::collections::HashMap::new(),
                overlay_continuations: Vec::new(),
                overlay_cuts: Vec::new(),
            });
        }
        if column_contents.is_empty() {
            column_contents.push(ColumnContent {
                column_index: 0,
                start_height: 0.0,
                endnote_flow: false,
                items: Vec::new(),
                zone_layout: None,
                zone_y_offset: 0.0,
                wrap_around_paras: Vec::new(),
                used_height: 0.0,
                wrap_anchors: std::collections::HashMap::new(),
                overlay_continuations: Vec::new(),
                overlay_cuts: Vec::new(),
            });
        }
        pages.push(PageContent {
            page_index: pn - 1,
            page_number: 0,
            page_number_restarted: false,
            section_index,
            layout: {
                let mut l = layout.clone();
                l.rule_note_slots = note_slots;
                l
            },
            column_contents,
            active_header: None,
            active_footer: None,
            page_number_pos: None,
            page_hide: None,
            footnotes,
            active_master_page: None,
            extra_master_pages: Vec::new(),
            ladder_band_tables: Vec::new(),
        });
    }
    let (hf, pos, numbers, hides) = crate::renderer::typeset::TypesetEngine::collect_header_footer_controls(&sec.paragraphs, section_index);
    crate::renderer::typeset::TypesetEngine::finalize_pages(&mut pages, &hf, &pos, &numbers, &hides, section_index);
    // 맞쪽 제본은 쪽 번호에 따라 왼쪽 여백이 바뀐다. 단 영역을 그 쪽 번호로 다시 낸다
    let mode = fs_mode(sec);
    for pg in &mut pages {
        let pn = sim.slots.iter().position(|s| s.page == pg.page_index + 1);
        let _ = pn;
        let number = pg.page_number;
        for cc in &mut pg.column_contents {
            if let Some(z) = cc.zone_layout.as_mut() {
                let keep = z.rule_col;
                let group = sim.slots.iter().enumerate().find(|(i, s)| s.page == pg.page_index + 1 && s.col == cc.column_index && keep.is_some_and(|k| *i as u32 - pg.page_index == k.0)).map(|(_, s)| s.group);
                if let Some(d) = group.and_then(|g| sim.groups[g].as_ref()) {
                    *z = crate::renderer::page_layout::PageLayoutInfo::from_page_def_for_page(&sec.section_def.page_def, d, 96.0, number);
                    z.rule_col = keep;
                }
            }
        }
        // 각주 영역: 단마다, 통단이면 쪽 전체, 오른쪽 단이면 마지막 단
        let slots = std::mem::take(&mut pg.layout.rule_note_slots);
        let total: usize = slots.iter().map(|x| x.1).sum();
        let area_of = |si: usize| -> Option<(f64, f64)> {
            let s = sim.slots[si];
            let d = sim.groups[s.group].as_ref()?;
            let l = crate::renderer::page_layout::PageLayoutInfo::from_page_def_for_page(&sec.section_def.page_def, d, 96.0, number);
            l.column_areas.get(s.col as usize).map(|a| (a.x, a.width))
        };
        let mut cols = Vec::new();
        match mode {
            1 => {}
            2 => {
                if let Some(&(si, _)) = slots.first() {
                    let s = sim.slots[si];
                    let d = sim.groups[s.group].as_ref();
                    if let Some(d) = d {
                        let l = crate::renderer::page_layout::PageLayoutInfo::from_page_def_for_page(&sec.section_def.page_def, d, 96.0, number);
                        if let Some(a) = l.column_areas.last() {
                            cols.push((total, a.x, a.width));
                        }
                    }
                }
            }
            _ => {
                for &(si, n) in &slots {
                    if let Some((x, w)) = area_of(si) {
                        cols.push((n, x, w));
                    }
                }
            }
        }
        pg.layout.rule_note_cols = cols;
    }
    Some(PaginationResult {
        pages,
        wrap_around_paras: Vec::new(),
        hidden_empty_paras: sim.hidden,
        pre_emitted_host_paras: std::collections::HashSet::new(),
        pre_emitted_host_heights: std::collections::HashMap::new(),
        endnotes,
        endnote_paragraphs,
        endnote_rule_pos,
        endnote_para_sources,
        endnote_between_notes_hu: shape.between_notes_margin_hu() as i32,
        endnote_separator_above_hu: shape.separator_above_margin_hu() as i32,
        endnote_separator_below_hu: shape.separator_below_margin_hu() as i32,
    })
}

/// 각주 놓는 방식: 0 단마다, 1 통단, 2 오른쪽 단
fn fs_mode(sec: &Section) -> u8 {
    use crate::model::footnote::FootnotePlacement as P;
    match sec.section_def.footnote_shape.placement {
        P::BelowText => 1,
        P::RightColumn => 2,
        P::EachColumn => 0,
    }
}

/// 줄을 놓이는 단 폭으로 다시 나눈다. 줄을 새로 나누는 문단만, 단 폭이 줄마다 달라질 때만 바뀐다
pub fn fit_lines_to_columns(doc: &mut Document, si: usize, styles: &crate::renderer::style_resolver::ResolvedStyleSet) {
    let limit = doc.sections[si].paragraphs.len() * 4 + 8;
    for _ in 0..limit {
        let Some(sim) = simulate_full(doc, &doc.sections[si]) else { return };
        let pd = doc.sections[si].section_def.page_def.clone();
        let hu = |slot: u32| -> Option<i64> {
            let s = sim.slots.get(slot as usize - 1)?;
            let d = sim.groups[s.group].as_ref()?;
            let l = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&pd, d, 96.0);
            l.column_areas.get(s.col as usize).map(|a| (a.width * 75.0).round() as i64)
        };
        let mut changed = false;
        for (pi, pages) in sim.line_pages.iter().enumerate() {
            let p = &doc.sections[si].paragraphs[pi];
            if p.line_segs_saved || pages.is_empty() {
                continue;
            }
            let Some(ps) = styles.para_styles.get(p.para_shape_id as usize) else { continue };
            let inset = ((ps.margin_left + ps.margin_right) * 75.0).round() as i64;
            let want: Vec<i64> = pages.iter().filter_map(|&sl| hu(sl).map(|w| w - inset)).collect();
            let same = want.len() == pages.len() && p.line_segs.iter().zip(&want).all(|(g, w)| g.segment_width as i64 == *w);
            if same {
                continue;
            }
            let start = (ps.margin_left * 75.0).round() as i32;
            let first = want.first().copied().unwrap_or(0) as i32;
            let q = &mut doc.sections[si].paragraphs[pi];
            if crate::renderer::composer::rule_break::rule_reflow_lines(q, first, start, &want, styles) {
                q.rule_lines = q.line_segs.clone();
                changed = true;
                // 앞 문단이 정해져야 뒤 문단이 놓일 단이 정해진다
                break;
            }
        }
        if !changed {
            return;
        }
    }
}

/// 쌓은 결과. 쪽 자리는 모두 슬롯 번호다
struct SimOut {
    pos: Vec<(u32, i32)>,
    tops: Vec<RuleTop>,
    line_pages: Vec<Vec<u32>>,
    hidden: std::collections::HashSet<usize>,
    slots: Vec<Slot>,
    /// 묶음마다 단 정의. 없으면 기본 한 단
    groups: Vec<Option<crate::model::page::ColumnDef>>,
    notes: Vec<RuleNote>,
    separators: Vec<(u32, i32)>,
}

/// 놓인 미주 문단
struct RuleNote {
    section: usize,
    para: usize,
    control: usize,
    note_para: usize,
    note: crate::model::footnote::Endnote,
    /// (슬롯, 위치, 시작 줄, 끝 줄)
    pieces: Vec<(u32, i32, usize, usize)>,
}

fn simulate_full(doc: &Document, sec: &Section) -> Option<SimOut> {
    let mut balance = BalanceMap::new();
    let mut reserve = std::collections::HashMap::new();
    let mut last = None;
    // 각주 예약은 줄 수가 바뀌면 달라지므로 횟수를 둔다. 끝까지 안 맞으면 마지막 결과를 쓴다
    for _ in 0..64 {
        match flow_run(doc, sec, &mut balance, &mut reserve)? {
            (Some(out), false) => return Some(out),
            (Some(out), true) => last = Some(out),
            (None, _) => {}
        }
    }
    last
}

fn group_of(d: Option<&crate::model::page::ColumnDef>) -> (u16, ColumnType) {
    d.map_or((1, ColumnType::Normal), |d| (d.column_count.max(1), d.column_type))
}

/// 본문 안 미주를 문서 순서로. 칸과 글상자 안 미주는 바깥 컨트롤 자리로 적는다
fn endnotes_in<'a>(ps: &'a [Paragraph], host: Option<(usize, usize)>, out: &mut Vec<(usize, usize, &'a crate::model::footnote::Endnote)>) {
    for (pi, p) in ps.iter().enumerate() {
        for (ci, c) in p.controls.iter().enumerate() {
            let at = host.unwrap_or((pi, ci));
            match c {
                Control::Endnote(n) => out.push((at.0, at.1, n)),
                Control::Table(t) => {
                    for k in &t.cells {
                        endnotes_in(&k.paragraphs, Some(at), out);
                    }
                }
                Control::Shape(s) => {
                    if let Some(tb) = s.drawing().and_then(|d| d.text_box.as_ref()) {
                        endnotes_in(&tb.paragraphs, Some(at), out);
                    }
                }
                _ => {}
            }
        }
    }
}

/// 이 구역 끝에 놓을 미주(명세 E2). 문서 끝 미주는 마지막 구역에 모은다
fn pending_endnotes<'a>(doc: &'a Document, si: usize) -> Vec<(usize, usize, usize, &'a crate::model::footnote::Endnote)> {
    use crate::model::footnote::FootnotePlacement;
    let doc_end = |s: &Section| matches!(s.section_def.endnote_shape.placement, FootnotePlacement::EachColumn);
    let last = si + 1 == doc.sections.len();
    let mut out = Vec::new();
    for (sj, s) in doc.sections.iter().enumerate() {
        if sj == si && (last || !doc_end(s)) || (last && sj < si && doc_end(s)) {
            let mut v = Vec::new();
            endnotes_in(&s.paragraphs, None, &mut v);
            out.extend(v.into_iter().map(|(a, b, n)| (sj, a, b, n)));
        }
    }
    out
}

/// 쌓는다. 균형 때문에 다시 흘려야 하면 Some(None)
fn flow_run(doc: &Document, sec: &Section, balance: &mut BalanceMap, reserve: &mut std::collections::HashMap<u32, i32>) -> Option<(Option<SimOut>, bool)> {
    let pd = &sec.section_def.page_def;
    let paper_h = if pd.landscape { pd.width } else { pd.height } as i32;
    // 제본: 위아래 제본은 높이에서, 그 밖은 폭에서 뺀다(명세 S3, 사본 g2, g5)
    let top_bind = matches!(pd.binding, crate::model::page::BindingMethod::TopFlip);
    let page_h = paper_h - (pd.margin_top + pd.margin_bottom + pd.margin_header + pd.margin_footer) as i32 - if top_bind { pd.margin_gutter as i32 } else { 0 };
    let width = if pd.landscape { pd.height } else { pd.width } as i32;
    let margin_x = (pd.margin_left + if top_bind { 0 } else { pd.margin_gutter }) as i32;
    let col_w = width - margin_x - pd.margin_right as i32;
    let margin_top = (pd.margin_top + pd.margin_header) as i32;
    let fs = &sec.section_def.footnote_shape;
    // HWPX 파서: aboveLine = separator_margin_top, belowLine = note_spacing, betweenNotes = raw_unknown
    let note_first = fs.separator_margin_top as i32 + fs.note_spacing as i32;
    let note_gap = fs.raw_unknown as i32;
    let first_def = sec.paragraphs.first().and_then(|p| {
        p.controls.iter().find_map(|c| if let Control::ColumnDef(d) = c { Some(d.clone()) } else { None })
    });
    let (cols, kind) = group_of(first_def.as_ref());
    let mut groups = vec![first_def];
    let mut f = Flow {
        page: 1,
        y: 0,
        note_used: 0,
        floats: Vec::new(),
        carried: Vec::new(),
        tops: Vec::new(),
        squares: Vec::new(),
        col_w,
        page_h,
        bh: page_h,
        slots: vec![Slot { page: 1, col: 0, base: 0, group: 0 }],
        bottoms: vec![0],
        cols,
        kind,
        group_col_break: false,
        page_notes: false,
        balance: std::mem::take(balance),
        note_reserve: std::mem::take(reserve),
        page_note_h: 0,
        note_mode: 0,
        reserve_dirty: false,
    };
    if cols > 1 {
        use crate::model::footnote::FootnotePlacement as P;
        f.note_mode = match fs.placement {
            P::BelowText => 1,
            P::RightColumn => 2,
            P::EachColumn => 0,
        };
    }
    f.note_used = f.reserved_here();
    f.set_limit();
    let mut after_split = false;
    let mut hidden: std::collections::HashMap<u32, u32> = std::collections::HashMap::new();
    let mut hidden_paras = std::collections::HashSet::new();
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
        let page_break = matches!(p.column_type, ColumnBreakType::Page) || attr & (1 << 19) != 0;
        // 쪽을 넘겨 나뉜 표 바로 다음 문단의 단 나누기는 쓰지 않는다
        let col_break = matches!(p.column_type, ColumnBreakType::Column) && !after_split;
        after_split = false;
        let new_def = if pi > 0 {
            p.controls.iter().find_map(|c| if let Control::ColumnDef(d) = c { Some(d) } else { None })
        } else {
            None
        };
        // 묶음이 끝나면 균형을 맞춘다(명세 3.2 ~ 3.4)
        if pi > 0 && (page_break || new_def.is_some()) {
            let wants = matches!(f.kind, ColumnType::Distribute) || (new_def.is_some() && matches!(f.kind, ColumnType::Normal) && !f.group_col_break);
            if wants && f.try_balance() {
                *balance = f.balance;
                *reserve = f.note_reserve;
                return Some((None, true));
            }
        }
        if let Some(d) = new_def {
            let mx = f.group_bottoms().into_iter().max().unwrap_or(0);
            let base = f.slot().base;
            let next_base = if mx > 0 { base + mx + sec.section_def.column_spacing as i32 } else { base };
            let new_page = !page_break && (f.page_notes || !f.carried.is_empty() || next_base >= f.page_h);
            groups.push(Some(d.clone()));
            let (c, k) = group_of(Some(d));
            if new_page {
                f.new_page();
            } else {
                let cur = f.slot();
                // 같은 쪽에서 새 단 정의로 이어 간다. 쌓인 내용이 없으면 그 슬롯을 그대로 쓴다
                if mx > 0 {
                    f.slots.push(Slot { page: cur.page, col: 0, base: next_base, group: groups.len() - 1 });
                    f.bottoms.push(0);
                    f.page += 1;
                } else {
                    let i = f.page as usize - 1;
                    f.slots[i].group = groups.len() - 1;
                }
                f.floats.clear();
                f.squares.clear();
                f.note_used = 0;
                f.y = 0;
            }
            let i = f.page as usize - 1;
            f.slots[i].group = groups.len() - 1;
            f.cols = c;
            f.kind = k;
            f.group_col_break = false;
            f.set_limit();
        }
        if pi > 0 && (page_break || col_break) && (f.y > 0 || !f.floats.is_empty()) {
            if col_break {
                f.group_col_break = true;
            }
            if page_break || !(matches!(f.kind, ColumnType::Parallel) && f.slot().col + 1 < f.cols) {
                f.enter_next(page_break);
            } else {
                // 평행의 단 나눔은 같은 쪽 다음 단이다
                let c = f.slot();
                f.slots.push(Slot { col: c.col + 1, ..c });
                f.bottoms.push(0);
                f.page += 1;
                f.set_limit();
                f.floats.clear();
                f.squares.clear();
                f.note_used = 0;
                f.y = 0;
            }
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
            if cur + heights[i] + f.note_used >= f.bh {
                break;
            }
            fit += 1;
            cur += heights[i] + line_gap(doc, p, i);
        }
        let at_top = f.y == 0 && f.floats.is_empty();
        // 빈 줄 감추기: 안 들어가는 완전히 빈 문단은 쪽마다 둘까지 높이 0 으로 그 쪽에 남는다
        if sec.section_def.hide_empty_line && fit == 0 && !at_top && strict_empty(p) && hidden.get(&f.page).copied().unwrap_or(0) < 2 {
            *hidden.entry(f.page).or_insert(0) += 1;
            hidden_paras.insert(pi);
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
                    if c2 + pq + line_height(doc, q, 0)? + f.note_used >= f.bh {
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
                    let area = if is_paper { paper_h } else { f.bh };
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
                if f.carried.is_empty() && tables_here >= 2 && tb[i][0] != ci && top + a + h + b >= f.bh {
                    f.carried.push((0, a + h + b, Some((pi, ci, a + top_cap))));
                    own_carried = true;
                    continue;
                }
                if !f.carried.is_empty() {
                    // 앞 개체가 다음 쪽으로 넘어갔으면 이 표도 그 아래부터 놓인다
                    let ch: i32 = f.carried.iter().map(|x| x.1).sum();
                    let fr = if can_split { split_table(doc, t, f.bh - 1 - ch - a - b, f.bh - 1 - a - b + top_cap) } else { None };
                    let (extra, last) = fr.as_ref().map_or((0, h), |x| (x.len() as u32 - 1, x[x.len() - 1]));
                    f.carried.push((extra, a + last + b, Some((pi, ci, a + top_cap))));
                    own_carried = true;
                    continue;
                }
                let fr = if can_split { split_table(doc, t, f.bh - 1 - top - a - b, f.bh - 1 - a - b + top_cap) } else { None };
                match fr {
                    None if top + a + h + b >= f.bh && top > 0 => {
                        if cm.flow_with_text {
                            // 나눌 수 없는 표가 안 들어가면 다음 쪽 맨 위로 간다
                            f.carried.push((0, a + h + b, Some((pi, ci, a + top_cap))));
                            own_carried = true;
                        } else {
                            // 본문과 함께 움직이지 않는 표는 쪽 안으로 올라온다
                            let t2 = (f.bh - (a + h + b)).max(0);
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
                        if let Some((_, d)) = split_table_frags(doc, t, f.bh - 1 - top - a - b, f.bh - 1 - a - b + top_cap) {
                            SPLITS.with(|v| v.borrow_mut().push((pi, ci, f.page - 1, a, b, x[x.len() - 1], d)));
                        }
                        // 앞서 넘어온 개체가 있으면 그 아래에 놓는다
                        for _ in 0..x.len() - 2 {
                            f.step_slot(false);
                        }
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
            if cur + heights[i] + f.note_used >= f.bh && (i > 0 || cur > 0) {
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
            if !notes[i].is_empty() {
                f.page_notes = true;
            }
            if f.note_mode == 0 {
                f.note_used = cost(f.note_used, &notes[i]);
            } else {
                f.page_note_h = cost(f.page_note_h, &notes[i]);
            }
            f.mark(cur + heights[i]);
            f.y = cur + heights[i] + line_gap(doc, p, i);
            cur = f.y;
        }
        line_pages.push(this_lines);
        if whole_moved {
            continue;
        }
        f.y += next;
    }
    if matches!(f.kind, ColumnType::Distribute) && f.try_balance() {
        *balance = f.balance;
        *reserve = f.note_reserve;
        return Some((None, true));
    }
    // 미주(명세 2절): 구역 끝에 몰아서 놓는다
    let si = doc.sections.iter().position(|s| std::ptr::eq(s, sec)).unwrap_or(0);
    let pending = pending_endnotes(doc, si);
    let mut placed = Vec::new();
    let mut separators = Vec::new();
    if !pending.is_empty() {
        for b in f.group_bottoms() {
            let _ = b;
        }
        let top_float = f.floats.iter().map(|v| v.1).max().unwrap_or(0);
        f.mark(top_float);
        // 쪽에 각주가 있거나 묶음이 둘 이상이면 다음 쪽 첫 단으로 넘어간다
        if f.page_notes || f.slot().base > 0 {
            f.new_page();
        }
        let shape = &sec.section_def.endnote_shape;
        let above = shape.separator_above_margin_hu() as i32;
        let below = shape.separator_below_margin_hu() as i32;
        let between = shape.between_notes_margin_hu() as i32;
        let mut in_col = false;
        let mut last_bottom = f.bottoms[f.page as usize - 1];
        for (sj, pi, ci, note) in pending {
            let mut y = 0;
            for (k, q) in note.paragraphs.iter().enumerate() {
                let (prev, next) = para_spacing(doc, q);
                let n = lines(q).len();
                if n == 0 {
                    return None;
                }
                let mut pieces: Vec<(u32, i32, usize, usize)> = Vec::new();
                for i in 0..n {
                    let h = line_height(doc, q, i)?;
                    let mut top;
                    let mut sep = None;
                    if i == 0 && k == 0 {
                        let col_bottom = f.bottoms[f.page as usize - 1];
                        if in_col {
                            top = last_bottom + between;
                        } else if col_bottom > 0 {
                            top = col_bottom + above + below;
                            sep = Some(col_bottom);
                        } else {
                            top = 0;
                        }
                    } else if i == 0 {
                        top = y + prev;
                    } else {
                        top = y;
                    }
                    if top + h >= f.bh && (top > 0 || i > 0) {
                        f.next_page();
                        top = 0;
                        in_col = false;
                        sep = None;
                    }
                    if let Some(b) = sep {
                        separators.push((f.page, b));
                    }
                    match pieces.last_mut() {
                        Some(a) if a.0 == f.page => a.3 = i + 1,
                        _ => pieces.push((f.page, top, i, i + 1)),
                    }
                    in_col = true;
                    last_bottom = top + h;
                    f.mark(last_bottom);
                    y = top + h + line_gap(doc, q, i);
                }
                y += next;
                placed.push(RuleNote { section: sj, para: pi, control: ci, note_para: k, note: note.clone(), pieces });
            }
        }
    }
    let last_page = f.slot().page;
    f.check_reserve(last_page);
    let again = f.reserve_dirty;
    let tops = std::mem::take(&mut f.tops);
    *balance = std::mem::take(&mut f.balance);
    *reserve = std::mem::take(&mut f.note_reserve);
    Some((Some(SimOut { pos: out, tops, line_pages, hidden: hidden_paras, slots: f.slots, groups, notes: placed, separators }), again))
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
    let mut out: Vec<Vec<PageItem>> = vec![Vec::new(); page_count as usize];
    fn put(out: &mut [Vec<PageItem>], page: u32, it: PageItem) {
        let last = out.len() - 1;
        out[(page.max(1) as usize - 1).min(last)].push(it);
    }
    let px = |h: i32| crate::renderer::hwpunit_to_px(h, 96.0);
    for (pi, p) in sec.paragraphs.iter().enumerate() {
        let pages = line_pages.get(pi).cloned().unwrap_or_default();
        let first = pages.first().copied().unwrap_or(1);
        let blank = p.text.trim().is_empty();
        let table_only = blank && p.controls.iter().any(|c| matches!(c, Control::Table(_)));
        if table_only {
        } else if pages.first() == pages.last() {
            put(&mut out, first, PageItem::FullParagraph { para_index: pi });
        } else {
            let mut a = 0;
            while a < pages.len() {
                let mut e = a + 1;
                while e < pages.len() && pages[e] == pages[a] {
                    e += 1;
                }
                put(&mut out, pages[a], PageItem::PartialParagraph { para_index: pi, start_line: a, end_line: e });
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
                            let host = |it: &PageItem| matches!(it, PageItem::FullParagraph { para_index } | PageItem::PartialParagraph { para_index, .. } if *para_index == pi);
                            let slot_i = ((pg + k as u32).max(1) as usize - 1).min(page_count as usize - 1);
                            let before = if k > 0 { out[slot_i].iter().position(host) } else { None };
                            let mut put_at = |it: PageItem| match before {
                                Some(a) => out[slot_i].insert(a, it),
                                None => out[slot_i].push(it),
                            };
                            put_at(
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
                        put(&mut out, pg, PageItem::Table { para_index: pi, control_index: ci });
                    }
                }
                Control::Picture(_) | Control::Shape(_) | Control::Equation(_) => put(&mut out, first, PageItem::Shape { para_index: pi, control_index: ci }),
                _ => {}
            }
        }
    }
    out
}


