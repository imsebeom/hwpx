// ==== find ====
    s.claudeFlow = flow;
  }
// ==== replace ====
    s.claudeFlow = flow;
    // [claude-hwpx cell-pic-move] 칸(표 속 표 칸 포함) 안 글자처럼 취급 그림은 위치 오프셋이 뜻이 없어 끌어도 아무 일이 없었다.
    // 끄는 동안 놓일 글자 자리에 푸른 세로선을 보여 주고, 놓으면 그 자리로 잘라 붙인다(되돌리기 한 번)
    s.claudeCellPic = false;
    if (!s.multiRefs && s.ref && s.ref.type === 'image' && s.ref.cellPath?.length && !s.ref.headerFooter) {
      try {
        s.claudeCellPic = !!getObjectProperties.call(this, s.ref).treatAsChar;
      } catch {
        s.claudeCellPic = false;
      }
    }
  }
  if (this.pictureMoveState.claudeCellPic) {
    this.pictureMoveState.claudeCellDrop = claudeCellPicDropUpdate(this, e);
    return;
  }
// ==== next ====
  clearDropLine(this); // [claude-hwpx move-drop-line] 끌기가 끝나거나 취소되면 푸른 선을 지운다
// ==== replace ====
  clearDropLine(this); // [claude-hwpx move-drop-line] 끌기가 끝나거나 취소되면 푸른 선을 지운다
  claudeCellPicDropClear(this);
// ==== next ====
  if (state.claudeFlow) {
    if (state.claudeDrop) {
// ==== replace ====
  if (state.claudeCellPic) {
    // 놓은 좌표의 글자 자리는 바로 위 updatePictureMoveDrag 가 다시 쟀다
    if (state.claudeCellDrop) claudeCellPicMove(this, state.ref, state.claudeCellDrop);
    return;
  }
  if (state.claudeFlow) {
    if (state.claudeDrop) {
