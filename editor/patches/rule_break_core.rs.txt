//! 줄 나눔 규칙 코어. 글자 폭과 단어, 빈칸 재기, 되돌림을 한 경로로 한다.
use super::*;
use crate::model::style::LineSpacingType;
use crate::renderer::style_resolver::ResolvedParaStyle;
use crate::renderer::layout::text_measurement::claude_hancom_advance_units;

const MIN_STRIP: i64 = 1440;

#[derive(Clone, Debug)]
pub(crate) struct Item {
    pub ch: char,
    pub pos: u32,
    pub object: bool,
    /// 개체 컨트롤 번호
    pub ctrl: usize,
    pub zero: bool,
    pub width: i64,
    pub spacing: i64,
}

fn is_space(ch: char) -> bool {
    matches!(ch, ' ' | '\u{3000}' | '\u{2000}'..='\u{200A}' | '\u{200B}' | '\r' | '\n' | '\t' | '\u{1F}')
}

fn is_latin_unit(it: &Item) -> bool {
    if it.object || it.zero {
        return false;
    }
    let c = it.ch;
    (c as u32 > 0x20 && (c.is_ascii() || detect_lang_category(c) == 1))
        || matches!(c, '\u{1E}' | '\u{18}' | '\u{A0}' | '\u{FEFF}' | '\u{2011}')
}

/// 글자 폭(HWPUNIT, 항상 4의 배수)과 자간
fn char_width(ch: char, style_id: u32, lang: usize, styles: &ResolvedStyleSet) -> (i64, i64) {
    let ts = resolved_to_text_style(styles, style_id, lang);
    if ch == ' ' && !ts.use_font_space {
        let han = resolved_to_text_style(styles, style_id, 0);
        let h = (han.font_size * 75.0).round() as i64;
        let w = 4 * ((h / 8) as f64 * han.ratio + 1e-6).floor() as i64;
        let pct = if ts.font_size > 0.0 { ts.letter_spacing / ts.font_size * 100.0 } else { 0.0 };
        return (w, 4 * mul_div(w / 4, pct.round() as i64, 100));
    }
    let units = claude_hancom_advance_units(ch, &ts);
    let h4 = ((ts.font_size * 75.0).round() as i64) / 4;
    let glyph = match crate::renderer::layout::text_measurement::claude_font_advance_em(ch, &ts) {
        Some((adv, em)) if em > 0 && (ts.ratio - 1.0).abs() < 1e-9 => Some(4 * mul_div(h4, adv, em)),
        Some((adv, em)) if em > 0 => Some(4 * (h4 as f64 * adv as f64 * ts.ratio / em as f64 + 1e-6).floor() as i64),
        _ => None,
    };
    match units {
        Some((g, _)) => {
            let w = glyph.unwrap_or(g * 4);
            let w = if w == 0 && !matches!(ch, '\u{200B}' | '\u{200C}' | '\u{200E}' | '\u{200F}') { h4 * 4 } else { w };
            let pct = if ts.font_size > 0.0 { ts.letter_spacing / ts.font_size * 100.0 } else { 0.0 };
            (w, 4 * mul_div(w / 4, pct.round() as i64, 100))
        }
        None => {
            let px = crate::renderer::layout::text_measurement::estimate_text_width_unrounded(&ch.to_string(), &ts);
            ((px * 75.0).round() as i64, 0)
        }
    }
}

fn mul_div(a: i64, b: i64, c: i64) -> i64 {
    let m = a * b;
    if m >= 0 { (m + c / 2) / c } else { (m - c / 2) / c }
}

/// 문단을 글자와 컨트롤이 든 낱개 목록으로 편다
pub(crate) fn items(para: &Paragraph, styles: &ResolvedStyleSet) -> Vec<Item> {
    let chars: Vec<char> = para.text.chars().collect();
    let ctrl_at = para.control_text_positions();
    let mut out = Vec::with_capacity(chars.len() + ctrl_at.len());
    let mut lang = 0;
    let mut pos = 0u32;
    for i in 0..=chars.len() {
        let char_pos = para.char_offsets.get(i).copied();
        let mut at = Vec::new();
        for (k, c) in para.controls.iter().enumerate() {
            if ctrl_at.get(k) == Some(&i) || (i == chars.len() && ctrl_at.get(k).is_some_and(|&q| q > i)) {
                at.push((k, c));
            }
        }
        if let Some(p) = char_pos {
            pos = p.saturating_sub(at.len() as u32 * 8);
        }
        for (k, c) in at {
            let size = inline_control_size_hwp(c);
            out.push(Item {
                ch: '\u{B}',
                pos,
                ctrl: k,
                object: size.is_some(),
                zero: size.is_none(),
                width: size.map_or(0, |s| s.0 as i64),
                spacing: 0,
            });
            pos += 8;
        }
        if i == chars.len() {
            break;
        }
        let ch = chars[i];
        let start = char_pos.unwrap_or(pos);
        let sid = find_active_char_shape(&para.char_shapes, start);
        if !is_lang_neutral(ch) {
            lang = detect_lang_category(ch);
        }
        let (width, spacing) = char_width(ch, sid, lang, styles);
        out.push(Item { ch, pos: start, ctrl: usize::MAX, object: false, zero: false, width, spacing });
        pos = start + ch.len_utf16() as u32;
    }
    out.push(Item { ch: '\r', pos, ctrl: usize::MAX, object: false, zero: false, width: 0, spacing: 0 });
    out
}

const NO_LINE_START: &str = "!%),.:;>?]^`}~°·〉》」』】〕〗〙〛・！％），．：；＞？］＾｀｝～･ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ、。〃々ー゛゜ゝゞヽヾ’”․‥…‰‱′″‴‵‶‷℃℉\u{4}\u{11}";
const NO_LINE_END: &str = "(<[\\{§‘“〈《「『【〔〖〘〚＄（＜［＼｛￠￡￥￦$¢£¤¥৲৳฿₠₡₢₣₤₥₦₧₨₩₪₫€\u{3}";

fn backtrack(it: &[Item], p: usize, start: usize, latin_unit: u8, word_unit: u8) -> usize {
    let mut q = p;
    let latin = is_latin_unit(&it[p]);
    if latin && latin_unit == 2 || !latin && word_unit == 1 {
        // 그 자리에서 끊는다
    } else if latin && word_unit == 1 {
        while q > start && is_latin_unit(&it[q - 1]) {
            q -= 1;
        }
    } else {
        while q > start && !is_space(it[q - 1].ch) && !(latin_unit != 0 && is_latin_unit(&it[q - 1])) {
            q -= 1;
        }
    }
    if q == start {
        q = p;
    }
    if latin_unit == 2 || word_unit == 1 {
        let mut left = 2;
        while left > 0
            && q > start + 1
            && it[q - 1].width + it[q - 1].spacing != 0
            && (NO_LINE_END.contains(it[q - 1].ch) || NO_LINE_START.contains(it[q].ch))
        {
            q -= 1;
            left -= 1;
        }
    }
    q
}

pub(crate) struct Input {
    pub width: i64,
    pub indent: i64,
    pub head: i64,
    pub condense: i64,
    pub latin_unit: u8,
    pub word_unit: u8,
    pub squeeze: bool,
    pub tabs: Vec<(i64, u8)>,
    pub default_tab: i64,
    pub auto_right: bool,
    pub strip_start: i64,
    pub per_line: Vec<i64>,
}

/// 줄의 왼쪽에서 빠지는 폭(들여쓰기, 머리)
fn line_offset(a: &Input, line: usize) -> i64 {
    let ind = if a.indent > 0 {
        if line == 0 { a.indent } else { 0 }
    } else if line == 0 {
        0
    } else {
        -a.indent
    };
    let ind = if a.width - ind < MIN_STRIP { 0 } else { ind };
    ind + if line == 0 { a.head } else { 0 }
}

/// 탭이 찾은 정지 위치와 종류(0 왼쪽, 1 오른쪽, 2 가운데, 3 소수점)
fn tab_stop(x: i64, a: &Input) -> (i64, u8) {
    let x = x + a.strip_start;
    a.tabs
        .iter()
        .find(|t| t.0 > x)
        .copied()
        .or(if a.auto_right && a.strip_start + a.width > x { Some((a.strip_start + a.width, 1)) } else { None })
        .unwrap_or_else(|| {
            let d = a.default_tab.max(1);
            ((x / d + 1) * d, 0)
        })
}

/// 대기 탭의 폭: 탭 뒤 내용 폭으로 정한다
fn pending_gap(stop: (i64, u8), from_x: i64, content: i64, a: &Input) -> i64 {
    let w = stop.0 - from_x - a.strip_start;
    (w - if stop.1 == 2 { content / 2 } else { content }).max(0)
}

/// 줄 시작 낱개 번호들
pub(crate) fn break_items(it: &[Item], a: &Input) -> Vec<usize> {
    let mut lines = vec![0usize];
    let mut i = 0;
    let n = it.len();
    let mut acc = 0i64;
    let mut sum = 0i64;
    let mut pending: Option<((i64, u8), i64, i64)> = None;
    let mut started = false;
    let mut start = 0;
    while i < n {
        let off = line_offset(a, lines.len() - 1);
        let w = a.line_width(lines.len() - 1) - off;
        if is_space(it[i].ch) && !it[i].object && !it[i].zero {
            let mut k = 0;
            let mut full = false;
            let mut forced = false;
            while i < n && !it[i].object && !it[i].zero && is_space(it[i].ch) {
                let c = it[i].ch;
                if c == '\r' && i + 1 == n {
                    i += 1;
                    k = 99;
                    break;
                }
                if c == '\r' || c == '\n' {
                    i += 1;
                    full = true;
                    forced = true;
                    break;
                }
                if !full && (acc < w || a.squeeze) {
                    let mut width = it[i].width;
                    if c == '\t' {
                        if let Some((stop, x0, a0)) = pending.take() {
                            acc += pending_gap(stop, x0, acc - a0, a);
                        }
                        let stop = tab_stop(off + acc, a);
                        if stop.1 == 0 {
                            width = (stop.0 - a.strip_start - off - acc).max(0);
                        } else {
                            pending = Some((stop, off + acc, acc));
                            width = 0;
                        }
                    }
                    acc += width + it[i].spacing;
                    if c == '\t' {
                        sum = 0;
                    } else if started && (c == ' ' || c == '\u{3000}') {
                        sum += width;
                    }
                    i += 1;
                    k += 1;
                    continue;
                }
                full = true;
                if it[i..].iter().all(|x| !x.object && !x.zero && matches!(x.ch, ' ' | '\u{3000}' | '\r')) {
                    i = n;
                    break;
                }
                if c == '\t' || c == '\u{1F}' || k >= 2 {
                    break;
                }
                i += 1;
                k += 1;
            }
            if full {
                if forced || i + 1 < n || (i < n && it[i].ch != '\r') {
                    lines.push(i);
                }
                start = i;
                acc = 0;
                sum = 0;
                pending = None;
                started = false;
            }
            continue;
        }
        let wp = w + sum * a.condense / 100;
        loop {
            let v = it[i].width;
            if !a.squeeze && acc >= 1 && i != start && acc + v > wp {
                let q = backtrack(it, i, start, a.latin_unit, a.word_unit);
                lines.push(q);
                start = q;
                i = q;
                acc = 0;
                sum = 0;
                pending = None;
                started = false;
                break;
            }
            acc += v + it[i].spacing;
            started = true;
            i += 1;
            if i >= n || (is_space(it[i].ch) && !it[i].object && !it[i].zero) {
                break;
            }
        }
    }
    lines
}

impl Input {
    /// 줄마다 놓이는 단 폭. 없으면 문단 폭
    fn line_width(&self, line: usize) -> i64 {
        self.per_line.get(line).or(self.per_line.last()).copied().unwrap_or(self.width)
    }
}

pub(crate) fn input(para: &Paragraph, ps: &ResolvedParaStyle, styles: &ResolvedStyleSet, width: i64, strip_start: i64) -> Input {
    let (head_w, head_auto) = claude_number_head_hwp(para, styles)
        .or_else(|| claude_bullet_head_hwp(para, styles))
        .map_or((0, false), |(w, auto)| (w as i64, auto));
    Input {
        width,
        indent: (ps.indent * 75.0).round() as i64 - if head_auto { head_w } else { 0 },
        head: head_w,
        condense: ps.condense_min_space as i64,
        latin_unit: ps.english_break_unit,
        word_unit: ps.korean_break_unit,
        squeeze: ps.line_wrap_squeeze || para.rule_squeeze,
        tabs: ps.tab_stops.iter().map(|t| ((t.position * 75.0).round() as i64, t.tab_type)).collect(),
        default_tab: (ps.default_tab_width * 75.0).round() as i64,
        auto_right: ps.auto_tab_right,
        strip_start,
        per_line: Vec::new(),
    }
}

/// 글자 낱개만(컨트롤과 문단 끝 제외)
pub(crate) fn char_items(it: &[Item]) -> Vec<&Item> {
    let end = it.len().saturating_sub(1);
    it[..end].iter().filter(|x| !x.object && !x.zero).collect()
}

/// 줄 글자의 (폭, 자간, 빈칸, 탭). 왼쪽 탭은 바로, 나머지 탭은 뒤 내용으로 폭을 정한다
pub(crate) fn line_widths(line: &[&Item], a: &Input, off: i64) -> Vec<(i64, i64, bool, bool)> {
    let mut out: Vec<(i64, i64, bool, bool)> = Vec::with_capacity(line.len());
    let mut acc = 0i64;
    let mut pending: Option<(usize, (i64, u8), i64, i64)> = None;
    for x in line {
        if x.ch == '\t' {
            if let Some((k, stop, x0, a0)) = pending.take() {
                let gap = pending_gap(stop, x0, acc - a0, a);
                out[k].0 = gap;
                acc += gap;
            }
            let stop = tab_stop(off + acc, a);
            if stop.1 == 0 {
                let w = (stop.0 - a.strip_start - off - acc).max(0);
                out.push((w, 0, false, true));
                acc += w;
            } else {
                pending = Some((out.len(), stop, off + acc, acc));
                out.push((0, 0, false, true));
            }
            continue;
        }
        out.push((x.width, x.spacing, matches!(x.ch, ' ' | '\u{3000}'), false));
        acc += x.width + x.spacing;
    }
    if let Some((k, stop, x0, a0)) = pending {
        out[k].0 = pending_gap(stop, x0, acc - a0, a);
    }
    out
}

/// 줄의 왼쪽에서 빠지는 폭(그리기용)
pub(crate) fn line_offset_for(para: &Paragraph, ps: &ResolvedParaStyle, styles: &ResolvedStyleSet, width: i64, line: usize) -> i64 {
    line_offset(&input(para, ps, styles, width, 0), line)
}

/// 줄 시작과 줄 치수를 규칙으로 만든다. 글꼴 줄 높이 문단은 false
pub(crate) fn rule_reflow(para: &mut Paragraph, width: i32, start: i32, styles: &ResolvedStyleSet) -> bool {
    rule_reflow_lines(para, width, start, &[], styles)
}

/// 줄마다 폭이 다를 때(다른 폭 단을 넘어가는 문단). per_line 이 비면 모두 width
pub(crate) fn rule_reflow_lines(para: &mut Paragraph, width: i32, start: i32, per_line: &[i64], styles: &ResolvedStyleSet) -> bool {
    let Some(ps) = styles.para_styles.get(para.para_shape_id as usize) else { return false };
    let word = para.char_shapes.first().and_then(|c| styles.char_styles.get(c.char_shape_id as usize)).is_some_and(|c| c.claude_word_compat);
    if ps.font_line_height || word {
        return false;
    }
    let it = items(para, styles);
    let mut a = input(para, ps, styles, width as i64, start as i64);
    a.per_line = per_line.to_vec();
    let starts = break_items(&it, &a);
    let size_at = |pos: u32| -> i64 {
        let id = find_active_char_shape(&para.char_shapes, pos);
        styles.char_styles.get(id as usize).map_or(1000, |c| (c.font_size * 75.0).round() as i64)
    };
    let d = (ps.line_spacing * 75.0).round() as i64;
    let mut segs = Vec::with_capacity(starts.len());
    let mut vpos = 0i64;
    for (n, &from) in starts.iter().enumerate() {
        let to = starts.get(n + 1).copied().unwrap_or(it.len());
        let (mut t, mut u, mut b) = (0i64, 0i64, 0i64);
        let mut object_at = 0;
        for x in &it[from..to.max(from + 1).min(it.len())] {
            let size = size_at(x.pos);
            let tall = if x.object {
                object_at += 1;
                object_height(para, x.pos, object_at).unwrap_or(size)
            } else {
                size
            };
            t = t.max(tall);
            u = u.max(size);
            b = b.max(mul_div(tall, 85, 100));
        }
        let gap = match ps.line_spacing_type {
            LineSpacingType::Percent => 4 * mul_div(u / 4, ps.line_spacing.round() as i64 - 100, 100),
            LineSpacingType::Fixed => d - t,
            LineSpacingType::SpaceOnly => d,
            LineSpacingType::Minimum => (d - t).max(0),
        };
        let pos = if n == 0 { 0 } else { it[from].pos };
        segs.push(LineSeg {
            text_start: pos,
            vertical_pos: vpos as i32,
            line_height: t as i32,
            text_height: t as i32,
            baseline_distance: b as i32,
            line_spacing: gap as i32,
            column_start: start,
            segment_width: a.line_width(n) as i32,
            tag: 0x60000 | LineSeg::TAG_IMPLEMENTATION_PROPERTY,
            ..LineSeg::default()
        });
        vpos += t + gap;
    }
    para.replace_line_segs(segs);
    true
}

/// 글자처럼 취급 개체의 줄 높이(바깥 위아래 여백 포함)
fn object_height(para: &Paragraph, _pos: u32, nth: usize) -> Option<i64> {
    let mut k = 0;
    for c in &para.controls {
        if let Some((_, h)) = inline_control_size_hwp(c) {
            k += 1;
            if k == nth {
                return Some(h as i64 + outer_margin_v(c));
            }
        }
    }
    None
}

fn outer_margin_v(c: &Control) -> i64 {
    match c {
        Control::Picture(p) => (p.common.margin.top + p.common.margin.bottom) as i64,
        Control::Equation(e) => (e.common.margin.top + e.common.margin.bottom) as i64,
        _ => 0,
    }
}

/// 저장 줄과 대조한다(개발 진단)
pub fn diag(paras: &[Paragraph], styles: &ResolvedStyleSet, tag: &str, out: &mut Vec<String>) {
    for (pi, p) in paras.iter().enumerate() {
        for c in &p.controls {
            if let Control::Table(t) = c {
                for cell in &t.cells {
                    diag(&cell.paragraphs, styles, tag, out);
                }
            }
        }
        if !p.line_segs_saved || p.line_segs.is_empty() {
            continue;
        }
        let Some(ps) = styles.para_styles.get(p.para_shape_id as usize) else { continue };
        let simple = p.line_segs.iter().all(|s| s.tag & 0x60000 == 0x60000 && s.segment_width == p.line_segs[0].segment_width);
        let saved: Vec<u32> = p.line_segs.iter().map(|s| s.text_start).collect();
        let it = items(p, styles);
        let head = p.line_segs[0].tag & 0x200000 != 0;
        let tab = it.iter().any(|x| x.ch == '\t');
        let obj = it.iter().any(|x| x.object);
        let (head_w, head_auto) = claude_number_head_hwp(p, styles)
            .or_else(|| claude_bullet_head_hwp(p, styles))
            .map_or((0, false), |(w, auto)| (w as i64, auto));
        let a = Input {
            width: p.line_segs[0].segment_width as i64,
            indent: (ps.indent * 75.0).round() as i64 - if head_auto { head_w } else { 0 },
            head: head_w,
            condense: ps.condense_min_space as i64,
            latin_unit: ps.english_break_unit,
            word_unit: ps.korean_break_unit,
            squeeze: ps.line_wrap_squeeze || p.rule_squeeze,
            tabs: ps.tab_stops.iter().map(|t| ((t.position * 75.0).round() as i64, t.tab_type)).collect(),
            default_tab: (ps.default_tab_width * 75.0).round() as i64,
            auto_right: ps.auto_tab_right,
            strip_start: p.line_segs[0].column_start as i64,
            per_line: Vec::new(),
        };
        let got: Vec<u32> = if it.is_empty() { vec![0] } else { break_items(&it, &a).into_iter().enumerate().map(|(n, i)| if n == 0 { 0 } else { it[i].pos }).collect() };
        let kind = if !simple {
            "strip"
        } else if head {
            "head"
        } else if tab {
            "tab"
        } else if obj {
            "obj"
        } else {
            "text"
        };
        if std::env::var("CLAUDE_RBB").is_ok() && a.word_unit == 0 {
            for (n, &st) in saved.iter().enumerate().skip(1) {
                let Some(k) = it.iter().position(|x| x.pos == st) else { continue };
                if k == 0 || is_space(it[k - 1].ch) {
                    continue;
                }
                let ls = it.iter().position(|x| x.pos == saved[n - 1]).unwrap_or(0);
                let mut q = k;
                while q > ls && !is_space(it[q - 1].ch) {
                    q -= 1;
                }
                let whole = q == ls;
                out.push(format!("{}\tRBB\t{}\t{}\t{}\t{}", tag, it[k - 1].ch, it[k].ch, whole as u8, a.latin_unit));
            }
        }
        if std::env::var("CLAUDE_RBO").is_ok() && saved.len() == 1 && got.len() > 1 {
            let total: i64 = it.iter().map(|x| x.width + x.spacing).sum();
            let spaces = it.iter().filter(|x| x.ch == ' ').count();
            let sw: i64 = it.iter().filter(|x| x.ch == ' ').map(|x| x.width + x.spacing).sum();
            let sp: i64 = it.iter().map(|x| x.spacing).sum();
            let last = it.iter().rev().find(|x| x.ch != '\r' && x.ch != ' ').map_or(' ', |x| x.ch);
            let sid = it.first().map_or(0, |x| find_active_char_shape(&p.char_shapes, x.pos));
            let ts = resolved_to_text_style(styles, sid, 0);
            out.push(format!("{}\tRBO\t{}\t넘침 {} 폭 {} 합 {} 빈칸 {}개 {} 자간합 {} 끝 {} 들여 {} 장평 {:.2} 줄셈 {} 정렬 {:?} 글수 {}", tag, pi, total - a.width, a.width, total, spaces, sw, sp, last, a.indent, ts.ratio, got.len(), ps.alignment, p.text.chars().count()));
        }
        let same = got == saved;
        if !same && std::env::var("CLAUDE_RBW").is_ok() {
            let k = saved.iter().zip(got.iter()).position(|(x, y)| x != y).unwrap_or(saved.len().min(got.len()).max(1) - 1);
            let k = k.saturating_sub(1).min(saved.len() - 1);
            let from = saved[k];
            let to = saved.get(k + 1).copied().unwrap_or(u32::MAX);
            let mut sum = 0;
            let mut d = String::new();
            for x in &it {
                if x.pos >= from && x.pos < to {
                    sum += x.width + x.spacing;
                    d.push_str(&format!("{}{}/{} ", x.ch, x.width, x.spacing));
                }
            }
            let mut after = String::new();
            for x in it.iter().filter(|x| x.pos >= to).take(6) {
                after.push_str(&format!("{}{}/{} ", x.ch, x.width, x.spacing));
            }
            out.push(format!("{}\tRBW\t{}\t줄 {} 합 {} 한도 {} ind {} |{}| 뒤 {}", tag, pi, k, sum, a.width, a.indent, d, after));
        }
        let text: String = p.text.chars().take(24).collect();
        out.push(format!("{}\tRB\t{}\t{}\t{}\t{:?}\t{:?}\t{}\tc{}\t{}", tag, pi, kind, same as u8, saved, got, a.width, a.condense, text.replace('\t', " ")));
    }
}
