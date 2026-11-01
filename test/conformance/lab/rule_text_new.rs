//! 규칙 조판기: 본문 글 문단의 그리기 트리. 줄 안 위치를 정수 계산으로 정한다.
use super::super::composer::{rule_break, ComposedParagraph};
use super::super::render_tree::*;
use super::super::layout::resolved_to_text_style;
use super::super::style_resolver::ResolvedStyleSet;
use super::super::hwpunit_to_px;
use crate::model::style::Alignment;
use super::{LayoutEngine, LayoutRect, PageLayoutContext};
use crate::model::paragraph::Paragraph;
use crate::renderer::layout::CellContext;

/// 줄 안 글자의 왼쪽 위치(줄 시작 기준 HWPUNIT). 개수 + 1 개. 분배는 마지막 탭 뒤만 받는다
fn line_positions(widths: &[(i64, i64, bool, bool)], avail: i64, align: Alignment, stretch: bool) -> (i64, Vec<i64>) {
    let content = widths.iter().rposition(|w| !w.2).map_or(0, |i| i + 1);
    let tail = widths[..content].iter().rposition(|w| w.3).map_or(0, |i| i + 1);
    let natural: i64 = widths[..content].iter().map(|w| w.0 + w.1).sum();
    let spaces = widths[tail..content].iter().skip(1).filter(|w| w.2).count() as i64;
    let gaps = (content - tail).saturating_sub(1) as i64;
    let (mut per_space, mut per_gap, mut lead) = (0i64, 0i64, 0i64);
    if natural > avail {
        // 압축: 빈칸당 한도 = (가장 좁은 빈칸 + 4) / 5, 넘치는 몫은 글자 사이로
        let need = natural - avail;
        if spaces > 0 {
            let narrow = widths[tail..content].iter().skip(1).filter(|w| w.2).map(|w| w.0 + w.1).min().unwrap_or(0);
            let limit = (narrow + 4) / 5;
            let each = need / spaces;
            per_space = -each.min(limit);
            if each > limit && gaps > 0 {
                per_gap = -((need - limit * spaces) / gaps);
            }
        } else if gaps > 0 {
            per_gap = -(need / gaps);
        }
    } else {
        let extra = avail - natural;
        match align {
            Alignment::Right => lead = extra,
            Alignment::Center => lead = extra / 2,
            Alignment::Justify if stretch => {
                if spaces > 0 {
                    per_space = extra / spaces;
                } else if gaps > 0 {
                    per_gap = extra / gaps;
                }
            }
            Alignment::Distribute | Alignment::Split if gaps > 0 => per_gap = extra / gaps,
            _ => {}
        }
    }
    let mut out = Vec::with_capacity(widths.len() + 1);
    let mut x = 0i64;
    out.push(x);
    for (i, w) in widths.iter().enumerate() {
        x += w.0 + w.1;
        if i >= tail && i + 1 < content {
            x += per_gap;
        }
        if i > tail && i < content && w.2 {
            x += per_space;
        }
        out.push(x.max(*out.last().unwrap_or(&0)));
    }
    (lead, out)
}

impl LayoutEngine {
    /// 글만 있는 문단이면 규칙으로 그리고 다음 y 를 돌려준다. 아니면 None
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn rule_text_lines(
        &self,
        tree: &mut PageLayoutContext,
        col_node: &mut RenderNode,
        para: &Paragraph,
        comp: &ComposedParagraph,
        styles: &ResolvedStyleSet,
        col_area: &LayoutRect,
        y_start: f64,
        start_line: usize,
        end_line: usize,
        section_index: usize,
        para_index: usize,
        cell_ctx: Option<&CellContext>,
    ) -> Option<f64> {
        if !styles.rule_lines() || std::env::var("CLAUDE_OLD_TEXT").is_ok() {
            return None;
        }
        let ps = styles.para_styles.get(comp.para_style_id as usize)?;
        // 테두리나 배경이 보이는 문단은 다음 단계
        let border = (ps.border_fill_id as usize).checked_sub(1).and_then(|i| styles.border_styles.get(i)).is_some_and(|b| {
            b.fill_color.is_some()
                || b.pattern.is_some()
                || b.gradient.is_some()
                || b.image_fill.is_some()
                || b.borders.iter().any(|l| l.line_type != crate::model::style::BorderLineType::None)
        });
        use crate::model::control::Control;
        let plain_controls = para.controls.iter().all(|c| {
            !matches!(c, Control::Footnote(_) | Control::Endnote(_) | Control::AutoNumber(_) | Control::Ruby(_) | Control::CharOverlap(_) | Control::PageNumCtrl(_))
        });
        // 채움 있는 탭은 다음 조각
        let leader = para.text.contains('\t') && ps.tab_stops.iter().any(|t| t.fill_type != 0);
        let simple = plain_controls
            && !leader
            && !border
            && comp.lines.len() == para.line_segs.len().max(para.rule_lines.len())
            && !comp.lines.is_empty()
            && !self.show_control_codes.get()
            && comp.lines.iter().all(|l| l.runs.iter().all(|r| r.char_overlap.is_none() && r.footnote_marker.is_none()));
        if !simple {
            return None;
        }
        let items = rule_break::items(para, styles);
        if items.iter().any(|x| x.object) {
            return None;
        }
        let chars = rule_break::char_items(&items);
        let total_chars = para.text.chars().count();
        if chars.len() != total_chars {
            return None;
        }
        let end_line = end_line.min(comp.lines.len());
        let last_line = comp.lines.len() - 1;
        // 먼저 전부 계산하고 맞지 않으면 건드리지 않는다
        let mut plan = Vec::new();
        for li in start_line..end_line {
            let l = &comp.lines[li];
            let cs = l.char_start;
            let n: usize = l.runs.iter().map(|r| r.text.chars().count()).sum();
            if cs + n > total_chars {
                return None;
            }
            let seg = para.line_segs.get(li).or_else(|| para.rule_lines.get(li));
            let seg_w = seg.map_or(l.segment_width, |g| g.segment_width) as i64;
            let seg_s = seg.map_or(l.column_start, |g| g.column_start) as i64;
            let off = rule_break::line_offset_for(para, ps, styles, seg_w, li);
            let a = rule_break::input(para, ps, styles, seg_w, seg_s);
            let widths = rule_break::line_widths(&chars[cs..cs + n], &a, off);
            let avail = seg_w - off;
            let stretch = li != last_line && !l.has_line_break;
            let (lead, pos) = line_positions(&widths, avail, ps.alignment, stretch);
            let head_x = if li == 0 { off - a.head + lead } else { 0 };
            plan.push((li, off + lead, pos, head_x));
        }
        let px = |hu: i64| hwpunit_to_px(hu as i32, self.dpi);
        // 줄의 띠 시작과 폭은 문단의 줄 기록이 정본이다
        let seg_of = |li: usize| para.line_segs.get(li).or_else(|| para.rule_lines.get(li));
        let mut y = y_start;
        if start_line == 0 {
            y += ps.spacing_before;
        }
        for (li, lead, pos, head_x) in plan {
            let l = &comp.lines[li];
            let h = hwpunit_to_px(l.line_height, self.dpi);
            let base = hwpunit_to_px(l.baseline_distance, self.dpi);
            let strip = seg_of(li).map_or(l.column_start, |g| g.column_start);
            let x0 = col_area.x + hwpunit_to_px(strip, self.dpi) + px(lead);
            let vpos = para.line_segs.get(li).map_or(0, |s| s.vertical_pos);
            let width = hwpunit_to_px(l.segment_width, self.dpi);
            let mut line = RenderNode::new(
                tree.next_id(),
                RenderNodeType::TextLine(TextLineNode::with_para_vpos(h, base, section_index, para_index, li as u32, vpos)),
                BoundingBox::new(x0, y, width, h),
            );
            if li == 0 {
                if let Some(num) = &comp.numbering_text {
                    let style = super::paragraph_layout::numbering_marker_text_style(styles, Some(para), l.runs.first());
                    let hx = col_area.x + hwpunit_to_px(strip, self.dpi) + px(head_x);
                    let node = RenderNode::new(
                        tree.next_id(),
                        RenderNodeType::TextRun(TextRunNode {
                            text: num.clone(),
                            style,
                            char_shape_id: None,
                            para_shape_id: Some(comp.para_style_id),
                            section_index: Some(section_index),
                            para_index: Some(para_index),
                            char_start: None,
                            cell_context: cell_ctx.cloned(),
                            is_para_end: false,
                            is_line_break_end: false,
                            rotation: 0.0,
                            is_vertical: false,
                            char_overlap: None,
                            border_fill_id: 0,
                            baseline: base,
                            field_marker: FieldMarkerType::None,
                            layout_positions: None,
                            display_text: None,
                        }),
                        BoundingBox::new(hx, y, x0 - hx, h),
                    );
                    line.children.push(node);
                }
            }
            let mut k = 0usize;
            let run_count = l.runs.len();
            for (ri, r) in l.runs.iter().enumerate() {
                let n = r.text.chars().count();
                let from = pos[k];
                let rel: Vec<f64> = (0..=n).map(|i| px(pos[k + i] - from)).collect();
                let w = *rel.last().unwrap_or(&0.0);
                let style = resolved_to_text_style(styles, r.char_style_id, r.lang_index);
                let border = styles.char_styles.get(r.char_style_id as usize).map_or(0, |c| c.border_fill_id);
                // 문단 세로 정렬: 줄 기록의 기준선은 맞춤 자리이고 글자 기준선은 글자 크기의 85% 다
                let size = styles.char_styles.get(r.char_style_id as usize).map_or(h, |c| c.font_size);
                let base = match ps.vertical_alignment {
                    1 => size * 0.85,
                    2 => h / 2.0 + size * 0.35,
                    3 => h - size * 0.15,
                    _ => base,
                };
                let node = RenderNode::new(
                    tree.next_id(),
                    RenderNodeType::TextRun(TextRunNode {
                        text: r.text.clone(),
                        style,
                        char_shape_id: Some(r.char_style_id),
                        para_shape_id: Some(comp.para_style_id),
                        section_index: Some(section_index),
                        para_index: Some(para_index),
                        char_start: Some(l.char_start + k),
                        cell_context: cell_ctx.cloned(),
                        is_para_end: li == last_line && ri + 1 == run_count,
                        is_line_break_end: l.has_line_break && ri + 1 == run_count,
                        rotation: 0.0,
                        is_vertical: false,
                        char_overlap: None,
                        border_fill_id: border,
                        baseline: base,
                        field_marker: FieldMarkerType::None,
                        layout_positions: if r.display_text.is_none() { Some(rel) } else { None },
                        display_text: r.display_text.clone(),
                    }),
                    BoundingBox::new(x0 + px(from), y, w, h),
                );
                line.children.push(node);
                k += n;
            }
            col_node.children.push(line);
            y += h + hwpunit_to_px(l.line_spacing, self.dpi);
        }
        if end_line == comp.lines.len() {
            y += ps.spacing_after;
        }
        Some(y)
    }
}
