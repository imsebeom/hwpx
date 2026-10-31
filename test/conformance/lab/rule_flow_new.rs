//! [claude-hwpx rule-flow] 규칙 기반 조판 코어. 문서별 예외를 두지 않는다.
//! 조건에는 HWPX 속성과 측정값만 쓴다. 저장 vertpos, vertsize, 표 sz height 는 읽지 않는다.
//! 규칙과 근거: test/conformance/lab/rule_flow.py, rule_sim.py(한/글 저장값과 대조).
use crate::model::control::Control;
use crate::model::document::Document;
use crate::model::paragraph::Paragraph;
use crate::model::shape::{CaptionDirection, CommonObjAttr, TextWrap, VertRelTo};
use crate::model::table::{Cell, Table};

/// 문단 위아래 간격(HWPUNIT)
fn para_spacing(doc: &Document, p: &Paragraph) -> (i32, i32) {
    doc.doc_info
        .para_shapes
        .get(p.para_shape_id as usize)
        // 모델은 문단 간격을 2배로 저장한다
        .map(|s| (s.spacing_before / 2, s.spacing_after / 2))
        .unwrap_or((0, 0))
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
    if !tacs.is_empty() && i < tacs.len() && p.line_segs.len() == tacs.len() {
        let t = tacs[i];
        return Some(
            table_height(doc, t)?
                + t.outer_margin_top as i32
                + t.outer_margin_bottom as i32
                + caption_extra(doc, t),
        );
    }
    Some(p.line_segs[i].text_height)
}

/// 문단을 위에서부터 쌓아 내용 바닥을 낸다. 마지막 줄 뒤 간격은 넣지 않는다. 줄 배치가 없으면 None
pub fn stack(doc: &Document, paras: &[Paragraph]) -> Option<i32> {
    let mut y = 0i32;
    let mut bottom = 0i32;
    let mut floats: Vec<(i32, i32)> = Vec::new();
    for p in paras {
        let (prev, next) = para_spacing(doc, p);
        if p.line_segs.is_empty() {
            return None;
        }
        let anchor = y;
        let empty_anchor = !has_text(p);
        for c in &p.controls {
            let Some(cm) = object_common(c) else { continue };
            if cm.treat_as_char
                || !matches!(cm.vert_rel_to, VertRelTo::Para)
                || !matches!(cm.text_wrap, TextWrap::TopAndBottom)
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
            floats.sort();
            for &(fa, fb) in &floats {
                if top < fb && top + a + h + b > fa {
                    top = fb;
                }
            }
            floats.push((top, top + a + h + b));
            bottom = bottom.max(top + a + h + b);
        }
        floats.sort();
        for i in 0..p.line_segs.len() {
            let h = line_height(doc, p, i)?;
            let mut top = if i == 0 { y + prev } else { y };
            // 칸 안 빈 문단의 첫 줄은 개체에 비키지 않는다(저장 sz 대조로 확인)
            if !(i == 0 && empty_anchor && !floats.is_empty()) {
                for &(fa, fb) in &floats {
                    if top < fb && top + h > fa {
                        top = fb;
                    }
                }
            }
            bottom = bottom.max(top + h);
            y = top + h + p.line_segs[i].line_spacing;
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

/// 표 높이: 행을 위에서부터 확정한다. 병합 칸의 모자란 몫은 그 칸이 끝나는 행에 붙는다
pub fn table_height(doc: &Document, t: &Table) -> Option<i32> {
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
