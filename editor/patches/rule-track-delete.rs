// ==== find ====
    let mut text = String::new();
    let mut tab_ext_buf: Vec<[u16; 7]> = Vec::new();
    let mut saw_nb_space_element = false;
    let mut buf = Vec::new();

    loop {
        match reader.read_event_into(&mut buf) {
            Ok(Event::Text(ref t)) => {
                text.push_str(t.as_ref());
            }
// ==== replace ====
    let mut text = String::new();
    let mut tab_ext_buf: Vec<[u16; 7]> = Vec::new();
    let mut saw_nb_space_element = false;
    let mut buf = Vec::new();

    loop {
        match reader.read_event_into(&mut buf) {
            Ok(Event::Text(_)) | Ok(Event::CData(_)) | Ok(Event::GeneralRef(_)) if TRACK_DELETED.with(|d| d.get().0) => {}
            Ok(Event::Text(ref t)) => {
                text.push_str(t.as_ref());
            }
// ==== next ====
            Ok(Event::Empty(ref ce)) => {
                let cname = ce.name();
                let local = local_name(cname.as_ref());
                match local {
                    b"lineBreak" | b"columnBreak" => text.push('\n'),
// ==== replace ====
            Ok(Event::Empty(ref ce)) => {
                let cname = ce.name();
                let local = local_name(cname.as_ref());
                if local == b"deleteBegin" {
                    TRACK_DELETED.with(|d| d.set((true, true)));
                    continue;
                }
                if local == b"deleteEnd" {
                    TRACK_DELETED.with(|d| d.set((false, d.get().1)));
                    continue;
                }
                if TRACK_DELETED.with(|d| d.get().0) {
                    continue;
                }
                match local {
                    b"lineBreak" | b"columnBreak" => text.push('\n'),
// ==== next ====
    para.text = visual_text;
    para.char_offsets = char_offsets;
// ==== replace ====
    // 지운 글을 뺐으니 저장 줄의 글 위치가 안 맞는다. 줄을 다시 나눈다
    if TRACK_DELETED.with(|d| d.replace((d.get().0, false)).1) {
        para.line_segs.clear();
    }
    para.text = visual_text;
    para.char_offsets = char_offsets;
// ==== next ====
fn parse_lineseg_element(e: &quick_xml::events::BytesStart) -> LineSeg {
// ==== replace ====
thread_local! {
    /// 변경 추적으로 지운 글 안인가, 이 문단에 지운 글이 있었는가
    static TRACK_DELETED: std::cell::Cell<(bool, bool)> = const { std::cell::Cell::new((false, false)) };
}

fn parse_lineseg_element(e: &quick_xml::events::BytesStart) -> LineSeg {
