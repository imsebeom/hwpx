// ==== find ====
            b"flags" => seg.tag = parse_u32(&attr),
            _ => {}
        }
    }
    seg
}
// ==== replace ====
            b"flags" => seg.tag = parse_u32(&attr),
            _ => {}
        }
    }
    // [claude-hwpx textheight-line] 한/글은 vertsize 로 쌓지 않는다(사본 실험)
    if seg.line_height > 0 && seg.text_height > 0 {
        seg.line_height = seg.text_height;
    }
    seg
}
