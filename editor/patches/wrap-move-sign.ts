// ==== find ====
        for (const ref of targets) {
          setObjectProperties.call(this, ref, {
            horzOffset: ref.origHorzOffset + totalDeltaH,
            vertOffset: ref.origVertOffset + totalDeltaV,
          });
        }
// ==== replace ====
        // [claude-hwpx wrap-move-sign] 오른쪽(바깥쪽) 정렬 개체의 가로 거리는 오른쪽 끝에서 안쪽으로, 아래(바깥쪽) 정렬은
        // 아래 끝에서 위로 잰다. 마우스 이동량을 그대로 더하면 끄는 방향과 반대로 움직였다(2026-09-29 사용자 발견).
        // 한 개를 고른 경우만 부호를 맞춘다. v0.9.3 은 끄는 동안 예비선만 그리고 놓을 때 처음 값 + 전체 이동량을 한 번 적용한다
        let signH = 1;
        let signV = 1;
        let p0: any = null;
        if (!multiRefs) {
          p0 = getObjectProperties.call(this, targets[0]);
          if (p0.horzAlign === 'Right' || p0.horzAlign === 'Outside') signH = -1;
          if (p0.vertAlign === 'Bottom' || p0.vertAlign === 'Outside') signV = -1;
        }
        for (const ref of targets) {
          let nextV = ref.origVertOffset + totalDeltaV * signV;
          // 한글은 쪽 영역 안으로 제한이 켜진 문단 기준 개체의 음수 세로 거리를 0 으로 눌러 그린다(한글 PDF 실측, 제한을 끄면
          // 음수대로 올라간다) — 그런 개체는 0 아래로 내려가지 않게 한다
          if (p0 && p0.vertRelTo === 'Para' && p0.restrictInPage !== false && nextV < 0) nextV = 0;
          setObjectProperties.call(this, ref, {
            horzOffset: ref.origHorzOffset + totalDeltaH * signH,
            vertOffset: nextV,
          });
        }
