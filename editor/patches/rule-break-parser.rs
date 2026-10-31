// ==== find ====
    if cell.paragraphs.is_empty() {
        cell.paragraphs.push(Paragraph::new_empty());
// ==== replace ====
    for p in &mut cell.paragraphs {
        p.rule_squeeze = cell.line_wrap == 1;
    }
    if cell.paragraphs.is_empty() {
        cell.paragraphs.push(Paragraph::new_empty());
