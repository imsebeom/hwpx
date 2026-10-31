// ==== find ====

fn claude_hancom_advance_units(ch: char, style: &TextStyle)
// ==== replace ====

pub(crate) fn claude_hancom_advance_units(ch: char, style: &TextStyle)
// ==== next ====
/// 줄 나눔용 전진 폭(px). 4 HWPUNIT 의 배수라 HWPUNIT 로 되돌리면 정수가 된다.
// ==== replace ====
/// 글꼴 표의 전진 폭과 EM. 표에 없으면 None
pub(crate) fn claude_font_advance_em(ch: char, style: &TextStyle) -> Option<(i64, i64)> {
    let chars = [ch];
    let cluster_len = build_cluster_len(&chars);
    let decision = char_width_decision(&chars, &cluster_len, 0, style);
    match (decision.width_source, decision.metric) {
        ("embeddedMetric", Some(lookup)) => lookup.metric.get_width(ch).map(|w| (i64::from(w), i64::from(lookup.metric.em_size))),
        _ => None,
    }
}

/// 줄 나눔용 전진 폭(px). 4 HWPUNIT 의 배수라 HWPUNIT 로 되돌리면 정수가 된다.
