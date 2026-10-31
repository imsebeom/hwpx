// ==== find ====
                                    self.layout_table(
                                        tree.frame_mut(),
                                        target_node,
                                        t,
                                        section_index,
                                        styles,
                                        0,
                                        &paper_area,
                                        0.0,
                                        bin_data_content,
                                        None,
                                        0,
                                        Some((pi, ci)),
// ==== replace ====
                                    // 글자처럼 취급 표는 바탕쪽 글 흐름 안에 놓인다
                                    let inline_flow = (t.common.treat_as_char && styles.rule_lines()).then(|| {
                                        let mut y = 0i32;
                                        for q in &mp.paragraphs[..pi] {
                                            for s in &q.line_segs {
                                                y += s.line_height + s.line_spacing;
                                            }
                                            let st = styles.para_styles.get(q.para_shape_id as usize);
                                            y += ((st.map_or(0.0, |s| s.spacing_before + s.spacing_after)) * 7200.0 / self.dpi).round() as i32;
                                        }
                                        body_area.y + hwpunit_to_px(y, self.dpi)
                                    });
                                    self.layout_table(
                                        tree.frame_mut(),
                                        target_node,
                                        t,
                                        section_index,
                                        styles,
                                        0,
                                        if inline_flow.is_some() { body_area } else { &paper_area },
                                        inline_flow.unwrap_or(0.0),
                                        bin_data_content,
                                        None,
                                        0,
                                        Some((pi, ci)),
