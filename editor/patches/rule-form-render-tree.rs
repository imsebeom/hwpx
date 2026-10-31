// ==== find ====
    /// 양식 개체 이름
    pub name: String,
// ==== replace ====
    /// 양식 개체 이름
    pub name: String,
    /// 양식 글자 모양의 크기(px)와 글꼴
    #[serde(skip)]
    pub caption_font: Option<(f64, String)>,
// ==== next ====
#[derive(Debug, Clone, Serialize)]
pub struct FormObjectNode {
// ==== replace ====
/// 체크 상자 칸 크기(px)와 글 기준선 y(px). 글꼴을 모르면 None
pub(crate) fn form_box_baseline(form: &FormObjectNode, y: f64, w: f64, h: f64) -> Option<(f64, f64, f64, String)> {
    let (size, family) = form.caption_font.clone()?;
    let hu = (size * 75.0).round() as i64;
    let v = hu * 975 / 1000;
    let v = if hu >= 1000 { v / 10 + 975 } else { v }.max(487);
    let side = (v as f64 / 75.0).min(w).min(h);
    let [asc, desc, _] = crate::renderer::font_metrics_data::claude_font_vm(&family).unwrap_or([0.85, 0.15, 0.0]);
    Some((side, y + h / 2.0 + (asc - desc) / 2.0 * size, size, family))
}

#[derive(Debug, Clone, Serialize)]
pub struct FormObjectNode {
