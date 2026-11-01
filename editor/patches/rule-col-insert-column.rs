// ==== find ====
        let table = self.get_table_mut(section_idx, parent_para_idx, control_idx)?;
        table
            .insert_column(col_idx, right)
            .map_err(|e| HwpError::RenderError(e))?;
        table.dirty = true;
        let row_count = table.row_count;
        let col_count = table.col_count;

// ==== replace ====
        let table = self.get_table_mut(section_idx, parent_para_idx, control_idx)?;
        // 새 열을 걸치는 병합 칸은 폭이 늘어 줄을 다시 나눈다(열 삭제와 같다)
        let target = if right { col_idx + 1 } else { col_idx };
        let widened: Vec<(u16, u16)> = table.cells.iter().filter(|c| c.col < target && c.col + c.col_span > target).map(|c| (c.row, c.col)).collect();
        table
            .insert_column(col_idx, right)
            .map_err(|e| HwpError::RenderError(e))?;
        table.dirty = true;
        let row_count = table.row_count;
        let col_count = table.col_count;
        let widened_paras: Vec<(usize, usize)> = table.cells.iter().enumerate().filter(|(_, c)| widened.contains(&(c.row, c.col))).map(|(ci, c)| (ci, c.paragraphs.len())).collect();

// ==== next ====
        self.recompose_section(section_idx);
        self.paginate_if_needed();

        self.event_log.push(DocumentEvent::TableColumnInserted {

// ==== replace ====
        self.recompose_section(section_idx);
        self.paginate_if_needed();

        if !widened_paras.is_empty() {
            self.reflow_table_cell_paragraphs(section_idx, parent_para_idx, control_idx, &widened_paras);
            self.mark_section_dirty(section_idx);
            self.paginate_if_needed();
        }
        self.event_log.push(DocumentEvent::TableColumnInserted {

