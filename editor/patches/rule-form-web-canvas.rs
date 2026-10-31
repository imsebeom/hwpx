// ==== find ====
                    let font_size = (h * 0.7).min(12.0).max(8.0);
                    self.ctx.set_font(&format!("{}px sans-serif", font_size));
                    self.ctx.set_fill_style_str(&form.fore_color);
                    self.ctx.set_text_baseline("middle");
                    let _ = self
                        .ctx
                        .fill_text(caption.as_ref(), x + box_size + 4.0, y + h / 2.0);
// ==== replace ====
                    let rule = super::render_tree::form_box_baseline(form, y, w, h);
                    let font_size = rule.as_ref().map_or((h * 0.7).min(12.0).max(8.0), |r| r.2);
                    let family = rule.as_ref().map_or("sans-serif".to_string(), |r| format!("'{}',sans-serif", r.3));
                    self.ctx.set_font(&format!("{}px {}", font_size, family));
                    self.ctx.set_fill_style_str(&form.fore_color);
                    self.ctx.set_text_baseline(if rule.is_some() { "alphabetic" } else { "middle" });
                    let _ = self
                        .ctx
                        .fill_text(caption.as_ref(), x + box_size + 4.0, rule.as_ref().map_or(y + h / 2.0, |r| r.1));
// ==== next ====
                    let font_size = (h * 0.7).min(12.0).max(8.0);
                    self.ctx.set_font(&format!("{}px sans-serif", font_size));
                    self.ctx.set_fill_style_str(&form.fore_color);
                    self.ctx.set_text_baseline("middle");
                    let _ = self
                        .ctx
                        .fill_text(caption.as_ref(), x + r * 2.0 + 4.0, y + h / 2.0);
// ==== replace ====
                    let rule = super::render_tree::form_box_baseline(form, y, w, h);
                    let font_size = rule.as_ref().map_or((h * 0.7).min(12.0).max(8.0), |r| r.2);
                    let family = rule.as_ref().map_or("sans-serif".to_string(), |r| format!("'{}',sans-serif", r.3));
                    self.ctx.set_font(&format!("{}px {}", font_size, family));
                    self.ctx.set_fill_style_str(&form.fore_color);
                    self.ctx.set_text_baseline(if rule.is_some() { "alphabetic" } else { "middle" });
                    let _ = self
                        .ctx
                        .fill_text(caption.as_ref(), x + r * 2.0 + 4.0, rule.as_ref().map_or(y + h / 2.0, |r| r.1));
