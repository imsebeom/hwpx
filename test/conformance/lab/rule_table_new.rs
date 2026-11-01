//! 규칙 조판기: 칸에 글 문단만 있는 표의 그리기 트리. 위치와 높이는 규칙 코어 값을 받는다.
use super::super::composer::{compose_paragraph, ComposedParagraph};
use super::super::hwpunit_to_px;
use super::super::render_tree::*;
use super::super::rule_flow::{cell_margins, RuleFragCell};
use super::super::style_resolver::ResolvedStyleSet;
use super::border_rendering::{
    apply_table_outer_border_fill, collect_cell_borders, mark_cell_span_interior_covered,
    render_cell_diagonal, render_edge_borders, render_transparent_borders,
};
use super::{CellContext, CellPathEntry, LayoutEngine, LayoutRect, PageLayoutContext};
use crate::model::bin_data::BinDataContent;
use crate::model::control::{AutoNumberType, Control};
use crate::model::paragraph::Paragraph;
use crate::model::style::BorderLine;
use crate::model::table::{Table, VerticalAlign};

/// 표 하나를 그리는 데 쓰는 칸 자리. 위치는 표 위 끝 기준 HWPUNIT
struct Slot {
    cell: usize,
    y: i32,
    h: i32,
    from: (usize, usize),
    to: (usize, usize),
    /// 이 자리에 놓인 내용 바닥. 칸 안 여백 제외
    content: i32,
    /// 이 자리에 놓을 내용이 없다
    idle: bool,
    /// 쪽에서 잘린 칸 조각
    piece: bool,
    /// 괘선 격자에서 칸이 차지하는 행
    top: usize,
    span: usize,
}

/// 표의 격자와 칸 자리
struct Grid {
    rows: Vec<usize>,
    /// 행 수 + 1 개. 끝 값은 표 높이
    ys: Vec<i32>,
    slots: Vec<Slot>,
}

/// 모든 칸이 가로쓰기이고 글 문단만 있는 표
fn text_only(t: &Table) -> bool {
    t.cells.iter().all(|c| {
        c.text_direction == 0
            && c.paragraphs.iter().all(|p| {
                !p.controls.iter().any(|k| {
                    matches!(k, Control::Table(_) | Control::Shape(_) | Control::Picture(_) | Control::Equation(_) | Control::Form(_))
                })
            })
    })
}

/// 칸 흐름 조각을 격자 자리로 옮긴다. rows 는 grid 안 base 부터 놓인 행이다
fn slot_of(t: &Table, x: &RuleFragCell, rows: &[usize], base: usize) -> Option<Slot> {
    let c = t.cells.get(x.cell)?;
    let row = c.row as usize;
    let last = row + (c.row_span.max(1) as usize) - 1;
    let top = if x.continued { 0 } else { rows.iter().position(|&r| r == row)? };
    let end = rows.iter().rposition(|&r| r <= last)?.max(top);
    Some(Slot {
        cell: x.cell,
        y: x.y,
        h: x.h,
        from: x.from,
        to: x.to,
        content: x.content,
        idle: x.idle,
        piece: x.continued || x.next,
        top: base + top,
        span: end + 1 - top,
    })
}

impl LayoutEngine {
    /// 나뉘지 않은 표의 트리. 적격이 아니면 None
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn rule_table_node(
        &self,
        tree: &mut PageLayoutContext,
        table: &Table,
        section_index: usize,
        styles: &ResolvedStyleSet,
        outline_numbering_id: u16,
        col_area: &LayoutRect,
        bin_data_content: &[BinDataContent],
        table_meta: Option<(usize, usize)>,
        row_col_x: &[Vec<f64>],
        table_x: f64,
        table_y: f64,
    ) -> Option<RenderNode> {
        if !styles.rule_lines() || std::env::var("CLAUDE_OLD_TABLE").is_ok() || !text_only(table) {
            return None;
        }
        // 셀 영역 그리기는 다음 조각
        if table.zones.iter().any(|z| z.border_fill_id != 0) {
            return None;
        }
        let heights = table.rule_rows.as_ref()?;
        let bottoms = table.rule_bottoms.as_ref()?;
        let rows = table.row_count as usize;
        if heights.len() != rows || bottoms.len() != table.cells.len() {
            return None;
        }
        let cs = table.cell_spacing as i32;
        let mut ys = Vec::with_capacity(rows + 1);
        let mut y = cs;
        ys.push(y);
        for h in heights {
            y += h + cs;
            ys.push(y);
        }
        let mut slots = Vec::with_capacity(table.cells.len());
        for (i, c) in table.cells.iter().enumerate() {
            let r = c.row as usize;
            let end = (r + c.row_span.max(1) as usize).min(rows);
            if r >= rows || end <= r {
                return None;
            }
            slots.push(Slot {
                cell: i,
                y: ys[r],
                h: ys[end] - ys[r] - cs,
                from: (0, 0),
                to: (c.paragraphs.len(), 0),
                content: bottoms[i],
                idle: false,
                piece: false,
                top: r,
                span: end - r,
            });
        }
        let grid = Grid { rows: (0..rows).collect(), ys, slots };
        let mut node = self.rule_table_draw(tree, table, section_index, styles, outline_numbering_id, col_area, bin_data_content, table_meta, row_col_x, table_x, table_y, &grid, true)?;
        node.bbox.height = hwpunit_to_px(*grid.ys.last()?, self.dpi);
        Some(node)
    }

    /// 나뉜 표 조각의 트리. 규칙 조각이 없거나 적격이 아니면 None
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn rule_partial_node(
        &self,
        tree: &mut PageLayoutContext,
        table: &Table,
        para: &Paragraph,
        para_index: usize,
        control_index: usize,
        start_row: usize,
        end_row: usize,
        section_index: usize,
        styles: &ResolvedStyleSet,
        outline_numbering_id: u16,
        col_area: &LayoutRect,
        bin_data_content: &[BinDataContent],
        row_col_x: &[Vec<f64>],
        table_x: f64,
        table_y: f64,
    ) -> Option<RenderNode> {
        if !styles.rule_lines() || std::env::var("CLAUDE_OLD_TABLE").is_ok() || !text_only(table) {
            return None;
        }
        let frags = &para.rule_split.iter().find(|f| f.0 == control_index)?.5;
        let first_page = table.rule_top?.0;
        let k = self.rule_page.get().checked_sub(first_page)? as usize;
        let fr = frags.get(k)?;
        if fr.start_row != start_row || fr.end_row != end_row {
            return None;
        }
        let mut grid = Grid { rows: Vec::new(), ys: Vec::new(), slots: Vec::new() };
        // 이어지는 조각에는 머리 행을 첫 조각 값으로 다시 그린다
        if k > 0 && fr.head_rows > 0 {
            let head = frags.first()?;
            let keep: Vec<(usize, i32)> = head.rows.iter().copied().filter(|x| x.0 < fr.head_rows).collect();
            grid.rows = keep.iter().map(|x| x.0).collect();
            grid.ys = keep.iter().map(|x| x.1).collect();
            for x in &head.cells {
                if (table.cells.get(x.cell)?.row as usize) < fr.head_rows {
                    let mut s = slot_of(table, x, &grid.rows, 0)?;
                    s.piece = false;
                    grid.slots.push(s);
                }
            }
        }
        let base = grid.rows.len();
        let rows: Vec<usize> = fr.rows.iter().map(|x| x.0).collect();
        for x in &fr.cells {
            grid.slots.push(slot_of(table, x, &rows, base)?);
        }
        grid.rows.extend(rows);
        grid.ys.extend(fr.rows.iter().map(|x| x.1));
        grid.ys.push(fr.height);
        let meta = Some((para_index, control_index));
        let mut node = self.rule_table_draw(tree, table, section_index, styles, outline_numbering_id, col_area, bin_data_content, meta, row_col_x, table_x, table_y, &grid, false)?;
        node.bbox.height = hwpunit_to_px(fr.height, self.dpi);
        Some(node)
    }

    /// 칸 문단을 조합한다. 줄 수가 규칙 코어와 다르면 None
    fn rule_compose_cell(&self, paras: &[Paragraph]) -> Option<Vec<ComposedParagraph>> {
        let mut out = Vec::with_capacity(paras.len());
        for p in paras {
            let mut comp = compose_paragraph(p);
            if comp.lines.len() != p.line_segs.len().max(p.rule_lines.len()) {
                return None;
            }
            let page = self.current_page_number.get();
            let total = self.total_pages.get();
            for k in &p.controls {
                if let Control::AutoNumber(a) = k {
                    if a.number_type == AutoNumberType::Page && page > 0 {
                        self.substitute_page_auto_numbers_in_composed(p, &mut comp, page);
                    } else if a.number_type == AutoNumberType::TotalPage && total > 0 {
                        self.substitute_total_page_auto_numbers_in_composed(p, &mut comp, total);
                    }
                }
            }
            out.push(comp);
        }
        Some(out)
    }

    #[allow(clippy::too_many_arguments)]
    fn rule_table_draw(
        &self,
        tree: &mut PageLayoutContext,
        table: &Table,
        section_index: usize,
        styles: &ResolvedStyleSet,
        outline_numbering_id: u16,
        col_area: &LayoutRect,
        bin_data_content: &[BinDataContent],
        table_meta: Option<(usize, usize)>,
        row_col_x: &[Vec<f64>],
        table_x: f64,
        table_y: f64,
        grid: &Grid,
        whole: bool,
    ) -> Option<RenderNode> {
        // 먼저 전부 조합하고 맞지 않으면 트리를 건드리지 않는다
        let mut composed = Vec::with_capacity(grid.slots.len());
        for s in &grid.slots {
            composed.push(self.rule_compose_cell(&table.cells.get(s.cell)?.paragraphs)?);
        }
        let col_count = table.col_count as usize;
        let row_n = grid.rows.len();
        let px = |h: i32| hwpunit_to_px(h, self.dpi);
        let table_width = row_col_x.iter().filter_map(|r| r.last().copied()).fold(0.0, f64::max);
        let table_height = px(*grid.ys.last()?);
        let mut table_node = RenderNode::new(
            tree.next_id(),
            RenderNodeType::Table(TableNode {
                row_count: table.row_count,
                col_count: table.col_count,
                border_fill_id: table.border_fill_id,
                section_index: Some(section_index),
                para_index: table_meta.map(|m| m.0),
                control_index: table_meta.map(|m| m.1),
                cell_context: None,
            }),
            BoundingBox::new(table_x, table_y, table_width, table_height),
        );
        let table_style = (table.border_fill_id as usize).checked_sub(1).and_then(|i| styles.border_styles.get(i));
        if table_style.is_some() {
            self.render_cell_background(tree, &mut table_node, table_style, table_x, table_y, table_width, table_height, bin_data_content);
        }
        let mut h_edges: Vec<Vec<Option<BorderLine>>> = vec![vec![None; col_count]; row_n + 1];
        let mut v_edges: Vec<Vec<Option<BorderLine>>> = vec![vec![None; row_n]; col_count + 1];
        let mut h_covered = vec![vec![false; col_count]; row_n + 1];
        let mut v_covered = vec![vec![false; row_n]; col_count + 1];
        for (s, comps) in grid.slots.iter().zip(&composed) {
            let cell = &table.cells[s.cell];
            let (r, c) = (cell.row as usize, cell.col as usize);
            let line = row_col_x.get(r)?;
            let end_col = (c + cell.col_span.max(1) as usize).min(col_count);
            let cell_x = table_x + line.get(c)?;
            let cell_w = line.get(end_col)? - line.get(c)?;
            let cell_y = table_y + px(s.y);
            let cell_h = px(s.h);
            let mut cell_node = RenderNode::new(
                tree.next_id(),
                RenderNodeType::TableCell(TableCellNode {
                    col: cell.col,
                    row: cell.row,
                    col_span: cell.col_span,
                    row_span: cell.row_span,
                    border_fill_id: cell.border_fill_id,
                    text_direction: cell.text_direction,
                    clip: whole || s.piece,
                    page_fragment: s.piece,
                    model_cell_index: Some(s.cell as u32),
                }),
                BoundingBox::new(cell_x, cell_y, cell_w, cell_h),
            );
            let style = (cell.border_fill_id as usize).checked_sub(1).and_then(|i| styles.border_styles.get(i));
            self.render_cell_background(tree, &mut cell_node, style, cell_x, cell_y, cell_w, cell_h, bin_data_content);
            if !s.idle {
                // 세로 정렬: 칸 안 높이와 이 자리 내용으로 잰다
                let (left, right, top, bottom) = cell_margins(table, cell);
                let inner = s.h - top - bottom;
                let offset = match cell.vertical_align {
                    _ if s.content >= inner => 0,
                    VerticalAlign::Top => 0,
                    VerticalAlign::Center => (inner - s.content) / 2,
                    VerticalAlign::Bottom => inner - s.content,
                };
                let area = LayoutRect {
                    x: cell_x + px(left),
                    y: cell_y + px(top),
                    width: (cell_w - px(left) - px(right)).max(0.0),
                    height: px(inner.max(0)),
                };
                let mut y = cell_y + px(top + offset);
                for (pi, para) in cell.paragraphs.iter().enumerate() {
                    if pi < s.from.0 || pi > s.to.0 || (pi == s.to.0 && s.to.1 == 0) {
                        continue;
                    }
                    let comp = comps.get(pi)?;
                    let n = comp.lines.len();
                    let start = if pi == s.from.0 { s.from.1 } else { 0 };
                    let end = if pi == s.to.0 { s.to.1.min(n) } else { n };
                    if start >= end {
                        continue;
                    }
                    let ctx = table_meta.map(|(hp, hc)| CellContext {
                        in_textbox: false,
                        parent_para_index: hp,
                        path: vec![CellPathEntry {
                            control_index: hc,
                            cell_index: s.cell,
                            cell_para_index: pi,
                            text_direction: cell.text_direction,
                        }],
                    });
                    let numbered = if start == 0 { self.apply_paragraph_numbering(Some(comp), para, styles, outline_numbering_id) } else { None };
                    self.layout_composed_paragraph(
                        tree,
                        &mut cell_node,
                        numbered.as_ref().unwrap_or(comp),
                        styles,
                        &area,
                        y,
                        start,
                        end,
                        section_index,
                        pi,
                        ctx,
                        true,
                        pi + 1 == cell.paragraphs.len(),
                        0.0,
                        None,
                        Some(para),
                        Some(bin_data_content),
                        None,
                    );
                    // 다음 문단 자리는 줄 값으로 잰다
                    let ps = styles.para_styles.get(comp.para_style_id as usize)?;
                    if start == 0 {
                        y += ps.spacing_before;
                    }
                    for l in &comp.lines[start..end] {
                        y += px(l.line_height) + px(l.line_spacing);
                    }
                    if end == n {
                        y += ps.spacing_after;
                    }
                    self.add_footnote_superscripts(tree, &mut cell_node, para, styles);
                }
            }
            if let Some(bs) = style {
                collect_cell_borders(&mut h_edges, &mut v_edges, c, s.top, cell.col_span as usize, s.span, &bs.borders);
            }
            mark_cell_span_interior_covered(&mut h_covered, &mut v_covered, c, s.top, cell.col_span as usize, s.span);
            table_node.children.push(cell_node);
            if let Some(bs) = style {
                table_node.children.extend(render_cell_diagonal(tree, bs, cell_x, cell_y, cell_w, cell_h));
            }
        }
        if let (true, Some(bs)) = (whole, table_style) {
            apply_table_outer_border_fill(&mut h_edges, &mut v_edges, &bs.borders, &table.cells);
        }
        let grid_x: Vec<Vec<f64>> = grid.rows.iter().map(|&r| row_col_x.get(r).or(row_col_x.last()).cloned().unwrap_or_default()).collect();
        let grid_y: Vec<f64> = grid.ys.iter().map(|&y| px(y)).collect();
        let top_clip = (self.is_body_flow_col_area(col_area) && (table_y - col_area.y).abs() <= 0.5).then_some(col_area.y);
        table_node.children.extend(render_edge_borders(tree, &h_edges, &v_edges, &grid_x, &grid_y, table_x, table_y, top_clip));
        if self.show_transparent_borders.get() {
            table_node.children.extend(render_transparent_borders(tree, &h_edges, &v_edges, &h_covered, &v_covered, &grid_x, &grid_y, table_x, table_y));
        }
        Some(table_node)
    }
}
