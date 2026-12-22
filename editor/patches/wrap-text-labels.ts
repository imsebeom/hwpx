// ==== find ====
    const wrapRow = this.row();
    wrapRow.classList.add('pp-pos-detail');
    wrapRow.appendChild(this.label(i18nText('dialog.pictureProps.label.label.xb6a301')));
    const wrapIcons = ['⬒', '⬓', '⬔', '⬕', '⬖'];
// ==== replace ====
    // [claude-hwpx wrap-text-labels] 아이콘(⬒⬓⬔⬕⬖)만으로는 뜻을 알 수 없다는 사용자 지적(2026-09-29) — 글자로 보인다.
    // 글자 단추는 넓어 「본문 위치」를 다음 줄로 내린다(한 줄에 두면 이름표가 꺾이고 가로 스크롤이 생겼다)
    let wrapRow = this.row();
    wrapRow.classList.add('pp-pos-detail');
    wrapRow.appendChild(this.label(i18nText('dialog.pictureProps.label.label.xb6a301')));
// ==== next ====
      btn.textContent = wrapIcons[i];
      btn.title = title;
// ==== replace ====
      btn.textContent = title;
      btn.style.width = 'auto';
      btn.style.padding = '0 8px';
      btn.style.whiteSpace = 'nowrap';
      btn.title = title;
// ==== next ====
    // 본문 위치(P)
    wrapRow.appendChild(this.label(i18nText('dialog.pictureProps.label.label.xdcba02')));
// ==== replace ====
    posFs.appendChild(wrapRow);
    this.posDetailEls.push(wrapRow);
    // 본문 위치(P)
    wrapRow = this.row();
    wrapRow.classList.add('pp-pos-detail');
    wrapRow.appendChild(this.label(i18nText('dialog.pictureProps.label.label.xdcba02')));
