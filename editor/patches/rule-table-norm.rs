// ==== find ====
            let section = &self.document.sections[idx];
            let pd = &section.section_def.page_def;
            let body_area = PageAreas::from_page_def(pd).body_area;
// ==== replace ====
            // [claude-hwpx rule-table] HWPX 는 규칙 경로라 부동 이미지 스택 사본을 만들지 않는다
            if matches!(self.source_format, crate::parser::FileFormat::Hwpx) {
                out.push(None);
                continue;
            }
            let section = &self.document.sections[idx];
            let pd = &section.section_def.page_def;
            let body_area = PageAreas::from_page_def(pd).body_area;
// ==== next ====
            for c in &mut p.controls {
                if let crate::model::control::Control::Table(t) = c {
                    table(t, styles, dpi);
                }
            }
// ==== replace ====
            for c in &mut p.controls {
                use crate::model::control::Control;
                match c {
                    Control::Table(t) => table(t, styles, dpi),
                    // 머리말, 꼬리말 안 표도 칸 줄을 채운다
                    Control::Header(h) => {
                        for q in &mut h.paragraphs {
                            for k in &mut q.controls {
                                if let Control::Table(t) = k {
                                    table(t, styles, dpi);
                                }
                            }
                        }
                    }
                    Control::Footer(h) => {
                        for q in &mut h.paragraphs {
                            for k in &mut q.controls {
                                if let Control::Table(t) = k {
                                    table(t, styles, dpi);
                                }
                            }
                        }
                    }
                    _ => {}
                }
            }
