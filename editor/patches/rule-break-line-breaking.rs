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
    let (rule_w, rule_s) = if paragraph_box.width_hwp() < 1440 { (1440, 0) } else { (paragraph_box.width_hwp(), paragraph_box.effective().start) };
    if styles.rule_lines()
        && preserve_prefix_for_edit.is_none()
        && !split_stale_cell_reflow
        && rule_break::rule_reflow(para, rule_w, rule_s, styles)
    {
        claude_set_line_head_flags(para, styles);
        return false;
    }
// [claude-hwpx rule-lead] 맨 앞 개체 줄
    let preserved = reflow_line_segs_inner(
