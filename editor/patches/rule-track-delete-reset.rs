// ==== find ====
pub fn parse_hwpx_section(xml: &str) -> Result<Section, HwpxError> {
// ==== replace ====
pub fn parse_hwpx_section(xml: &str) -> Result<Section, HwpxError> {
    TRACK_DELETED.with(|d| d.set((false, false)));
