// ==== find ====
  // 해당 페이지의 셀만 필터
  const pageBboxes = bboxes.filter((b: any) => b.pageIndex === pageIdx);
// ==== replace ====
  // 해당 페이지의 셀만 필터
  let pageBboxes = bboxes.filter((b: any) => b.pageIndex === pageIdx);
// ==== next ====
  // 경계선 감지
  const edge = this.tableResizeRenderer.hitTestBorder(pageX, pageY, pageBboxes);
  if (edge) {
// ==== replace ====
  // 경계선 감지
  let edge = this.tableResizeRenderer.hitTestBorder(pageX, pageY, pageBboxes);
  // [claude-hwpx nested-table-mouse] 표 속 표 테두리의 바깥쪽 몇 px 은 hitTest 가 바깥 칸을 돌려줘 안쪽 표 테두리를 못 잡았다(바깥에서 다가가면 커서가 안 바뀜).
  // 근처에 다른 표의 테두리가 있을 때만 둘레를 찔러 더 깊은 칸이 나오면 그 표의 칸 상자로 판정하고 캐시에 둔다(누르기가 캐시를 쓴다)
  if (!edge && hit) {
    const near = (r: any) => Math.min(Math.abs(pageX - r.x), Math.abs(pageX - r.x - r.w), Math.abs(pageY - r.y), Math.abs(pageY - r.y - r.h)) <= 5
      && pageX >= r.x - 5 && pageX <= r.x + r.w + 5 && pageY >= r.y - 5 && pageY <= r.y + r.h + 5;
    let layout: any = null;
    try { layout = this.wasm.getPageControlLayout(pageIdx); } catch { /* 배치 조회 실패면 찔러 보지 않는다 */ }
    if ((layout?.controls ?? []).some((c: any) => c.type === 'table' && near(c))) {
      const depth = hit.cellPath?.length ?? 0;
      for (const [dx, dy] of [[0, -4], [0, 4], [-4, 0], [4, 0]]) {
        let h: any = null;
        try { h = this.wasm.hitTest(pageIdx, pageX + dx, pageY + dy); } catch { continue; }
        if (!Array.isArray(h?.cellPath) || h.cellPath.length <= depth || h.isTextBox
          || h.sectionIndex !== hit.sectionIndex || h.parentParaIndex !== hit.parentParaIndex) continue;
        let nb: any[] = [];
        try { nb = this.wasm.getTableCellBboxesByPath(h.sectionIndex, h.parentParaIndex, JSON.stringify(h.cellPath)); } catch { continue; }
        const npb = nb.filter((b: any) => b.pageIndex === pageIdx);
        const ne = npb.length > 0 ? this.tableResizeRenderer.hitTestBorder(pageX, pageY, npb) : null;
        if (!ne) continue;
        cacheTableCellBboxes(this, { sec: h.sectionIndex, ppi: h.parentParaIndex, ci: h.controlIndex, path: h.cellPath }, pageIdx, nb);
        edge = ne;
        pageBboxes = npb;
        break;
      }
    }
  }
  if (edge) {