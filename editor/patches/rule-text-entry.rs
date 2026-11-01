// ==== find ====
        wrap_anchor: Option<&crate::renderer::pagination::WrapAnchorRef>,
    ) -> f64 {
        let mut y = y_start;
        let end = end_line.min(composed.lines.len());
// ==== replace ====
        wrap_anchor: Option<&crate::renderer::pagination::WrapAnchorRef>,
    ) -> f64 {
        if wrap_anchor.is_none() && first_line_x_offset == 0.0 {
            if let Some(p) = para {
                if let Some(y) = self.rule_text_lines(tree, col_node, p, composed, styles, col_area, y_start, start_line, end_line, section_index, para_index, cell_ctx.as_ref()) {
                    return y;
                }
            }
        }
        let mut y = y_start;
        let end = end_line.min(composed.lines.len());
// ==== next ====
fn numbering_marker_text_style(
// ==== replace ====
pub(super) fn numbering_marker_text_style(
