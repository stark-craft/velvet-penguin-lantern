import { contentUrl } from '../../shared/deployment.js';
import React, { useState } from 'react';
import Icon from '../../news-scrapper/components/Icon.jsx';
import './cardVisual.css';
import { newsCategoryLabel, newsArtworkPalette } from './newsMetadata.js';

export const RESEARCH_ICONS = { repository: 'terminal', paper: 'file', model: 'layers', dataset: 'server', patent: 'note', technology: 'radar', social: 'globe' };
const WORLDS = {
  software: ['terminal', 'Software & Engineering', '#112c50', '#176c86', '#56a9b8'],
  ai_research: ['layers', 'AI & Research', '#24234f', '#6950a0', '#a88bd2'],
  hardware: ['newspaper', 'Hardware & Electronics', '#17334b', '#326b82', '#8ac8cf'],
  product_design: ['layers', 'Product & Design', '#342b51', '#97596b', '#e0a28e'],
  strategy: ['globe', 'Business & Strategy', '#20384c', '#386f7b', '#92b4a9'],
  people: ['sparkle', 'People & Talent', '#442b4c', '#995c8a', '#e4b0bb'],
  finance: ['radar', 'Finance & Operations', '#173d39', '#297969', '#a1c5a0'],
  manufacturing: ['newspaper', 'Manufacturing & Quality', '#26384f', '#626f8f', '#b7b7b6'],
  explore: ['globe', 'Explore Everything', '#182e5a', '#4c629a', '#82b9c9'],
  repository: ['terminal', 'Repository', '#103a37', '#168260', '#8fcbb0'],
  paper: ['file', 'Research paper', '#1f376c', '#3157b8', '#9ab7ed'],
  model: ['layers', 'AI model', '#38235c', '#7650b5', '#c3a6e8'],
  dataset: ['server', 'Dataset', '#543522', '#c56a20', '#efc98e'],
  patent: ['note', 'Patent', '#2b364a', '#596579', '#b1c7d4'],
  technology: ['radar', 'Technology signal', '#17344d', '#287987', '#8ac8cf'],
  social: ['globe', 'Research signal', '#28375d', '#526ea6', '#9fb5d8'],
  document: ['file', 'Document', '#223955', '#5279a8', '#9fbad2'],
  announcement: ['megaphone', 'Announcement', '#24385f', '#5977a6', '#85b7b1'],
};
function worldFromText(value) {
  const text = typeof value === 'object' && value ? value.name || value.label || value.value || value.id : value;
  if (typeof text !== 'string') return '';
  const raw = text.toLowerCase().replace(/[_-]+/g, ' ');
  if (/semiconductor|\bchips?\b|\bgpus?\b|oled|display|hardware|processor|electronics/.test(raw)) return 'hardware';
  if (/\bai\b|artificial intelligence|machine learning|llm|neural|agent|deep learning/.test(raw)) return 'ai_research';
  if (/developer|software|compiler|programming|cloud|security|cybersecurity/.test(raw)) return 'software';
  if (/workforce|talent|hiring|employee|recruitment|skills|human resources/.test(raw)) return 'people';
  if (/manufacturing|robot|factory|automation|production|quality/.test(raw)) return 'manufacturing';
  if (/finance|financial|revenue|supply chain|procurement|operations/.test(raw)) return 'finance';
  if (/product|design|mobile|device|consumer/.test(raw)) return 'product_design';
  if (/market|business|strategy|investment|regulation|policy|competition/.test(raw)) return 'strategy';
  return '';
}
function knownWorld(kind) {
  return typeof kind === 'string' && Object.prototype.hasOwnProperty.call(WORLDS, kind);
}
function classify(item) {
  const kind = item?.content_type || item?.kind;
  if (knownWorld(kind)) return kind;
  // The stored category has precedence over vertical and headline heuristics.
  return worldFromText(item?.category) || worldFromText(item?.vertical) || worldFromText(item?.title) || 'explore';
}
function safeImage(value, localPreview = false) {
  if (typeof value !== 'string') return '';
  if (localPreview && /^blob:/i.test(value)) { try { const url = new URL(value); return url.origin === window.location.origin ? value : ''; } catch { return ''; } }
  if (localPreview && /^data:image\/(png|jpe?g|webp|gif);base64,/i.test(value)) return value;
  if (!/^(https?:\/\/|\/(?!\/))/i.test(value.trim())) return '';
  try { const url = new URL(contentUrl(value), window.location.origin); return ['http:', 'https:'].includes(url.protocol) ? url.href : ''; } catch { return ''; }
}
function imageOf(item) {
  return [item?.image_url, item?.image, item?.top_image, item?.imageUrl, item?.thumbnail_url, item?.og_image, item?.thumbnail, item?.media_url].find(x => safeImage(x)) || '';
}
function ImageLayer({ src, fit, position, eager, photoStyle }) {
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);
  return src && !failed ? <img className="tax-card-photo" alt="" loading={eager ? 'eager' : 'lazy'} src={src} data-loaded={loaded ? 'true' : undefined} onLoad={() => setLoaded(true)} onError={() => setFailed(true)} style={{ objectFit: fit, objectPosition: position, ...photoStyle }} /> : null;
}
export default function CardVisual({ item, image, kind, className = '', fit = 'cover', position = 'center', eager = false, label = false, localPreview = false, photoStyle, source = '', starter = false, compact = false, categoryLabel, paletteIndex }) {
  const type = knownWorld(kind) ? kind : classify(item);
  const [typeIcon, title, ...defaultPalette] = WORLDS[type];
  // Keep category palettes, but use an editorial icon for ordinary news.
  // Explicit research/document artwork retains its type-specific icon.
  const icon = item && !RESEARCH_ICONS[type] && type !== 'document' && type !== 'announcement' ? 'newspaper' : typeIcon;
  const research = Object.prototype.hasOwnProperty.call(RESEARCH_ICONS, type);
  const newsArtwork = Boolean(item && !research && type !== 'document' && type !== 'announcement');
  const [a, b, c] = newsArtwork ? newsArtworkPalette(paletteIndex, defaultPalette) : defaultPalette;
  // The label belongs to the artwork underneath the photo, never a photo overlay.
  // Keep it ready for missing, invalid and failed images alike.
  const showLabel = label || (newsArtwork && !compact);
  const artworkTitle = newsArtwork ? (categoryLabel || newsCategoryLabel(item)) : title;
  const src = research ? '' : safeImage(image, localPreview) || safeImage(imageOf(item));
  // Research artwork must remain a single sized visual surface, even when
  // an older stylesheet is cached. Avoid nested percentage-height wrappers.
  const researchRoot = research ? { position: 'relative', display: 'block', minHeight: 64, minWidth: 0, overflow: 'hidden', isolation: 'isolate', pointerEvents: 'none', background: a } : {};
  const researchArt = research ? { position: 'absolute', inset: 0, display: 'grid', placeContent: 'center', justifyItems: 'center', gap: 6, overflow: 'hidden', color: '#fff',
    background: `radial-gradient(ellipse at 80% 12%,${c} 0%,transparent 42%),radial-gradient(ellipse at 10% 90%,${b} 0%,transparent 65%),linear-gradient(135deg,${a},${b})` } : undefined;
  const researchIcon = research ? { position: 'relative', display: 'grid', placeItems: 'center', width: compact ? 38 : 52, height: compact ? 38 : 52, borderRadius: compact ? 10 : 13, background: 'rgba(255,255,255,.13)', border: '1px solid rgba(255,255,255,.3)', color: '#fff' } : undefined;
  const researchOrbit = research ? { position: 'absolute', width: '55%', aspectRatio: '1', right: '-8%', top: '-35%', border: '1px solid rgba(255,255,255,.28)', borderRadius: '50%', boxShadow: '0 0 0 22px rgba(255,255,255,.06),0 0 0 50px rgba(255,255,255,.06)' } : undefined;
  const researchLabel = research ? { position: 'relative', color: '#fff', fontSize: 10, fontWeight: 700, lineHeight: 1.2, textTransform: 'uppercase', letterSpacing: '.08em', textShadow: '0 1px 2px #0008' } : undefined;
  const badgeStyle = { position: 'absolute', zIndex: 2, top: 9, left: 9, maxWidth: 'calc(100% - 18px)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', border: '1px solid #ffffff55', borderRadius: 6, padding: '4px 7px', color: '#fff', background: '#122136bb', fontSize: 10, lineHeight: 1.2, fontWeight: 650 };
  return <span aria-hidden="true" className={'tax-card-visual ' + (newsArtwork ? 'is-news-art ' : '') + (newsArtwork && showLabel ? 'has-category-art ' : '') + className} style={{ '--tax-media-a': a, '--tax-media-b': b, '--tax-media-c': c, ...researchRoot }}>
    <span className="tax-card-art" style={researchArt}><span className="tax-card-art-orbit" style={researchOrbit}/><span className="tax-card-art-icon" style={researchIcon}><Icon name={icon} size={compact ? 23 : 32}/></span>{showLabel && <span className="tax-card-art-label" style={researchLabel}>{artworkTitle}</span>}</span>
    <ImageLayer key={src} src={src} fit={fit} position={position} eager={eager} photoStyle={photoStyle}/>
    {research && source && !compact && <span className="tax-research-artwork-source" style={badgeStyle}>{source}</span>}
    {research && starter && !compact && <span className="tax-research-artwork-starter" style={{...badgeStyle, top: 'auto', left: 'auto', bottom: 8, right: 8}}>Starter</span>}
  </span>;
}

/** Canonical For You research cover, shared by all TechAXis artifact views.
 * Research artwork is local and type-specific; provider labels are real metadata.
 */
export function ResearchArtwork({ kind = 'paper', source, starter = false, className = '', compact = false }) {
  const type = Object.prototype.hasOwnProperty.call(RESEARCH_ICONS, kind) ? kind : 'paper';
  const provider = typeof source === 'string' ? source : '';
  return <CardVisual kind={type} label={!compact} source={provider} starter={starter} compact={compact} className={'tax-research-artwork ' + (compact ? 'is-compact ' : '') + className}/>;
}
