// ==== find ====
pub(crate) fn is_line_start_forbidden(ch: char) -> bool {
// ==== replace ====
#[path = "rule_break.rs"]
pub mod rule_break;
pub use rule_break::diag as rule_break_diag;

pub(crate) fn is_line_start_forbidden(ch: char) -> bool {
// ==== next ====
// [claude-hwpx rule-lead] 맨 앞 개체 줄
    let preserved = reflow_line_segs_inner(
// ==== replace ====
    if styles.rule_lines
        && preserve_prefix_for_edit.is_none()
        && !split_stale_cell_reflow
        && paragraph_box.is_usable()
        && rule_break::rule_reflow(para, paragraph_box.width_hwp(), paragraph_box.effective().start, styles)
    {
        claude_set_line_head_flags(para, styles);
        return false;
    }
// [claude-hwpx rule-lead] 맨 앞 개체 줄
    let preserved = reflow_line_segs_inner(
