// ==== find ====
    pub(crate) renderer_job: ResumableTablePaginationJob,
    pub(crate) measured: MeasuredSection,
// ==== replace ====
    /// HWPX 평범한 구역은 None: 규칙 코어가 끝에 한 번에 만든다
    pub(crate) renderer_job: Option<ResumableTablePaginationJob>,
    /// 규칙 경로의 남은 조각 수
    pub(crate) rule_left: usize,
    pub(crate) measured: MeasuredSection,
