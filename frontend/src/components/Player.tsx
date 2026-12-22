import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { formatTime, peaks } from "../waveform";

interface Props {
  src: string;
  onTime: (now: number, duration: number) => void;
}

const BARS = 120;

export default function Player({ src, onTime }: Props) {
  const audio = useRef<HTMLAudioElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [bars, setBars] = useState<number[]>([]);
  const [playing, setPlaying] = useState(false);
  const [now, setNow] = useState(0);
  const [duration, setDuration] = useState(0);
  const [loadError, setLoadError] = useState(false);

  // Decode once to draw the waveform. If decoding fails the player still works, just flat.
  useEffect(() => {
    let cancelled = false;
    setBars([]);
    (async () => {
      try {
        const buf = await (await fetch(src)).arrayBuffer();
        const ctx = new AudioContext();
        const decoded = await ctx.decodeAudioData(buf);
        void ctx.close();
        if (!cancelled) setBars(peaks(decoded.getChannelData(0), BARS));
      } catch {
        if (!cancelled) setBars(new Array(BARS).fill(0.15));
      }
    })();
    return () => { cancelled = true; };
  }, [src]);

  // Smooth time updates while playing (timeupdate alone fires only ~4 times a second).
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const tick = () => {
      const a = audio.current;
      if (a) { setNow(a.currentTime); onTime(a.currentTime, a.duration); }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, onTime]);

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth, h = c.clientHeight;
    c.width = w * dpr; c.height = h * dpr;
    const g = c.getContext("2d");
    if (!g) return;
    g.scale(dpr, dpr);
    g.clearRect(0, 0, w, h);
    const css = getComputedStyle(document.documentElement);
    const played = css.getPropertyValue("--accent").trim();
    const rest = css.getPropertyValue("--border").trim();
    const frac = duration > 0 ? now / duration : 0;
    const bw = w / Math.max(1, bars.length);
    bars.forEach((v, i) => {
      const bh = Math.max(3, v * (h - 12));
      g.fillStyle = (i + 0.5) / bars.length <= frac ? played : rest;
      g.fillRect(i * bw + bw * 0.2, (h - bh) / 2, bw * 0.6, bh);
    });
  }, [bars, now, duration]);

  const seek = (t: number) => {
    const a = audio.current;
    if (!a || !(a.duration > 0)) return;
    a.currentTime = Math.min(Math.max(0, t), a.duration);
    setNow(a.currentTime);
    onTime(a.currentTime, a.duration);
  };

  const onPointer = (e: PointerEvent<HTMLCanvasElement>) => {
    if (e.type === "pointermove" && e.buttons !== 1) return;
    const r = e.currentTarget.getBoundingClientRect();
    seek(((e.clientX - r.left) / r.width) * duration);
  };

  const onKey = (e: KeyboardEvent<HTMLCanvasElement>) => {
    const step = { ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5 }[e.key];
    if (step !== undefined) { e.preventDefault(); seek(now + step); }
    else if (e.key === "Home") { e.preventDefault(); seek(0); }
    else if (e.key === "End") { e.preventDefault(); seek(duration); }
    else if (e.key === " ") { e.preventDefault(); toggle(); }
  };

  const toggle = () => {
    const a = audio.current;
    if (!a) return;
    if (a.paused) void a.play().catch(() => setLoadError(true)); else a.pause();
  };

  return (
    <div className="player">
      <audio
        ref={audio} src={src} preload="auto"
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
        onEnded={() => { setPlaying(false); onTime(0, duration); }}
        onLoadedMetadata={(e) => { setDuration(e.currentTarget.duration); onTime(0, e.currentTarget.duration); }}
        onTimeUpdate={(e) => { if (!playing) { setNow(e.currentTarget.currentTime); } }}
        onError={() => setLoadError(true)}
      />
      <canvas
        ref={canvas} className="waveform" tabIndex={0} role="slider"
        aria-label="Song position" aria-valuemin={0} aria-valuemax={Math.round(duration)} aria-valuenow={Math.round(now)}
        aria-valuetext={`${formatTime(now)} of ${formatTime(duration)}`}
        onPointerDown={onPointer} onPointerMove={onPointer} onKeyDown={onKey}
      />
      <div className="transport">
        <button className="play" onClick={toggle} aria-label={playing ? "Pause" : "Play"}>
          <span aria-hidden="true">{playing ? "❚❚" : "▶"}</span>
        </button>
        <span className="time" aria-hidden="true">{formatTime(now)} / {formatTime(duration)}</span>
        <span className="small muted">Arrow keys skip 5 seconds.</span>
      </div>
      {loadError && <div className="notice bad" role="alert">The audio could not be played. Try “Sing it again”.</div>}
    </div>
  );
}
