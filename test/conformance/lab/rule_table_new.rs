//! 규칙 조판기: 표의 그리기 트리. 위치와 높이는 규칙 코어 값을 받는다. 세로쓰기 칸이 있는 표는 아직 옛 경로다.
use super::super::composer::{compose_paragraph, ComposedParagraph};
use super::super::hwpunit_to_px;
use super::super::render_tree::*;
use super::super::rule_flow::{cell_margins, RuleCellItem, RuleFragCell};
use super::super::style_resolver::ResolvedStyleSet;
use super::border_rendering::{
    apply_table_outer_border_fill, build_row_col_x, collect_cell_borders, mark_cell_span_interior_covered,
    render_cell_diagonal, render_edge_borders, render_transparent_borders,
};
use super::table_layout::{
    border_style_has_center_line_only, border_style_has_diagonal, cell_span_has_cellzone_diagonal, cellzone_diagonal_fully_overridden_by_cells,
    mark_cellzone_diagonal_origin_coverage, NestedTableSplit,
};
use super::{CellContext, CellPathEntry, LayoutEngine, LayoutRect, PageLayoutContext};
use crate::model::bin_data::BinDataContent;
use crate::model::control::{AutoNumberType, Control};
use crate::model::paragraph::Paragraph;
use crate::model::shape::{CaptionDirection, CaptionVertAlign, TextWrap, VertAlign as ObjVertAlign, VertRelTo};
use crate::model::style::{Alignment, BorderLine};
use crate::model::table::{Table, VerticalAlign};

/// 표 하나를 그리는 데 쓰는 칸 자리. 위치는 표 위 끝 기준 HWPUNIT
struct Slot<'a> {
    cell: usize,
    y: i32,
    h: i32,
    items: &'a [RuleCellItem],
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
struct Grid<'a> {
    rows: Vec<usize>,
    /// 행 수 + 1 개. 끝 값은 표 높이
    ys: Vec<i32>,
    slots: Vec<Slot<'a>>,
}

/// 표를 어디에 놓는가
struct Place<'a> {
    section_index: usize,
    outline_numbering_id: u16,
    col_area: &'a LayoutRect,
    bin_data_content: &'a [BinDataContent],
    table_meta: Option<(usize, usize)>,
    enclosing: Option<&'a CellContext>,
    depth: usize,
    table_x: f64,
    table_y: f64,
}

/// 새 빌더가 받는 표: 글자처럼 취급 아닌 수식이 없다
fn ready(t: &Table) -> bool {
    t.cells.iter().all(|c| {
        c.paragraphs.iter().all(|p| {
            p.controls.iter().all(|k| match k {
                Control::Equation(e) => e.common.treat_as_char,
                _ => true,
            })
        })
    })
}

/// 칸 흐름 조각을 격자 자리로 옮긴다. rows 는 grid 안 base 부터 놓인 행이다
fn slot_of<'a>(t: &Table, x: &'a RuleFragCell, rows: &[usize], base: usize) -> Option<Slot<'a>> {
    let c = t.cells.get(x.cell)?;
    let row = c.row as usize;
    let last = row + (c.row_span.max(1) as usize) - 1;
    let top = if x.continued { 0 } else { rows.iter().position(|&r| r == row)? };
    let end = rows.iter().rposition(|&r| r <= last)?.max(top);
    Some(Slot {
        cell: x.cell,
        y: x.y,
        h: x.h,
        items: &x.items,
        content: x.content,
        idle: x.idle,
        piece: x.continued || x.next,
        top: base + top,
        span: end + 1 - top,
    })
}

impl LayoutEngine {
    /// 행마다 열 경계와 표 폭
    fn rule_table_columns(&self, table: &Table) -> Option<(Vec<Vec<f64>>, f64)> {
        let cols = table.col_count as usize;
        let spacing = hwpunit_to_px(table.cell_spacing as i32, self.dpi);
        let col_widths = self.resolve_column_widths(table, cols);
        let scale = self.render_table_width_scale(table);
        let row_col_x = build_row_col_x(table, &col_widths, cols, table.row_count as usize, spacing, self.dpi, scale).ok()?;
        let col_total: f64 = col_widths.iter().sum::<f64>() + spacing * cols.saturating_sub(1) as f64;
        let width = row_col_x.iter().filter_map(|r| r.last().copied()).fold(col_total, f64::max);
        Some((row_col_x, width))
    }

    /// 표 전체를 놓고 다음 y 를 돌려준다. 적격이 아니면 None
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn rule_table_enter(
        &self,
        tree: &mut PageLayoutContext,
        col_node: &mut RenderNode,
        table: &Table,
        section_index: usize,
        styles: &ResolvedStyleSet,
        outline_numbering_id: u16,
        col_area: &LayoutRect,
        y_start: f64,
        bin_data_content: &[BinDataContent],
        depth: usize,
        table_meta: Option<(usize, usize)>,
        host_alignment: Alignment,
        enclosing: Option<&CellContext>,
        host_margin_left: f64,
        host_margin_right: f64,
        inline_x_override: Option<f64>,
        para_y: Option<f64>,
        allow_para_top_bleed: bool,
        physical_outer_box_paint_inset: bool,
        row_range: Option<(usize, usize)>,
    ) -> Option<f64> {
        if !styles.rule_lines() || std::env::var("CLAUDE_OLD_TABLE").is_ok() || !ready(table) {
            return None;
        }
        let heights = table.rule_rows.as_ref()?;
        let plans = table.rule_cells.as_ref()?;
        let rows = table.row_count as usize;
        let cols = table.col_count as usize;
        if rows == 0 || heights.len() != rows || plans.len() != table.cells.len() {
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
        // 칸 안 표 조각은 그 행 범위만 놓는다. 위 행에서 시작한 칸의 내용은 그 행 범위에 있다
        let (from_row, to_row) = row_range.unwrap_or((0, rows));
        if from_row >= to_row || to_row > rows {
            return None;
        }
        let shift = ys[from_row] - cs;
        let mut slots = Vec::with_capacity(table.cells.len());
        for (i, c) in table.cells.iter().enumerate() {
            let r = c.row as usize;
            let end = (r + c.row_span.max(1) as usize).min(rows);
            if r >= rows || end <= r {
                return None;
            }
            if end <= from_row || r >= to_row {
                continue;
            }
            let (a, b) = (r.max(from_row), end.min(to_row));
            slots.push(Slot {
                cell: i,
                y: ys[a] - shift,
                h: ys[b] - ys[a] - cs,
                items: &plans[i].1,
                content: plans[i].0,
                idle: r < from_row,
                piece: a != r || b != end,
                top: a - from_row,
                span: b - a,
            });
        }
        let grid = Grid { rows: (from_row..to_row).collect(), ys: ys[from_row..=to_row].iter().map(|y| y - shift).collect(), slots };

        let px = |h: i32| hwpunit_to_px(h, self.dpi);
        let (row_col_x, table_width) = self.rule_table_columns(table)?;
        let table_height = px(*grid.ys.last()?);

        let (caption_height, caption_spacing) = match &table.caption {
            Some(c) => (self.calculate_caption_height(&table.caption, styles), px(c.spacing as i32)),
            None => (0.0, 0.0),
        };
        let pw = self.current_paper_width.get();
        let paper_w = if pw > 0.0 { Some(pw) } else { None };
        let mut table_x = self.compute_table_x_position(table, table_width, col_area, depth, host_alignment, host_margin_left, host_margin_right, inline_x_override, paper_w);
        let direction = table.caption.as_ref().map(|c| c.direction);
        if direction == Some(CaptionDirection::Left) {
            table_x += px(table.caption.as_ref()?.width as i32) + caption_spacing;
        }
        let top_extra = if direction == Some(CaptionDirection::Top) { caption_height + caption_spacing } else { 0.0 };
        let flow_y = if inline_x_override.is_some() {
            y_start + top_extra
        } else if depth == 0
            && self.pre_emitted_host_paras.borrow().contains(&table_meta.map_or(usize::MAX, |m| m.0))
            && para_y.is_some_and(|v| (v - col_area.y).abs() < 1.0)
        {
            // 글 줄만 앞쪽에 남고 통째로 넘어온 표는 오프셋을 버린다
            let mut t = table.clone();
            t.common.vertical_offset = 0;
            self.compute_table_y_position(&t, table_height, col_area.y, col_area, depth, caption_height, caption_spacing, para_y, allow_para_top_bleed)
        } else {
            let v = self.compute_table_y_position(table, table_height, y_start, col_area, depth, caption_height, caption_spacing, para_y, allow_para_top_bleed);
            if depth > 0 { v + top_extra } else { v }
        };
        let table_y = flow_y + if physical_outer_box_paint_inset { px(table.outer_margin_top as i32) } else { 0.0 };
        let table_y = match table.rule_top {
            Some((pg, v)) if depth == 0 && pg == self.rule_page.get() => col_area.y + px(v),
            _ => table_y,
        };

        let place = Place { section_index, outline_numbering_id, col_area, bin_data_content, table_meta, enclosing, depth, table_x, table_y };
        let node = self.rule_table_draw(tree, table, styles, &row_col_x, &place, &grid, row_range.is_none())?;
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB {} new", if depth == 0 { "full" } else { "nested" });
        }
        col_node.children.push(node);

        if let Some(caption) = &table.caption {
            let (cap_x, cap_w, cap_y) = match caption.direction {
                CaptionDirection::Top => (table_x, table_width, y_start),
                CaptionDirection::Bottom => (table_x, table_width, table_y + table_height + caption_spacing),
                CaptionDirection::Left | CaptionDirection::Right => {
                    let w = px(caption.width as i32);
                    let x = if caption.direction == CaptionDirection::Left { table_x - w - caption_spacing } else { table_x + table_width + caption_spacing };
                    let y = match caption.vert_align {
                        CaptionVertAlign::Top => table_y,
                        CaptionVertAlign::Center => table_y + (table_height - caption_height).max(0.0) / 2.0,
                        CaptionVertAlign::Bottom => table_y + (table_height - caption_height).max(0.0),
                    };
                    (x, w, y)
                }
            };
            let ctx = table_meta
                .map(|(pi, ci)| CellContext {
                    in_textbox: false,
                    parent_para_index: pi,
                    path: vec![CellPathEntry { control_index: ci, cell_index: 65534, cell_para_index: 0, text_direction: 0 }],
                })
                .or_else(|| {
                    enclosing.map(|c| {
                        let mut c = c.clone();
                        if let Some(last) = c.path.last_mut() {
                            last.cell_index = 65534;
                            last.cell_para_index = 0;
                        }
                        c
                    })
                });
            self.layout_caption(tree, col_node, caption, styles, col_area, cap_x, cap_w, cap_y, &mut self.auto_counter.borrow_mut(), bin_data_content, ctx);
        }

        let side = matches!(direction, Some(CaptionDirection::Left | CaptionDirection::Right));
        let extra = if side || caption_height <= 0.0 { 0.0 } else { caption_height + caption_spacing };
        Some(if depth > 0 {
            (table_height + extra + px(table.outer_margin_top as i32) + px(table.outer_margin_bottom as i32)).max(0.0)
        } else if matches!(table.common.text_wrap, TextWrap::BehindText | TextWrap::InFrontOfText) {
            y_start
        } else if matches!(table.common.text_wrap, TextWrap::TopAndBottom) && !table.common.treat_as_char {
            (table_y + table_height + extra).max(y_start)
        } else {
            y_start + table_height + extra
        })
    }

    /// 나뉜 표 조각을 놓고 다음 y 를 돌려준다. 규칙 조각이 없거나 적격이 아니면 None
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn rule_partial_enter(
        &self,
        tree: &mut PageLayoutContext,
        col_node: &mut RenderNode,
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
        y_start: f64,
        bin_data_content: &[BinDataContent],
        host_margin_left: f64,
        host_margin_right: f64,
    ) -> Option<f64> {
        if !styles.rule_lines() || std::env::var("CLAUDE_OLD_TABLE").is_ok() || !ready(table) {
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
        let px = |h: i32| hwpunit_to_px(h, self.dpi);
        let (row_col_x, table_width) = self.rule_table_columns(table)?;
        let height = px(fr.height);
        let first = k == 0;
        let last = k + 1 == frags.len();
        let (cap_h, cap_gap, cap_w, direction, cap_align) = match &table.caption {
            Some(c) => (self.calculate_caption_height(&table.caption, styles), px(c.spacing as i32), px(c.width as i32), Some(c.direction), Some(c.vert_align)),
            None => (0.0, 0.0, 0.0, None, None),
        };
        let pw = self.current_paper_width.get();
        let paper_w = if pw > 0.0 { Some(pw) } else { None };
        let mut table_x = self.compute_table_x_position(table, table_width, col_area, 0, Alignment::Left, host_margin_left, host_margin_right, None, paper_w);
        if direction == Some(CaptionDirection::Left) {
            table_x += cap_w + cap_gap;
        }
        // 첫 조각은 규칙 위치, 뒤 조각은 쪽 맨 위에 바깥 위 여백을 두고 놓인다
        let table_y = if first {
            col_area.y + px(table.rule_top?.1)
        } else if matches!(table.common.vert_rel_to, VertRelTo::Para) {
            y_start + px(table.outer_margin_top as i32)
        } else {
            y_start
        };
        let place = Place {
            section_index,
            outline_numbering_id,
            col_area,
            bin_data_content,
            table_meta: Some((para_index, control_index)),
            enclosing: None,
            depth: 0,
            table_x,
            table_y,
        };
        let node = self.rule_table_draw(tree, table, styles, &row_col_x, &place, &grid, false)?;
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB partial new");
        }
        col_node.children.push(node);
        if let Some(caption) = &table.caption {
            let at = match caption.direction {
                CaptionDirection::Top if first => Some((table_x, table_width, table_y - cap_h - cap_gap)),
                CaptionDirection::Bottom if last => Some((table_x, table_width, table_y + height + cap_gap)),
                CaptionDirection::Left | CaptionDirection::Right => {
                    let x = if direction == Some(CaptionDirection::Left) { table_x - cap_w - cap_gap } else { table_x + table_width + cap_gap };
                    let y = match cap_align {
                        Some(CaptionVertAlign::Center) => table_y + (height - cap_h).max(0.0) / 2.0,
                        Some(CaptionVertAlign::Bottom) => table_y + (height - cap_h).max(0.0),
                        _ => table_y,
                    };
                    Some((x, cap_w, y))
                }
                _ => None,
            };
            if let Some((x, w, y)) = at {
                let ctx = CellContext {
                    in_textbox: false,
                    parent_para_index: para_index,
                    path: vec![CellPathEntry { control_index, cell_index: 65534, cell_para_index: 0, text_direction: 0 }],
                };
                self.layout_caption(tree, col_node, caption, styles, col_area, x, w, y, &mut self.auto_counter.borrow_mut(), bin_data_content, Some(ctx));
            }
        }
        let extra = match direction {
            Some(CaptionDirection::Top) if first => cap_h + cap_gap,
            Some(CaptionDirection::Bottom) if last => cap_h + cap_gap,
            _ => 0.0,
        };
        Some(y_start + height + extra)
    }

    /// 칸 문단을 조합한다
    fn rule_compose_cell(&self, paras: &[Paragraph]) -> Option<Vec<ComposedParagraph>> {
        let mut out = Vec::with_capacity(paras.len());
        for p in paras {
            let mut comp = compose_paragraph(p);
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
        styles: &ResolvedStyleSet,
        row_col_x: &[Vec<f64>],
        at: &Place,
        grid: &Grid,
        whole: bool,
    ) -> Option<RenderNode> {
        let (table_x, table_y) = (at.table_x, at.table_y);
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
                section_index: Some(at.section_index),
                para_index: at.table_meta.map(|m| m.0),
                control_index: at.table_meta.map(|m| m.1),
                cell_context: at.enclosing.cloned(),
            }),
            BoundingBox::new(table_x, table_y, table_width, table_height),
        );
        let table_style = (table.border_fill_id as usize).checked_sub(1).and_then(|i| styles.border_styles.get(i));
        if table_style.is_some() {
            self.render_cell_background(tree, &mut table_node, table_style, table_x, table_y, table_width, table_height, at.bin_data_content);
        }
        // 셀 영역: 나뉜 표 조각에는 영역을 그리지 않는다(옛 경로와 같음, 명세 미확인)
        let mut zone_nodes = Vec::new();
        let mut zone_cover = vec![vec![false; col_count]; table.row_count as usize];
        if whole {
            for zone in &table.zones {
                let Some(bs) = (zone.border_fill_id as usize).checked_sub(1).and_then(|i| styles.border_styles.get(i)) else { continue };
                // 끝 주소가 가려진 칸이면 영역을 쓰지 않는다
                let Some(end_cell) = table.cells.iter().find(|c| c.row == zone.end_row && c.col == zone.end_col) else { continue };
                let (sc, sr) = (zone.start_col as usize, zone.start_row as usize);
                let ec = (end_cell.col as usize + end_cell.col_span.max(1) as usize).min(col_count);
                let er = (end_cell.row as usize + end_cell.row_span.max(1) as usize).min(table.row_count as usize);
                if sc >= col_count || sr >= table.row_count as usize {
                    continue;
                }
                let line = row_col_x.get(sr)?;
                let zx = table_x + line.get(sc)?;
                let zy = table_y + px(*grid.ys.get(sr)?);
                let zw = (table_x + line.get(ec).or(line.last())? - zx).max(0.0);
                let zh = (table_y + px(*grid.ys.get(er)?) - zy).max(0.0);
                self.render_cell_background(tree, &mut table_node, Some(bs), zx, zy, zw, zh, at.bin_data_content);
                if border_style_has_diagonal(bs) && !cellzone_diagonal_fully_overridden_by_cells(table, styles, sr, er, sc, ec, zone.border_fill_id) {
                    mark_cellzone_diagonal_origin_coverage(&mut zone_cover, sr, sc);
                    zone_nodes.extend(render_cell_diagonal(tree, bs, zx, zy, zw, zh));
                }
            }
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
            self.render_cell_background(tree, &mut cell_node, style, cell_x, cell_y, cell_w, cell_h, at.bin_data_content);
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
                let base = cell_y + px(top + offset);
                if cell.text_direction != 0 {
                    let ctx = at.enclosing.cloned();
                    self.layout_vertical_cell_text(tree, &mut cell_node, comps, &cell.paragraphs, styles, &area, cell.vertical_align, cell.text_direction, at.section_index, at.table_meta, s.cell, table.cells.len(), ctx);
                } else {
                    self.rule_cell_items(tree, &mut cell_node, table, s, comps, styles, at, &area, base)?;
                }
            }
            if let Some(bs) = style {
                collect_cell_borders(&mut h_edges, &mut v_edges, c, s.top, cell.col_span as usize, s.span, &bs.borders);
            }
            mark_cell_span_interior_covered(&mut h_covered, &mut v_covered, c, s.top, cell.col_span as usize, s.span);
            table_node.children.push(cell_node);
            if let Some(bs) = style {
                let suppressed = cell_span_has_cellzone_diagonal(&zone_cover, r, c, cell.row_span as usize, cell.col_span as usize, table.row_count as usize, col_count);
                if !suppressed || border_style_has_center_line_only(bs) {
                    table_node.children.extend(render_cell_diagonal(tree, bs, cell_x, cell_y, cell_w, cell_h));
                }
            }
        }
        table_node.children.extend(zone_nodes);
        if let (true, Some(bs)) = (whole, table_style) {
            apply_table_outer_border_fill(&mut h_edges, &mut v_edges, &bs.borders, &table.cells);
        }
        let grid_x: Vec<Vec<f64>> = grid.rows.iter().map(|&r| row_col_x.get(r).or(row_col_x.last()).cloned().unwrap_or_default()).collect();
        let grid_y: Vec<f64> = grid.ys.iter().map(|&y| px(y)).collect();
        let top_clip = (at.depth == 0 && self.is_body_flow_col_area(at.col_area) && (table_y - at.col_area.y).abs() <= 0.5).then_some(at.col_area.y);
        table_node.children.extend(render_edge_borders(tree, &h_edges, &v_edges, &grid_x, &grid_y, table_x, table_y, top_clip));
        if self.show_transparent_borders.get() {
            table_node.children.extend(render_transparent_borders(tree, &h_edges, &v_edges, &h_covered, &v_covered, &grid_x, &grid_y, table_x, table_y));
        }
        Some(table_node)
    }

    /// 칸 하나의 줄과 개체를 계획대로 놓는다. base 는 내용 위 끝
    #[allow(clippy::too_many_arguments)]
    fn rule_cell_items(
        &self,
        tree: &mut PageLayoutContext,
        cell_node: &mut RenderNode,
        table: &Table,
        s: &Slot,
        comps: &[ComposedParagraph],
        styles: &ResolvedStyleSet,
        at: &Place,
        area: &LayoutRect,
        base: f64,
    ) -> Option<()> {
        let cell = table.cells.get(s.cell)?;
        let px = |h: i32| hwpunit_to_px(h, self.dpi);
        let context = |pi: usize| -> Option<CellContext> {
            if let Some(e) = at.enclosing {
                let mut c = e.clone();
                if let Some(last) = c.path.last_mut() {
                    last.cell_index = s.cell;
                    last.cell_para_index = pi;
                    last.text_direction = cell.text_direction;
                }
                Some(c)
            } else {
                at.table_meta.map(|(hp, hc)| CellContext {
                    in_textbox: false,
                    parent_para_index: hp,
                    path: vec![CellPathEntry { control_index: hc, cell_index: s.cell, cell_para_index: pi, text_direction: cell.text_direction }],
                })
            }
        };
        let mut drawn: Vec<(usize, usize, f64)> = Vec::new();
        for it in s.items {
            let RuleCellItem::Line { para: pi, line: li, y } = *it else { continue };
            let para = cell.paragraphs.get(pi)?;
            let comp = comps.get(pi)?;
            let ps = styles.para_styles.get(comp.para_style_id as usize)?;
            let line_y = base + px(y);
            // 코어의 줄은 띠 조각을 묶은 한 줄이다
            let src = if para.line_segs.is_empty() { &para.rule_lines } else { &para.line_segs };
            let heads: Vec<usize> = (0..src.len()).filter(|&k| src[k].tag & (1 << 17) != 0).collect();
            let (first_seg, mut end_seg) = if heads.is_empty() {
                (li, li + 1)
            } else {
                (*heads.get(li)?, heads.get(li + 1).copied().unwrap_or(src.len()))
            };
            // 글에 강제 줄 나눔이 있는데 저장 줄이 모자란 문단은 끝 줄이 나머지를 그린다
            if end_seg >= src.len() {
                end_seg = comp.lines.len();
            }
            for seg in first_seg..end_seg.min(comp.lines.len()) {
                // 문단 위 간격은 코어 위치에 이미 들어 있다
                let numbered = if seg == 0 { self.apply_paragraph_numbering(Some(comp), para, styles, at.outline_numbering_id) } else { None };
                let start = if seg == 0 { line_y - ps.spacing_before } else { line_y };
                if seg == 0 {
                    self.reapply_snap_anchored_spacing_before.set(true);
                }
                self.layout_composed_paragraph(
                    tree,
                    cell_node,
                    numbered.as_ref().unwrap_or(comp),
                    styles,
                    area,
                    start,
                    seg,
                    seg + 1,
                    at.section_index,
                    pi,
                    context(pi),
                    true,
                    pi + 1 == cell.paragraphs.len(),
                    0.0,
                    None,
                    Some(para),
                    Some(at.bin_data_content),
                    None,
                );
                self.reapply_snap_anchored_spacing_before.set(false);
                drawn.push((pi, seg, line_y));
            }
        }
        // 글자처럼 취급 개체: 문단 그리기가 그림, 수식, 표, 양식을 줄 안에 놓고 도형은 자리만 적는다
        for (pi, para) in cell.paragraphs.iter().enumerate() {
            let Some(first) = drawn.iter().find(|d| d.0 == pi) else { continue };
            let comp = comps.get(pi)?;
            let ctx = context(pi);
            let mut inline_x = area.x;
            let mut tac_seq = 0usize;
            for (ci, ctrl) in para.controls.iter().enumerate() {
                if let Control::Table(nested) = ctrl {
                    if !nested.common.treat_as_char {
                        continue;
                    }
                    let seq = tac_seq;
                    tac_seq += 1;
                    if tree.get_inline_shape_position(at.section_index, pi, ci, ctx.as_ref()).is_some() {
                        continue;
                    }
                    // 줄을 차지하는 표: 표마다 한 줄이면 순서대로, 아니면 글자 위치의 줄이다
                    let line = comp.tac_controls.iter().find(|t| t.2 == ci).map_or(seq.min(comp.lines.len().saturating_sub(1)), |t| comp.lines.iter().rposition(|l| t.0 >= l.char_start).unwrap_or(0));
                    let Some(y) = drawn.iter().find(|d| d.0 == pi && d.1 == line).map(|d| d.2) else { continue };
                    let ps = styles.para_styles.get(comp.para_style_id as usize)?;
                    let nested_ctx = ctx.as_ref().map(|c| {
                        let mut c = c.clone();
                        c.path.push(CellPathEntry { control_index: ci, cell_index: 0, cell_para_index: 0, text_direction: 0 });
                        c
                    });
                    let meta = nested_ctx.as_ref().and_then(CellContext::nested_table_meta);
                    let om_l = px(nested.outer_margin_left as i32);
                    let om_r = px(nested.outer_margin_right as i32);
                    let w = px(nested.common.width as i32);
                    let room = (area.width - ps.margin_left - ps.margin_right - w - om_l - om_r).max(0.0);
                    let lead = match ps.alignment {
                        Alignment::Center | Alignment::Distribute => room / 2.0,
                        Alignment::Right => room,
                        _ => 0.0,
                    };
                    let x = area.x + ps.margin_left + lead + om_l;
                    let top = y + px(nested.outer_margin_top as i32);
                    self.layout_table(tree, cell_node, nested, at.section_index, styles, at.outline_numbering_id, area, top, at.bin_data_content, None, at.depth + 1, meta, ps.alignment, nested_ctx, 0.0, 0.0, Some(x), None, None, None, false, false, false);
                    continue;
                }
                let (common, is_shape) = match ctrl {
                    Control::Picture(p) if p.common.treat_as_char => (&p.common, false),
                    Control::Shape(x) if x.common().treat_as_char => (x.common(), true),
                    _ => continue,
                };
                let w = px(common.width as i32);
                let line = comp.tac_controls.iter().find(|t| t.2 == ci).map_or(0, |t| comp.lines.iter().rposition(|l| t.0 >= l.char_start).unwrap_or(0));
                let at_line = drawn.iter().find(|d| d.0 == pi && d.1 == line).map(|d| d.2);
                let placed = tree.get_inline_shape_position(at.section_index, pi, ci, ctx.as_ref());
                if is_shape {
                    let Control::Shape(shape) = ctrl else { continue };
                    let Some(y0) = at_line.or(placed.map(|p| p.1)).or(Some(first.2)) else { continue };
                    let (x, y) = placed.unwrap_or((inline_x, y0));
                    let shape_area = LayoutRect { x, y, width: w, height: area.height };
                    let meta = at.table_meta.map(|(hp, hc)| (at.section_index, hp, hc, s.cell, pi, ci));
                    self.layout_cell_shape(tree, cell_node, shape, &shape_area, y, Alignment::Left, styles, at.bin_data_content, false, meta);
                } else if placed.is_none() {
                    let Control::Picture(pic) = ctrl else { continue };
                    let Some(y) = at_line else { continue };
                    let h = px(common.height as i32);
                    let cw = w.min(area.width);
                    let ch = if w > 0.0 { h * (cw / w) } else { h };
                    let rect = LayoutRect { x: inline_x, y, width: cw, height: ch };
                    self.layout_picture(tree, cell_node, pic, &rect, at.bin_data_content, Alignment::Left, Some(at.section_index), ctx.as_ref().map(|c| c.parent_para_index), Some(ci), ctx.as_ref(), styles);
                }
                inline_x += w;
            }
            self.add_footnote_superscripts(tree, cell_node, para, styles);
        }
        // 떠 있는 개체
        for it in s.items {
            let RuleCellItem::Object { para: pi, control: ci, y, rows } = *it else { continue };
            let para = cell.paragraphs.get(pi)?;
            let ctx = context(pi);
            let top = base + px(y);
            match para.controls.get(ci)? {
                Control::Picture(pic) => {
                    let w = px(pic.common.width as i32);
                    let h = px(pic.common.height as i32);
                    let (bx, by, bw, bh) = self.current_body_area.get();
                    let body = LayoutRect { x: bx, y: by, width: bw, height: bh };
                    let (pw, ph) = tree.page_size();
                    let paper = LayoutRect { x: 0.0, y: 0.0, width: pw, height: ph };
                    let (x, oy) = self.compute_object_position(&pic.common, w, h, area, area, &body, &paper, top, Alignment::Left);
                    let py = if matches!(pic.common.vert_rel_to, VertRelTo::Para) { top + px(pic.common.margin.top as i32) } else { oy };
                    let mut flat = (**pic).clone();
                    flat.common.horizontal_offset = 0;
                    flat.common.vertical_offset = 0;
                    flat.common.horz_align = crate::model::shape::HorzAlign::Left;
                    flat.common.vert_align = ObjVertAlign::Top;
                    let rect = LayoutRect { x, y: py, width: w, height: h };
                    self.layout_picture(tree, cell_node, &flat, &rect, at.bin_data_content, Alignment::Left, Some(at.section_index), ctx.as_ref().map(|c| c.parent_para_index), Some(ci), ctx.as_ref(), styles);
                    if let Some(c) = pic.caption.as_ref().filter(|c| matches!(c.direction, CaptionDirection::Bottom) && !c.paragraphs.is_empty()) {
                        self.layout_caption(tree, cell_node, c, styles, area, x, w, py + h + px(c.spacing as i32), &mut self.auto_counter.borrow_mut(), at.bin_data_content, ctx.clone());
                    }
                }
                Control::Shape(shape) => {
                    let m = shape.common();
                    // 칸 도형 함수가 오프셋을 다시 더하므로 뺀 자리를 준다
                    let anchor = if matches!(m.vert_rel_to, VertRelTo::Para) {
                        top + px(m.margin.top as i32) - px(m.vertical_offset as i32)
                    } else {
                        area.y
                    };
                    let meta = at.table_meta.map(|(hp, hc)| (at.section_index, hp, hc, s.cell, pi, ci));
                    self.layout_cell_shape(tree, cell_node, shape, area, anchor, Alignment::Left, styles, at.bin_data_content, false, meta);
                }
                Control::Table(nested) => {
                    let nested_ctx = ctx.as_ref().map(|c| {
                        let mut c = c.clone();
                        c.path.push(CellPathEntry { control_index: ci, cell_index: 0, cell_para_index: 0, text_direction: 0 });
                        c
                    });
                    let meta = nested_ctx.as_ref().and_then(CellContext::nested_table_meta);
                    let n_rows = nested.row_count as usize;
                    let split = rows.filter(|v| *v != (0, n_rows)).map(|(a, b)| NestedTableSplit {
                        start_row: a,
                        end_row: b,
                        visible_height: 0.0,
                        flow_height: 0.0,
                        offset_within_start: 0.0,
                        content_offset: 0.0,
                        force_source_start_cut: false,
                        replay_terminal_boundary_unit: false,
                        terminal: b >= n_rows,
                        recursive_cut: None,
                    });
                    let rect = LayoutRect { x: area.x, y: top, width: area.width, height: (area.y + area.height - top).max(0.0) };
                    self.layout_table(tree, cell_node, nested, at.section_index, styles, at.outline_numbering_id, &rect, top, at.bin_data_content, None, at.depth + 1, meta, Alignment::Left, nested_ctx, 0.0, 0.0, None, split.as_ref(), None, None, false, false, false);
                }
                _ => {}
            }
        }
        Some(())
    }
}
