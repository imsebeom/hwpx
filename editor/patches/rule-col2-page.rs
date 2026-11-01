// ==== find ====
        let (effective_left, effective_right) =
            if page_def.binding == BindingMethod::DuplexSided && is_even_page {
                (
                    page_def.margin_right,
                    page_def.margin_left.saturating_add(page_def.margin_gutter),
                )
            } else {
// ==== replace ====
        // 위로 넘기기: 제본은 좌우가 아니라 위아래다. 홀수 쪽 위, 짝수 쪽 아래(사본 g2, g5)
        let top_flip = page_def.binding == BindingMethod::TopFlip;
        let (effective_left, effective_right) =
            if top_flip {
                (page_def.margin_left, page_def.margin_right)
            } else if page_def.binding == BindingMethod::DuplexSided && is_even_page {
                (
                    page_def.margin_right,
                    page_def.margin_left.saturating_add(page_def.margin_gutter),
                )
            } else {
// ==== next ====
        let mut content_top = page_def.margin_header.saturating_add(page_def.margin_top);
// ==== replace ====
        let mut content_top = page_def.margin_header.saturating_add(page_def.margin_top);
        if top_flip && !is_even_page {
            content_top = content_top.saturating_add(page_def.margin_gutter);
        }
// ==== next ====
        let mut content_bottom = page_height
            .saturating_sub(page_def.margin_footer)
            .saturating_sub(page_def.margin_bottom);
// ==== replace ====
        let mut content_bottom = page_height
            .saturating_sub(page_def.margin_footer)
            .saturating_sub(page_def.margin_bottom);
        if top_flip && is_even_page {
            content_bottom = content_bottom.saturating_sub(page_def.margin_gutter);
        }
