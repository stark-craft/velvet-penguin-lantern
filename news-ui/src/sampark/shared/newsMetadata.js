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

// A positional cycle, not a random per-render choice or a category hash.
 // Any ten consecutive news slots have ten distinct palettes; photos and
 // research covers keep their own imagery. Repeat only after twelve slots.
export const NEWS_ART_PALETTES = [
  ['#112b58','#315fba','#97b9f1'], // cobalt
  ['#103a37','#168260','#8fcbb0'], // emerald
  ['#38235c','#7650b5','#c3a6e8'], // violet
  ['#51291d','#ae5937','#f3bd8b'], // terracotta
  ['#173b49','#167f99','#8cd6e6'], // cyan
  ['#552344','#ae4888','#efb0d2'], // rose
  ['#4b3817','#a17b23','#ead38a'], // gold
  ['#243247','#687b94','#c1cddd'], // slate
  ['#283f1d','#61843e','#b9d493'], // olive
  ['#5a2029','#b64b55','#efafb2'], // crimson
  ['#27305e','#4e54a0','#b2b8ee'], // indigo
  ['#46304c','#8c668e','#d8b9d8'], // plum
];
export function newsArtworkPalette(index, fallback) {
  return Number.isInteger(index) && index >= 0 ? NEWS_ART_PALETTES[index % NEWS_ART_PALETTES.length] : fallback;
}

// Archives may contain older region metadata objects or strings. Do not
// silently classify a missing region as Global.
export function archiveRegionLabel(item) {
  const raw = metadataText(item?.region);
  if (!raw) return 'Unknown';
  const key = raw.toLowerCase().replace(/\s+/g,' ').trim();
  if (['local','india','india / local','local / india','india/local','local/india','local (india)','india (local)'].includes(key)) return 'Local';
  if (key === 'global' || key === 'international' || key === 'worldwide') return 'Global';
  return key === 'unknown' ? 'Unknown' : raw;
}
export function filterArchiveRegion(items, region = 'all') {
  return region === 'all' ? items : items.filter(item => archiveRegionLabel(item) === region);
}
