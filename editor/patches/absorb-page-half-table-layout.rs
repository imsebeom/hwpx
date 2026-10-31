// ==== find ====
            && avail_height > 0.0
            && (avail_height - consumed_height) > avail_height * 0.5
// ==== replace ====
            && avail_height > 0.0
            // [claude-hwpx absorb-page-half] 쪽 끝 작은 예산의 같은 문단 안 되감김은 흡수하지 않는다(d189, 쪽 가운데는 흡수해야 115쪽 표본이 맞다)
            && (!self.profile.get().hwpx_container() || unit.vis_start == 0 || avail_height >= 300.0)
            && (avail_height - consumed_height) > avail_height * 0.5
