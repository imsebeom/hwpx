// ==== find ====
                let box_size = (h * 0.7).min(13.0);
                let box_y = y + (h - box_size) / 2.0;
                let box_x = x + 2.0;
// ==== replace ====
                let rule = form_box_baseline(form, y, w, h);
                let box_size = rule.as_ref().map_or((h * 0.7).min(13.0), |r| r.0);
                let box_y = y + (h - box_size) / 2.0;
                let box_x = if rule.is_some() { x } else { x + 2.0 };
// ==== next ====
                    let text_x = box_x + box_size + 3.0;
                    let font_size = (h * 0.55).min(12.0).max(7.0);
                    self.output.push_str(&format!(
                        "<text x=\"{}\" y=\"{}\" font-size=\"{:.1}\" fill=\"{}\" dominant-baseline=\"central\" font-family=\"'맑은 고딕',sans-serif\">{}</text>\n",
                        text_x, y + h / 2.0, font_size, form.fore_color, escape_xml(caption.as_ref())));
// ==== replace ====
                    let text_x = box_x + box_size + 3.0;
                    let font_size = (h * 0.55).min(12.0).max(7.0);
                    if let Some(rule) = &rule {
                        self.output.push_str(&format!(
                            "<text x=\"{}\" y=\"{}\" font-size=\"{:.1}\" fill=\"{}\" font-family=\"'{}',sans-serif\">{}</text>\n",
                            text_x, rule.1, rule.2, form.fore_color, escape_xml(&rule.3), escape_xml(caption.as_ref())));
                    } else {
                        self.output.push_str(&format!(
                        "<text x=\"{}\" y=\"{}\" font-size=\"{:.1}\" fill=\"{}\" dominant-baseline=\"central\" font-family=\"'맑은 고딕',sans-serif\">{}</text>\n",
                        text_x, y + h / 2.0, font_size, form.fore_color, escape_xml(caption.as_ref())));
                    }
// ==== next ====
                    let text_x = cx + r + 3.0;
                    let font_size = (h * 0.55).min(12.0).max(7.0);
                    self.output.push_str(&format!(
                        "<text x=\"{}\" y=\"{}\" font-size=\"{:.1}\" fill=\"{}\" dominant-baseline=\"central\" font-family=\"'맑은 고딕',sans-serif\">{}</text>\n",
                        text_x, y + h / 2.0, font_size, form.fore_color, escape_xml(caption.as_ref())));
// ==== replace ====
                    let text_x = cx + r + 3.0;
                    let font_size = (h * 0.55).min(12.0).max(7.0);
                    let rule = form_box_baseline(form, y, w, h);
                    if let Some(rule) = &rule {
                        self.output.push_str(&format!(
                            "<text x=\"{}\" y=\"{}\" font-size=\"{:.1}\" fill=\"{}\" font-family=\"'{}',sans-serif\">{}</text>\n",
                            text_x, rule.1, rule.2, form.fore_color, escape_xml(&rule.3), escape_xml(caption.as_ref())));
                    } else {
                        self.output.push_str(&format!(
                        "<text x=\"{}\" y=\"{}\" font-size=\"{:.1}\" fill=\"{}\" dominant-baseline=\"central\" font-family=\"'맑은 고딕',sans-serif\">{}</text>\n",
                        text_x, y + h / 2.0, font_size, form.fore_color, escape_xml(caption.as_ref())));
                    }
// ==== next ====
FormObjectNode, ImageNode,
// ==== replace ====
FormObjectNode, form_box_baseline, ImageNode,
