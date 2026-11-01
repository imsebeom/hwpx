// ==== find ====
                fill(p, bx, &self.styles, dpi);
            }
        }
    }

    /// 쪽수가 규칙과 같은
// ==== replace ====
                fill(p, bx, &self.styles, dpi);
            }
        }
        // 폭이 다른 단이 있는 구역은 줄을 놓이는 단 폭으로 다시 나눈다
        if self.styles.rule_lines() {
            for si in 0..self.document.sections.len() {
                let unequal = self.document.sections[si].paragraphs.iter().any(|p| p.controls.iter().any(|c| matches!(c, crate::model::control::Control::ColumnDef(d) if !d.same_width && d.column_count > 1)));
                if unequal {
                    crate::renderer::rule_flow::fit_lines_to_columns(&mut self.document, si, &self.styles);
                    self.recompose_section(si);
                }
            }
        }
    }

    /// 쪽수가 규칙과 같은
