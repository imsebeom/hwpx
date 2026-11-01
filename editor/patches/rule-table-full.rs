// ==== find ====
        physical_outer_box_paint_inset: bool,
    ) -> f64 {
        if table.cells.is_empty() {
// ==== replace ====
        physical_outer_box_paint_inset: bool,
    ) -> f64 {
        // [claude-hwpx rule-table] 표는 규칙 빌더로 그린다
        if !table.cells.is_empty() && nested_split.is_none_or(|s| s.recursive_cut.is_none()) {
            if let Some(y) = self.rule_table_enter(tree, col_node, table, section_index, styles, outline_numbering_id, col_area, y_start, bin_data_content, depth, table_meta, host_alignment, enclosing_cell_ctx.as_ref(), host_margin_left, host_margin_right, inline_x_override, para_y, allow_para_top_bleed, physical_outer_box_paint_inset, nested_split.map(|s| (s.start_row, s.end_row))) {
                return y;
            }
        }
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB {} old split={}", if depth == 0 { "full" } else { "nested" }, nested_split.is_some());
        }
        if table.cells.is_empty() {
// ==== next ====
    fn compute_table_y_position(
// ==== replace ====
    pub(crate) fn compute_table_y_position(
// ==== next ====

fn border_style_has_center_line_only(
// ==== replace ====

pub(super) fn border_style_has_center_line_only(
// ==== next ====

fn mark_cellzone_diagonal_origin_coverage(
// ==== replace ====

pub(super) fn mark_cellzone_diagonal_origin_coverage(
// ==== next ====

fn cell_span_has_cellzone_diagonal(
// ==== replace ====

pub(super) fn cell_span_has_cellzone_diagonal(
// ==== next ====

fn cellzone_diagonal_fully_overridden_by_cells(
// ==== replace ====

pub(super) fn cellzone_diagonal_fully_overridden_by_cells(
