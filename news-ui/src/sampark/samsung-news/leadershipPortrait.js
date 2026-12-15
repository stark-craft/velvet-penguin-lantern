// The existing upload service normalizes every cover to 1600×900.
// A versioned filename identifies a portrait composed in its central 670×900
// area. The normalizer receives a valid landscape image without losing pixels
// from the approved portrait. No API or persistence schema changes are needed.
export const PORTRAIT_WIDTH = 670;
export const PORTRAIT_HEIGHT = 900;
export const COVER_WIDTH = 1600;
export const FRAME_OFFSET = (COVER_WIDTH - PORTRAIT_WIDTH) / 2;
export const PORTRAIT_FILENAME = 'techaxis-leadership-portrait-v1.jpg';
export const DEFAULT_PORTRAIT_FRAME = Object.freeze({ zoom: 1, x: 0, y: 0 });
const clamp = (value, min, max, fallback) => Number.isFinite(Number(value)) ? Math.min(max, Math.max(min, Number(value))) : fallback;
export function portraitFrame(value = {}) {
  return { zoom: clamp(value?.zoom, .5, 3, 1), x: clamp(value?.x, -1, 1, 0), y: clamp(value?.y, -1, 1, 0) };
}
export function isFramedPortrait(name) { return String(name || '').toLowerCase() === PORTRAIT_FILENAME; }
export function portraitGeometry(width, height, value, framed = false) {
  if (!(width > 0 && height > 0)) throw new Error('Portrait image has no dimensions.');
  const frame = portraitFrame(value);
  const sw = framed ? width * PORTRAIT_WIDTH / COVER_WIDTH : width;
  const sx = (width - sw) / 2;
  const factor = Math.min(PORTRAIT_WIDTH / sw, PORTRAIT_HEIGHT / height) * frame.zoom;
  const dw = sw * factor, dh = height * factor;
  return { sx, sy: 0, sw, sh: height, dx: (PORTRAIT_WIDTH - dw) / 2 + frame.x * PORTRAIT_WIDTH / 2,
    dy: (PORTRAIT_HEIGHT - dh) / 2 + frame.y * PORTRAIT_HEIGHT / 2, dw, dh };
}
export function drawPortrait(ctx, image, value, framed = false) {
  const g = portraitGeometry(image.naturalWidth, image.naturalHeight, value, framed);
  ctx.clearRect(0,0,PORTRAIT_WIDTH,PORTRAIT_HEIGHT);
  ctx.fillStyle = '#f4f5f7';
  ctx.fillRect(0,0,PORTRAIT_WIDTH,PORTRAIT_HEIGHT);
  ctx.drawImage(image,g.sx,g.sy,g.sw,g.sh,g.dx,g.dy,g.dw,g.dh);
}
export function loadPortraitImage(url) {
  return new Promise((resolve,reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('The portrait could not be loaded. Choose the original image again.'));
    image.src = url;
  });
}
export async function composeLeadershipCover(url, frame, name) {
  const image = await loadPortraitImage(url);
  const portrait = document.createElement('canvas');
  portrait.width = PORTRAIT_WIDTH; portrait.height = PORTRAIT_HEIGHT;
  drawPortrait(portrait.getContext('2d'), image, frame, isFramedPortrait(name));
  const canvas = document.createElement('canvas');
  canvas.width = COVER_WIDTH; canvas.height = PORTRAIT_HEIGHT;
  const context = canvas.getContext('2d');
  context.fillStyle = '#f4f5f7';
  context.fillRect(0,0,COVER_WIDTH,PORTRAIT_HEIGHT);
  context.drawImage(portrait,FRAME_OFFSET,0);
  const blob = await new Promise((resolve,reject) => canvas.toBlob(b => b ? resolve(b) : reject(new Error('Unable to prepare the portrait.')), 'image/jpeg', .96));
  return new File([blob], PORTRAIT_FILENAME, { type: 'image/jpeg' });
}
