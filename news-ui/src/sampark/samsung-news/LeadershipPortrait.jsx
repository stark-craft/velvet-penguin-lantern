import React, { useEffect, useRef, useState } from 'react';
import { contentUrl } from '../../shared/deployment.js';
import { PORTRAIT_WIDTH, PORTRAIT_HEIGHT, DEFAULT_PORTRAIT_FRAME, portraitFrame, isFramedPortrait, drawPortrait, loadPortraitImage } from './leadershipPortraitModel.js';
import './leadership-portrait.css';

export function LeadershipPortrait({ url, name, frame, alt = '' }) {
  const framed = isFramedPortrait(name);
  const src = contentUrl(url || '');
  const canvasRef = useRef(null);
  const [image, setImage] = useState(null);
  const [failed, setFailed] = useState(false);
  const editing = frame != null;
  const { zoom, x, y } = portraitFrame(frame);
  useEffect(() => {
    let alive = true;
    setFailed(false); setImage(null);
    if (editing && src) loadPortraitImage(src).then(value => { if (alive) setImage(value); }, () => { if (alive) setFailed(true); });
    return () => { alive = false; };
  }, [src, editing]);
  useEffect(() => {
    if (editing && image && canvasRef.current) {
      try { drawPortrait(canvasRef.current.getContext('2d'), image, {zoom,x,y}, framed); }
      catch { setFailed(true); }
    }
  }, [editing,image,zoom,x,y,framed]);
  return <div className="tax-leader-portrait">
    {!src || failed ? <span className="tax-leader-photo-placeholder">{failed ? 'Portrait unavailable' : 'Leadership portrait'}</span> :
      editing ? <div className="tax-leader-frame"><canvas ref={canvasRef} width={PORTRAIT_WIDTH} height={PORTRAIT_HEIGHT} role="img" aria-label={alt || 'Portrait framing preview'} /></div> :
      framed ? <div className="tax-leader-frame"><img key={src} className="tax-leader-baked-photo" src={src} alt={alt} onError={() => setFailed(true)} /></div> :
      <img key={src} className="tax-leader-legacy-photo" src={src} alt={alt} onError={() => setFailed(true)} />}
  </div>;
}

export function LeadershipPortraitEditor({ url, name, value, onChange, disabled = false }) {
  const frame = portraitFrame(value);
  const drag = useRef(null);
  const patch = next => onChange(portraitFrame({...frame,...next}));
  const start = event => {
    if (disabled || event.button !== 0) return;
    const box = event.currentTarget.getBoundingClientRect();
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, frame, width: box.width, height: box.height };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const move = event => {
    const d = drag.current;
    if (!d || d.id !== event.pointerId) return;
    onChange(portraitFrame({...d.frame,x:d.frame.x+2*(event.clientX-d.x)/d.width,y:d.frame.y+2*(event.clientY-d.y)/d.height}));
  };
  const end = event => { if (drag.current?.id === event.pointerId) drag.current = null; };
  return <div className="tax-leader-editor">
    <div className="tax-leader-drag" onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end} onLostPointerCapture={end} aria-label="Drag portrait to reposition">
      <LeadershipPortrait url={url} name={name} frame={frame} />
    </div>
    <div className="tax-leader-adjust">
      <strong>Portrait framing</strong><small>Drag the photo or use the sliders. The live preview uses the same frame as the published banner.</small>
      <label><span>Zoom <output>{Math.round(frame.zoom*100)}%</output></span><input type="range" min=".5" max="3" step=".01" value={frame.zoom} disabled={disabled} onChange={e=>patch({zoom:Number(e.target.value)})} /></label>
      <label><span>Horizontal position <output>{Math.round(frame.x*100)}</output></span><input type="range" min="-1" max="1" step=".01" value={frame.x} disabled={disabled} onChange={e=>patch({x:Number(e.target.value)})} /></label>
      <label><span>Vertical position <output>{Math.round(frame.y*100)}</output></span><input type="range" min="-1" max="1" step=".01" value={frame.y} disabled={disabled} onChange={e=>patch({y:Number(e.target.value)})} /></label>
      <button type="button" className="sampark-create-secondary" disabled={disabled} onClick={()=>onChange({...DEFAULT_PORTRAIT_FRAME})}>Fit entire photo / Reset</button>
      <small>For a previously cropped image, choose the original photo again to recover missing areas.</small>
    </div>
  </div>;
}
