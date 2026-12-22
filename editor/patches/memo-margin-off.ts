// ==== find ====
  private showMemos: boolean | null = null;
// ==== replace ====
  // [claude-hwpx memo-margin-off] rhwp v0.9.3 의 「여백 메모」 칸은 기본으로 띄우지 않는다. 메모는 claude 플러그인의 메모 패널
  // (plugin/memo-panel.ts)이 보여 주고 고친다 — null 이면 메모가 있는 문서에서 두 칸이 나란히 떴다(2026-12-22).
  // 원본 메뉴의 메모 보기 켜기(memo-view-toggle visibility)로는 여전히 띄울 수 있다
  private showMemos: boolean | null = false;
