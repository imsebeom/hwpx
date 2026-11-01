// ==== find ====
        let typesetter = TypesetEngine::new(self.dpi);
        let Some(renderer_job) = typesetter.begin_resumable_table_pagination(
// ==== replace ====
        // [claude-hwpx rule-pages] 평범한 HWPX 구역은 옛 조판을 돌리지 않고 끝에 규칙 결과를 게시한다
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && crate::renderer::rule_flow::plain_section(section) {
            let rule_left = section.paragraphs.get(descriptor.para_index).map_or(1, |p| crate::renderer::rule_flow::table_fragment_count(p, descriptor.control_index));
            self.pending_pagination_job = Some(PendingPaginationJob {
                descriptor: descriptor.clone(),
                renderer_job: None,
                rule_left,
                measured,
            });
            return DeferredPaginationStepResult {
                state: DeferredPaginationJobState::Pending,
                revision: descriptor.revision,
                fragments_processed: 0,
                page_count: self.page_count(),
            };
        }
        let typesetter = TypesetEngine::new(self.dpi);
        let Some(renderer_job) = typesetter.begin_resumable_table_pagination(
// ==== next ====
            descriptor: descriptor.clone(),
            renderer_job,
            measured,
// ==== replace ====
            descriptor: descriptor.clone(),
            renderer_job: Some(renderer_job),
            rule_left: 0,
            measured,
// ==== next ====
        let (paragraph_index, control_index) =
            TypesetEngine::resumable_table_target(&pending.renderer_job);
        let step = {
// ==== replace ====
        // [claude-hwpx rule-pages] 규칙 경로: 조각 수만큼 나눠 돌려주고 끝에 규칙 결과를 게시한다
        let mut rule_processed = 0;
        if pending.renderer_job.is_none() {
            let n = fragment_budget.max(1).min(pending.rule_left.max(1));
            pending.rule_left = pending.rule_left.saturating_sub(n);
            if pending.rule_left > 0 {
                self.pending_pagination_job = Some(pending);
                return DeferredPaginationStepResult {
                    state: DeferredPaginationJobState::Pending,
                    revision,
                    fragments_processed: n,
                    page_count: self.page_count(),
                };
            }
            rule_processed = n;
        }
        let (paragraph_index, control_index) = pending
            .renderer_job
            .as_ref()
            .map_or((pending.descriptor.para_index, pending.descriptor.control_index), TypesetEngine::resumable_table_target);
        let step = if pending.renderer_job.is_none() {
            crate::renderer::typeset::ResumablePaginationStep { complete: true, fragments_processed: rule_processed }
        } else {
// ==== next ====
            TypesetEngine::new(self.dpi).step_resumable_table_pagination(
                &mut pending.renderer_job,
// ==== replace ====
            TypesetEngine::new(self.dpi).step_resumable_table_pagination(
                pending.renderer_job.as_mut().expect("옛 조판 잡"),
// ==== next ====
            let Some(mut result) = TypesetEngine::new(self.dpi).finish_resumable_table_pagination(
                pending.renderer_job,
                &section.paragraphs,
                section_index,
            ) else {
// ==== replace ====
            let finished = match pending.renderer_job {
                Some(job) => TypesetEngine::new(self.dpi).finish_resumable_table_pagination(job, &section.paragraphs, section_index),
                None => {
                    let column_def = Self::find_initial_column_def(&section.paragraphs);
                    let layout = PageLayoutInfo::from_page_def(&section.section_def.page_def, &column_def, self.dpi);
                    crate::renderer::rule_flow::rule_pages(&self.document, section, section_index, &layout)
                }
            };
            let Some(mut result) = finished else {
