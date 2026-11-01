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
    /// 각주, 미주 번호: (글, 폭 px, 본문 글자 모양, 번호)
    fn rule_note_marker(&self, para: &Paragraph, comp: &ComposedParagraph, ctrl: usize, styles: &ResolvedStyleSet, l: &crate::renderer::composer::ComposedLine) -> Option<(String, f64, crate::renderer::TextStyle, u16)> {
        let &(_, number, _) = comp.footnote_positions.iter().find(|p| p.2 == ctrl)?;
        let text = super::paragraph_layout::note_marker_text_from_control(para.controls.get(ctrl), number);
        let cs = l.runs.first().map_or(0, |r| r.char_style_id);
        let base_ts = resolved_to_text_style(styles, cs, 0);
        let sup_ts = crate::renderer::TextStyle { font_size: base_ts.font_size * 0.76, font_family: base_ts.font_family.clone(), ..Default::default() };
        let w = super::text_measurement::estimate_text_width(&text, &sup_ts);
        Some((text, w, base_ts, number))
    }

    /// 글자처럼 취급 개체 하나를 줄 안 자리에 놓는다. 개체 바닥은 기준선이다
    #[allow(clippy::too_many_arguments)]
    fn rule_inline_object(
        &self,
        tree: &mut PageLayoutContext,
        col_node: &mut RenderNode,
        line: &mut RenderNode,
        para: &Paragraph,
        ci: usize,
        x: f64,
        y: f64,
        line_h: f64,
        base: f64,
        w: f64,
        col_area: &LayoutRect,
        styles: &ResolvedStyleSet,
        section_index: usize,
        para_index: usize,
        cell_ctx: Option<&CellContext>,
        bin_data_content: Option<&[crate::model::bin_data::BinDataContent]>,
        alignment: Alignment,
    ) {
        use crate::model::control::Control;
        let dpi = self.dpi;
        match para.controls.get(ci) {
            Some(Control::Picture(pic)) => {
                let (_, pic_h) = self.resolve_inline_picture_size(pic, col_area);
                let box_h = super::paragraph_layout::tac_object_box_height_px(pic_h, &pic.caption, dpi);
                let img_y = (y + base - box_h).max(y);
                let c = &pic.crop;
                let crop = if c.right > c.left && c.bottom > c.top && (c.left != 0 || c.top != 0 || c.right != 0 || c.bottom != 0) {
                    Some((c.left, c.top, c.right, c.bottom))
                } else {
                    None
                };
                let bin_data_id = pic.image_attr.bin_data_id;
                let image_data = bin_data_content.and_then(|b| super::utils::find_bin_data_bytes(b, bin_data_id));
                let node = super::paragraph_layout::make_picture_image_node(
                    tree,
                    pic,
                    section_index,
                    para_index,
                    ci,
                    cell_ctx,
                    crop,
                    pic.crop_reference_size(),
                    bin_data_id,
                    image_data,
                    BoundingBox::new(x, img_y, w, pic_h),
                );
                line.children.push(node);
                tree.set_inline_shape_position(section_index, para_index, ci, cell_ctx, x, img_y);
            }
            Some(Control::Shape(shape)) => {
                let h = hwpunit_to_px(shape.flow_height_hu(), dpi);
                tree.set_inline_shape_position(section_index, para_index, ci, cell_ctx, x, (y + base - h).max(y));
            }
            Some(Control::Equation(eq)) => {
                let tokens = crate::renderer::equation::tokenizer::tokenize(&eq.script);
                let ast = crate::renderer::equation::parser::EqParser::new(tokens).parse();
                let font_size_px = hwpunit_to_px(eq.font_size as i32, dpi);
                let layout_box = crate::renderer::equation::layout::EqLayout::new(font_size_px).layout(&ast);
                let color_str = crate::renderer::equation::svg_render::eq_color_to_svg(eq.color);
                let svg_content = crate::renderer::equation::svg_render::render_equation_svg(&layout_box, &color_str, font_size_px);
                let stored = hwpunit_to_px(eq.common.height as i32, dpi);
                let eq_h = if stored > 0.0 { stored } else { layout_box.height };
                let eq_y = (y + base - layout_box.baseline).max(y);
                let first = cell_ctx.and_then(|c| c.path.first());
                let note_ref = if cell_ctx.is_none() { self.note_ref_for_endnote_equation(para_index, ci) } else { None };
                let node = RenderNode::new(
                    tree.next_id(),
                    RenderNodeType::Equation(EquationNode {
                        svg_content,
                        layout_box,
                        color_str,
                        color: eq.color,
                        script: eq.script.clone(),
                        font_size: font_size_px,
                        section_index: note_ref.as_ref().map(|r| r.section_index).or(Some(section_index)),
                        para_index: Some(cell_ctx.map_or(para_index, |c| c.parent_para_index)),
                        control_index: if cell_ctx.is_some() { first.map(|e| e.control_index).or(Some(ci)) } else { Some(ci) },
                        cell_index: first.map(|e| e.cell_index),
                        cell_para_index: first.map(|e| e.cell_para_index),
                        note_ref,
                    }),
                    BoundingBox::new(x, eq_y, w, eq_h),
                );
                line.children.push(node);
                tree.set_inline_shape_position(section_index, para_index, ci, cell_ctx, x, eq_y);
            }
            Some(Control::Table(t)) => {
                let Some(bdc) = bin_data_content else { return };
                if tree.get_inline_shape_position(section_index, para_index, ci, cell_ctx).is_some() {
                    return;
                }
                let table_h = hwpunit_to_px(t.common.height as i32, dpi);
                let om_top = hwpunit_to_px(t.outer_margin_top as i32, dpi);
                let om_bottom = hwpunit_to_px(t.outer_margin_bottom as i32, dpi);
                let om_left = hwpunit_to_px(t.outer_margin_left as i32, dpi);
                // 표 줄은 표와 바깥 여백을 품는다. 글과 함께인 줄은 표 바닥 + 아래 여백이 기준선이다
                let table_y = if line_h >= table_h + om_top + om_bottom - 0.2 && (om_top > 0.0 || om_bottom > 0.0) {
                    y + om_top
                } else {
                    (y + base + om_bottom - table_h).max(y)
                };
                let nested_ctx = cell_ctx.map(|ctx| {
                    let mut c = ctx.clone();
                    c.path.push(crate::renderer::layout::CellPathEntry { control_index: ci, cell_index: 0, cell_para_index: 0, text_direction: 0 });
                    c
                });
                self.layout_table(tree, col_node, t, section_index, styles, 0, col_area, table_y, bdc, None, usize::from(cell_ctx.is_some()), Some((para_index, ci)), alignment, nested_ctx, 0.0, 0.0, Some(x + om_left), None, None, None, false, false, false);
                tree.set_inline_shape_position(section_index, para_index, ci, cell_ctx, x + om_left, table_y);
            }
            Some(Control::Form(f)) => {
                let form_h = hwpunit_to_px(f.height as i32, dpi);
                let form_y = (y + base - form_h).max(y);
                let cell_location = cell_ctx.and_then(|ctx| ctx.path.first().map(|e| (ctx.parent_para_index, e.control_index, e.cell_index, e.cell_para_index)));
                let node = RenderNode::new(
                    tree.next_id(),
                    RenderNodeType::FormObject(FormObjectNode {
                        form_type: f.form_type,
                        caption: f.caption.clone(),
                        text: f.text.clone(),
                        fore_color: super::paragraph_layout::form_color_to_css(f.fore_color),
                        back_color: super::paragraph_layout::form_color_to_css(f.back_color),
                        value: f.value,
                        enabled: f.enabled,
                        section_index,
                        para_index,
                        control_index: ci,
                        name: f.name.clone(),
                        cell_location,
                        caption_font: super::paragraph_layout::form_caption_font(f, para, styles),
                    }),
                    BoundingBox::new(x, form_y, w, form_h),
                );
                line.children.push(node);
            }
            _ => {}
        }
    }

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
        bin_data_content: Option<&[crate::model::bin_data::BinDataContent]>,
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
            !matches!(c, Control::AutoNumber(_) | Control::Ruby(_) | Control::CharOverlap(_) | Control::PageNumCtrl(_))
        });
        // 채움 있는 탭은 다음 조각
        let seg_count = para.line_segs.len().max(para.rule_lines.len());
        let simple = plain_controls
            && (seg_count == 0 || comp.lines.len() == seg_count)
            && !comp.lines.is_empty()
            && !self.show_control_codes.get()
            && comp.lines.iter().all(|l| l.runs.iter().all(|r| r.char_overlap.is_none() && r.footnote_marker.is_none()));
        if !simple {
            if std::env::var("CLAUDE_RDEP").is_ok() {
                println!("RDEP\twhy\tplain={} border={} lines={}/{}/{} empty={}", plain_controls, border, comp.lines.len(), para.line_segs.len(), para.rule_lines.len(), comp.lines.is_empty());
            }
            return None;
        }
        let items = rule_break::items(para, styles);
        if items.iter().any(|x| x.object) && bin_data_content.is_none() {
            return None;
        }
        let chars = rule_break::char_items(&items);
        let total_chars = para.text.chars().count();
        if chars.len() != total_chars {
            if std::env::var("CLAUDE_RDEP").is_ok() {
                println!("RDEP\twhy\tchars");
            }
            return None;
        }
        // 글과 개체를 문서 순서로
        let is_note = |x: &rule_break::Item| matches!(para.controls.get(x.ctrl), Some(Control::Footnote(_) | Control::Endnote(_)));
        let body: Vec<&rule_break::Item> = items[..items.len().saturating_sub(1)].iter().filter(|x| !x.zero || is_note(x)).collect();
        let seg_start = |li: usize| para.line_segs.get(li).or_else(|| para.rule_lines.get(li)).map(|g| g.text_start);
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
            // 줄의 낱개: 글자 범위를 둘러싼 개체까지. 개체는 줄 기록의 글 위치로 줄에 속한다
            let from_pos = if li == 0 { 0 } else { seg_start(li)? };
            let to_pos = if li + 1 < comp.lines.len() { seg_start(li + 1)? } else { u32::MAX };
            // 강제 줄 나눔 글자는 줄 글자에 들지 않는다
            let line_items: Vec<&rule_break::Item> = body.iter().copied().filter(|x| x.pos >= from_pos && x.pos < to_pos && x.ch != '\n').collect();
            if line_items.iter().filter(|x| !x.object && !x.zero).count() != n {
                if std::env::var("CLAUDE_RDEP").is_ok() {
                    println!("RDEP\twhy\tlineitems {} {} li{} from{} to{}", line_items.iter().filter(|x| !x.object && !x.zero).count(), n, li, from_pos, to_pos);
                }
                return None;
            }
            let mut widths = rule_break::line_widths(&line_items, &a, off);
            // 글자처럼 취급 표는 바깥 좌우 여백까지 차지한다
            for (w, x) in widths.iter_mut().zip(&line_items) {
                if let Some(Control::Table(t)) = para.controls.get(x.ctrl) {
                    w.0 += t.outer_margin_left as i64 + t.outer_margin_right as i64;
                }
                // 번호 글자도 줄에서 자리를 차지한다. 글자 크기는 본문의 76%(사본 bp5: 10pt 에 7.6pt)
                if x.zero {
                    if let Some(sup) = self.rule_note_marker(para, comp, x.ctrl, styles, l) {
                        w.0 = (sup.1 * 7200.0 / self.dpi).round() as i64;
                    }
                }
            }
            let avail = seg_w - off;
            let stretch = li != last_line && !l.has_line_break;
            let (lead, all_pos) = line_positions(&widths, avail, ps.alignment, stretch);
            let head_x = if li == 0 { off - a.head + lead } else { 0 };
            // 글자 자리와 개체 자리를 가른다
            let mut pos = Vec::with_capacity(n + 1);
            let mut objects = Vec::new();
            for (i, x) in line_items.iter().enumerate() {
                if x.object || x.zero {
                    objects.push((x.ctrl, all_pos[i], widths[i].0));
                } else {
                    pos.push(all_pos[i]);
                }
            }
            let last_char = line_items.iter().rposition(|x| !x.object && !x.zero);
            pos.push(last_char.map_or(0, |i| all_pos[i + 1]));
            plan.push((li, off + lead, pos, head_x, objects));
        }
        let px = |hu: i64| hwpunit_to_px(hu as i32, self.dpi);
        // 줄의 띠 시작과 폭은 문단의 줄 기록이 정본이다
        let seg_of = |li: usize| para.line_segs.get(li).or_else(|| para.rule_lines.get(li));
        let mut y = y_start;
        let mut last_bottom = None;
        if start_line == 0 {
            y += ps.spacing_before;
        }
        for (li, lead, pos, head_x, objects) in plan {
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
                let mut style = resolved_to_text_style(styles, r.char_style_id, r.lang_index);
                if r.text.contains('\t') {
                    style.line_x_offset = x0 + px(from) - col_area.x;
                    style.tab_leaders = super::text_measurement::extract_tab_leaders_with_extended(&r.text, &rel, &style, &comp.tab_extended);
                }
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
            for (ctrl, at, w) in objects {
                let ox = x0 + px(at);
                if let Some(Control::Footnote(_) | Control::Endnote(_)) = para.controls.get(ctrl) {
                    if let Some((text, sup_w, base_ts, number)) = self.rule_note_marker(para, comp, ctrl, styles, l) {
                        // 번호 기준선은 본문 기준선보다 글자 크기의 21.6% 위다(사본 bp5). 그리기는 상자 높이의 40% 자리에 찍는다
                        let target = y + base - base_ts.font_size * 0.216;
                        let box_h = h.max(1.0);
                        let node = RenderNode::new(
                            tree.next_id(),
                            RenderNodeType::FootnoteMarker(FootnoteMarkerNode {
                                number,
                                text,
                                // 그리기는 0.55 배로 찍으므로 76% 가 되게 넘긴다
                                base_font_size: base_ts.font_size * 0.76 / 0.55,
                                font_family: base_ts.font_family.clone(),
                                color: base_ts.color,
                                section_index,
                                para_index,
                                control_index: ctrl,
                            }),
                            BoundingBox::new(ox, target - box_h * 0.4, sup_w, box_h),
                        );
                        line.children.push(node);
                    }
                    continue;
                }
                self.rule_inline_object(tree, col_node, &mut line, para, ctrl, ox, y, h, base, px(w), col_area, styles, section_index, para_index, cell_ctx, bin_data_content, ps.alignment);
            }
            col_node.children.push(line);
            last_bottom = Some(y + h);
            y += h + hwpunit_to_px(l.line_spacing, self.dpi);
        }
        // 보이는 문단 테두리와 배경은 단 그리기가 이웃 문단과 묶어 그린다
        if border && cell_ctx.is_none() {
            let bottom = last_bottom.map_or(y, |b| y.max(b));
            if bottom > y_start {
                let (bx, bw) = self.border_box_override.get().unwrap_or((col_area.x, col_area.width));
                self.para_border_ranges.borrow_mut().push((ps.border_fill_id, bx, y_start, bw, bottom, ps.border_spacing[2], ps.border_spacing[3], start_line > 0, end_line < comp.lines.len(), para_index));
            }
        }
        if end_line == comp.lines.len() {
            y += ps.spacing_after;
        }
        Some(y)
    }
}
