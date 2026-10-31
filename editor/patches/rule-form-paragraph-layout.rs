// ==== find ====
pub(crate) fn form_color_to_css(color: u32) -> String {
// ==== replace ====
/// 양식 글자 모양의 크기(px)와 글꼴. 문맥을 따르면 문단 첫 글자 모양
pub(crate) fn form_caption_font(f: &crate::model::control::FormObject, p: &Paragraph, styles: &ResolvedStyleSet) -> Option<(f64, String)> {
    let follow = f.properties.get("FollowContext").is_some_and(|v| v == "1");
    let own = f.properties.get("CharShapeID").and_then(|v| v.parse::<usize>().ok()).filter(|_| !follow);
    let id = own.or_else(|| p.char_shapes.first().map(|c| c.char_shape_id as usize))?;
    styles.char_styles.get(id).map(|c| (c.font_size, c.font_family.clone()))
}

pub(crate) fn form_color_to_css(color: u32) -> String {
// ==== next ====
                                control_index: tac_ci,
                                name: f.name.clone(),
                                cell_location,
                            }),
// ==== replace ====
                                control_index: tac_ci,
                                name: f.name.clone(),
                                cell_location,
                                caption_font: form_caption_font(f, p, styles),
                            }),
// ==== next ====
                                    control_index: tac_ci,
                                    name: f.name.clone(),
                                    cell_location,
                                }),
// ==== replace ====
                                    control_index: tac_ci,
                                    name: f.name.clone(),
                                    cell_location,
                                    caption_font: form_caption_font(f, p, styles),
                                }),
// ==== next ====
    fn place_empty_line_tac_forms(
        &self,
// ==== replace ====
    fn place_empty_line_tac_forms(
        &self,
        styles: &ResolvedStyleSet,
// ==== next ====
self.place_empty_line_tac_forms(
// ==== replace ====
self.place_empty_line_tac_forms(
                styles,
