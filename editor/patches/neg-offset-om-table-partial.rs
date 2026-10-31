// ==== find ====
            && (vert_off_signed > 0 || (self.profile.get().hwpx_container() && vert_off_signed == 0))
// ==== replace ====
            // [claude-hwpx neg-offset-om] 음수 오프셋도 0 으로 보고 바깥 위 여백을 둔다(d310)
            && (vert_off_signed > 0 || (self.profile.get().hwpx_container() && vert_off_signed <= 0))
