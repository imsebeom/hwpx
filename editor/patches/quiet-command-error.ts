// ==== find ====
        if (payload.documentSessionId !== inputHandler?.getCommandErrorState()?.documentSessionId) return;
        showToast({ message: payload.recovery === 'succeeded'
// ==== replace ====
        if (payload.documentSessionId !== inputHandler?.getCommandErrorState()?.documentSessionId) return;
        // [claude-hwpx quiet-command-error] 플러그인 run(ops, { quiet: true }) 의 실패는 되돌리기가 끝났으면 알림을 띄우지 않는다.
        // API 로 들어온 틀린 명령마다 문서를 보는 사람 화면에 알림이 떴다(2026-12-24). 복구에 실패한 경우는 그대로 알린다
        if (payload.recovery === 'succeeded' && payload.operation.endsWith(':quiet')) return;
        showToast({ message: payload.recovery === 'succeeded'
