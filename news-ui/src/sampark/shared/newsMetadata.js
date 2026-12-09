// One display contract for news category labels. Palette classification is separate.
function metadataText(value) {
  if (typeof value === 'string') return value.trim();
  if (value && typeof value === 'object') {
    for (const candidate of [value.value, value.name, value.label, value.title]) {
      if (typeof candidate === 'string' && candidate.trim()) return candidate.trim();
    }
  }
  return '';
}
export function newsCategoryLabel(item, fallback = 'General Intelligence') {
  return metadataText(item?.category) || metadataText(item?.vertical) || metadataText(item?.topic) || fallback;
}
export function newsSourceCount(item, sources = []) {
  const reported = Number(item?.source_count);
  if (Number.isFinite(reported) && reported > 0) return Math.floor(reported);
  return Array.isArray(sources) ? sources.length : 0;
}
