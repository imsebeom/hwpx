// ==== find ====
                if ((!props.treatAsChar || (ref.type === 'image' && !ref.cellPath?.length && !ref.headerFooter)) && !editGroupText) {
// ==== replace ====
                // [claude-hwpx cell-pic-move-start] 칸 안 글자처럼 취급 그림도 끌기를 시작한다 — 놓을 때 글자 자리로 잘라 붙인다(cell-pic-move).
                // 놓은 좌표는 v0.9.3 의 finishPictureMoveDrag 가 mouseup 이벤트로 다시 재므로 따로 남기지 않는다
                if ((!props.treatAsChar || (ref.type === 'image' && !ref.headerFooter)) && !editGroupText) {
