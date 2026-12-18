/**
 * CiteTrace Demo Background Music Synthesizer ("Clear Horizon")
 * - 100% original, royalty-free, studio-grade ambient chill-tech composition
 * - 96 BPM, Key of D Major / B Minor, tailored to the 67.63s 8-act CiteTrace demo
 * - Pure Node.js Float64Array DSP: felt Rhodes piano, marimba/kalimba pluck with
 *   dotted-8th stereo delay, warm detuned pad, sidechained analog sub-bass,
 *   minimalist soft kick/rim/shaker, Freeverb stereo hall reverb, warm tape limiter.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_WAV = path.join(__dirname, "citetrace_bgm_raw.wav");

const SR = 48000;
const DURATION = 67.63;
const TOTAL_SAMPLES = Math.ceil(SR * DURATION);
const BPM = 96;
const BEAT = 60 / BPM; // 0.625s
const BAR = BEAT * 4;  // 2.500s

// Deterministic PRNG for organic humanization & noise
let seed = 20261218;
function rand() {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 4294967296;
}
function randSigned() {
  return rand() * 2 - 1;
}

// MIDI note to Hz
function m2f(midi) {
  return 440 * Math.pow(2, (midi - 69) / 12);
}

// Biquad filter helper (in-place on Float64Array)
function makeBiquad(type, fc, q = 0.7071) {
  const w0 = (2 * Math.PI * fc) / SR;
  const cosw = Math.cos(w0);
  const sinw = Math.sin(w0);
  const alpha = sinw / (2 * q);
  let b0, b1, b2, a0, a1, a2;
  if (type === "lpf") {
    b0 = (1 - cosw) / 2;
    b1 = 1 - cosw;
    b2 = (1 - cosw) / 2;
    a0 = 1 + alpha;
    a1 = -2 * cosw;
    a2 = 1 - alpha;
  } else if (type === "hpf") {
    b0 = (1 + cosw) / 2;
    b1 = -(1 + cosw);
    b2 = (1 + cosw) / 2;
    a0 = 1 + alpha;
    a1 = -2 * cosw;
    a2 = 1 - alpha;
  } else {
    // bpf (constant skirt)
    b0 = alpha;
    b1 = 0;
    b2 = -alpha;
    a0 = 1 + alpha;
    a1 = -2 * cosw;
    a2 = 1 - alpha;
  }
  return { b0: b0 / a0, b1: b1 / a0, b2: b2 / a0, a1: a1 / a0, a2: a2 / a0 };
}

function applyBiquad(buf, coef) {
  const { b0, b1, b2, a1, a2 } = coef;
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  for (let i = 0; i < buf.length; i++) {
    const x0 = buf[i];
    const y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
    x2 = x1; x1 = x0;
    y2 = y1; y1 = y0;
    buf[i] = y0;
  }
}

// Allocate stereo stems
function makeStem() {
  return [new Float64Array(TOTAL_SAMPLES), new Float64Array(TOTAL_SAMPLES)];
}

const stemKeys = makeStem();
const stemPluck = makeStem();
const stemPad = makeStem();
const stemBass = makeStem();
const stemDrums = makeStem();
const stemFx = makeStem();

// Add mono sample with equal-power pan (-1..+1)
function addPan(stem, idx, val, pan) {
  if (idx < 0 || idx >= TOTAL_SAMPLES) return;
  const angle = (pan + 1) * 0.25 * Math.PI;
  stem[0][idx] += val * Math.cos(angle);
  stem[1][idx] += val * Math.sin(angle);
}

// ---------------------------------------------------------------------------
// 1. Warm Felt Electric Piano (Rhodes/Wurlitzer hybrid)
// ---------------------------------------------------------------------------
function renderRhodesNote(startSec, durSec, midi, vel = 0.7, pan = 0) {
  const f = m2f(midi);
  const startIdx = Math.floor(startSec * SR);
  const tailSec = Math.min(durSec + 1.8, DURATION - startSec);
  if (tailSec <= 0.02) return;
  const len = Math.floor(tailSec * SR);
  const attackS = Math.floor(0.014 * SR);
  const releaseStart = Math.floor(durSec * SR);

  // Subtle stereo chorus detune
  const fL = f * 0.9988;
  const fR = f * 1.0012;
  const w1L = (2 * Math.PI * fL) / SR;
  const w1R = (2 * Math.PI * fR) / SR;
  const wTine = (2 * Math.PI * f * 7.0) / SR;
  const wTrem = (2 * Math.PI * 3.1) / SR;

  const angle = (pan + 1) * 0.25 * Math.PI;
  const gL = Math.cos(angle) * vel * 0.145;
  const gR = Math.sin(angle) * vel * 0.145;

  for (let i = 0; i < len; i++) {
    const idx = startIdx + i;
    if (idx >= TOTAL_SAMPLES) break;
    const t = i / SR;

    // Smooth felt attack & warm natural decay
    let env = i < attackS ? 0.5 - 0.5 * Math.cos((Math.PI * i) / attackS) : 1.0;
    env *= Math.exp(-t * 0.62);
    if (i > releaseStart) {
      const rt = (i - releaseStart) / SR;
      env *= Math.exp(-rt * 3.2);
    }
    if (i > attackS && env < 1e-5) break;

    const h2Decay = Math.exp(-t * 2.2) * 0.34;
    const h3Decay = Math.exp(-t * 4.5) * 0.12;
    const tine = Math.sin(wTine * i) * Math.exp(-t * 26.0) * 0.075 * vel;
    const trem = 1.0 + 0.035 * Math.sin(wTrem * i);

    const pL = w1L * i;
    const pR = w1R * i;
    const sL = (Math.sin(pL) + h2Decay * Math.sin(2 * pL) + h3Decay * Math.sin(3 * pL) + tine) * env * trem;
    const sR = (Math.sin(pR) + h2Decay * Math.sin(2 * pR) + h3Decay * Math.sin(3 * pR) + tine) * env * trem;

    stemKeys[0][idx] += sL * gL;
    stemKeys[1][idx] += sR * gR;
  }
}

function renderChord(startSec, durSec, notes, vel = 0.68, rollMs = 18) {
  notes.forEach((midi, k) => {
    const jitter = (randSigned() * 0.004);
    const t = startSec + (k * rollMs) / 1000 + jitter;
    const pan = -0.28 + (k / Math.max(1, notes.length - 1)) * 0.44;
    const v = vel * (0.92 + rand() * 0.14) * (k === 0 ? 1.06 : 1.0);
    renderRhodesNote(Math.max(0, t), durSec, midi, v, pan);
  });
}

// ---------------------------------------------------------------------------
// 2. Glassy Felt Marimba / Kalimba Pluck
// ---------------------------------------------------------------------------
function renderPluck(startSec, midi, vel = 0.5, pan = 0.15) {
  const f = m2f(midi);
  const startIdx = Math.floor(startSec * SR);
  const len = Math.floor(1.4 * SR);
  const attackS = Math.floor(0.005 * SR);
  const w1 = (2 * Math.PI * f) / SR;
  const w2 = (2 * Math.PI * f * 2.0) / SR;
  const wBar = (2 * Math.PI * f * 2.756) / SR; // acoustic marimba bar overtone
  const gain = vel * 0.13;

  for (let i = 0; i < len; i++) {
    const idx = startIdx + i;
    if (idx >= TOTAL_SAMPLES) break;
    const t = i / SR;
    const att = i < attackS ? i / attackS : 1.0;
    const env = att * Math.exp(-t * 3.8);
    if (i > attackS && env < 1e-5) break;
    const body = Math.sin(w1 * i)
      + 0.24 * Math.sin(w2 * i) * Math.exp(-t * 9.0)
      + 0.11 * Math.sin(wBar * i) * Math.exp(-t * 28.0);
    addPan(stemPluck, idx, body * env * gain, pan);
  }
}

// ---------------------------------------------------------------------------
// 3. Lush Warm Atmospheric Pad
// ---------------------------------------------------------------------------
function renderPadChord(startSec, durSec, notes, vel = 0.42) {
  const startIdx = Math.floor(startSec * SR);
  const totalSec = durSec + 1.4;
  const len = Math.floor(totalSec * SR);
  const attSec = 0.85;
  const relStart = Math.floor(durSec * SR);

  for (let n = 0; n < notes.length; n++) {
    const f = m2f(notes[n]);
    const pan = -0.5 + (n / Math.max(1, notes.length - 1)) * 1.0;
    const angle = (pan + 1) * 0.25 * Math.PI;
    const gL = Math.cos(angle) * vel * 0.055;
    const gR = Math.sin(angle) * vel * 0.055;
    const wA = (2 * Math.PI * f * 0.997) / SR;
    const wB = (2 * Math.PI * f * 1.000) / SR;
    const wC = (2 * Math.PI * f * 1.003) / SR;
    const phA = rand() * 6.28;
    const phB = rand() * 6.28;
    const phC = rand() * 6.28;

    for (let i = 0; i < len; i++) {
      const idx = startIdx + i;
      if (idx >= TOTAL_SAMPLES) break;
      const t = i / SR;
      let env = t < attSec ? 0.5 - 0.5 * Math.cos((Math.PI * t) / attSec) : 1.0;
      if (i > relStart) {
        const rt = (i - relStart) / SR;
        env *= Math.exp(-rt * 1.7);
      }
      if (t > attSec && env < 1e-5) break;
      const sL = (Math.sin(wA * i + phA) + 0.7 * Math.sin(wB * i + phB) + 0.22 * Math.sin(2 * wB * i + phA)) * env;
      const sR = (Math.sin(wC * i + phC) + 0.7 * Math.sin(wB * i + phB) + 0.22 * Math.sin(2 * wB * i + phC)) * env;
      stemPad[0][idx] += sL * gL;
      stemPad[1][idx] += sR * gR;
    }
  }
}

// ---------------------------------------------------------------------------
// 4. Deep Warm Analog Sub-Bass
// ---------------------------------------------------------------------------
function renderBassNote(startSec, durSec, midi, vel = 0.75) {
  const f = m2f(midi);
  const startIdx = Math.floor(startSec * SR);
  const len = Math.floor((durSec + 0.25) * SR);
  const attS = Math.floor(0.025 * SR);
  const relStart = Math.floor(durSec * SR);
  const w = (2 * Math.PI * f) / SR;
  const gain = vel * 0.24;

  for (let i = 0; i < len; i++) {
    const idx = startIdx + i;
    if (idx >= TOTAL_SAMPLES) break;
    const t = i / SR;
    let env = i < attS ? i / attS : 1.0;
    env *= Math.exp(-t * 0.35);
    if (i > relStart) {
      const rt = (i - relStart) / SR;
      env *= Math.exp(-rt * 14.0);
    }
    if (i > attS && env < 1e-5) break;
    const sig = Math.sin(w * i) + 0.26 * Math.sin(2 * w * i) + 0.06 * Math.sin(3 * w * i);
    const v = Math.tanh(sig * 0.95) * env * gain;
    stemBass[0][idx] += v;
    stemBass[1][idx] += v;
  }
}

// ---------------------------------------------------------------------------
// 5. Minimalist Soft Modern Percussion (Kick, Woody Rim, Swung Shaker)
// ---------------------------------------------------------------------------
const kickTimes = [];

function renderKick(startSec, vel = 0.78) {
  kickTimes.push(startSec);
  const startIdx = Math.floor(startSec * SR);
  const len = Math.floor(0.28 * SR);
  const attS = Math.floor(0.0025 * SR);
  let phase = 0;
  const gain = vel * 0.36;

  for (let i = 0; i < len; i++) {
    const idx = startIdx + i;
    if (idx >= TOTAL_SAMPLES) break;
    const t = i / SR;
    const freq = 46 + 76 * Math.exp(-t / 0.038);
    phase += (2 * Math.PI * freq) / SR;
    const att = i < attS ? i / attS : 1.0;
    const env = att * Math.exp(-t * 11.5);
    const click = Math.exp(-t * 220.0) * 0.14;
    const v = Math.tanh((Math.sin(phase) + click) * 1.15) * env * gain;
    stemDrums[0][idx] += v;
    stemDrums[1][idx] += v;
  }
}

function renderRim(startSec, vel = 0.48, pan = 0.06) {
  const startIdx = Math.floor(startSec * SR);
  const len = Math.floor(0.11 * SR);
  const wWood = (2 * Math.PI * 430) / SR;
  const wWood2 = (2 * Math.PI * 890) / SR;
  const gain = vel * 0.19;

  // Generate short noise burst and bandpass it simply
  const tmp = new Float64Array(len);
  for (let i = 0; i < len; i++) {
    const t = i / SR;
    tmp[i] = randSigned() * Math.exp(-t * 42.0);
  }
  applyBiquad(tmp, makeBiquad("bpf", 1850, 1.3));

  for (let i = 0; i < len; i++) {
    const idx = startIdx + i;
    if (idx >= TOTAL_SAMPLES) break;
    const t = i / SR;
    const wood = (Math.sin(wWood * i) + 0.4 * Math.sin(wWood2 * i)) * Math.exp(-t * 68.0) * 0.55;
    const v = (tmp[i] * 1.3 + wood) * gain;
    addPan(stemDrums, idx, v, pan);
  }
}

function renderShaker(startSec, vel = 0.25, pan = -0.18) {
  const startIdx = Math.floor(startSec * SR);
  const len = Math.floor(0.065 * SR);
  const tmp = new Float64Array(len);
  const attS = Math.floor(0.008 * SR);
  for (let i = 0; i < len; i++) {
    const t = i / SR;
    const att = i < attS ? i / attS : 1.0;
    tmp[i] = randSigned() * att * Math.exp(-t * 52.0);
  }
  applyBiquad(tmp, makeBiquad("hpf", 6200, 0.707));
  applyBiquad(tmp, makeBiquad("lpf", 11500, 0.707));

  const gain = vel * 0.11;
  for (let i = 0; i < len; i++) {
    const idx = startIdx + i;
    if (idx >= TOTAL_SAMPLES) break;
    addPan(stemDrums, idx, tmp[i] * gain, pan);
  }
}

// Soft airy transition swell (filtered pink-ish noise rising smoothly)
function renderSwell(endSec, durSec = 1.4, vel = 0.22) {
  const startSec = Math.max(0, endSec - durSec);
  const startIdx = Math.floor(startSec * SR);
  const len = Math.floor((durSec + 0.35) * SR);
  const tmpL = new Float64Array(len);
  const tmpR = new Float64Array(len);
  let bL = 0, bR = 0;
  for (let i = 0; i < len; i++) {
    const t = i / SR;
    bL = 0.92 * bL + 0.08 * randSigned();
    bR = 0.92 * bR + 0.08 * randSigned();
    let env;
    if (t < durSec) {
      const p = t / durSec;
      env = Math.pow(p, 2.4);
    } else {
      env = Math.exp(-(t - durSec) * 9.0);
    }
    tmpL[i] = bL * env;
    tmpR[i] = bR * env;
  }
  applyBiquad(tmpL, makeBiquad("bpf", 1400, 0.9));
  applyBiquad(tmpR, makeBiquad("bpf", 1550, 0.9));

  for (let i = 0; i < len; i++) {
    const idx = startIdx + i;
    if (idx >= TOTAL_SAMPLES) break;
    stemFx[0][idx] += tmpL[i] * vel;
    stemFx[1][idx] += tmpR[i] * vel;
  }
}

// ---------------------------------------------------------------------------
// 6. Musical Composition — 27 Bars (0.0s -> 67.63s) Synced to the 8 Acts
// ---------------------------------------------------------------------------
// MIDI Reference:
// D2=38, E2=40, F#2=42, G2=43, A2=45, B2=47, C#3=49, D3=50, E3=52, F#3=54, G3=55, A3=57, B3=59
// C#4=61, D4=62, E4=64, F#4=66, G4=67, A4=69, B4=71, C#5=73, D5=74, E5=76, F#5=78, A5=81

const PROG_A = [
  // Dmaj9
  { bass: 38, pad: [50, 57, 64, 66], keys: [50, 57, 61, 64, 66], arp: [66, 69, 73, 74, 76, 73, 69, 66] },
  // Aadd9/C#
  { bass: 37, pad: [49, 57, 61, 64], keys: [49, 57, 59, 64, 66], arp: [64, 69, 71, 73, 76, 73, 71, 64] },
  // Bm9
  { bass: 35, pad: [47, 54, 61, 62], keys: [47, 57, 61, 62, 66], arp: [62, 66, 69, 73, 74, 73, 69, 66] },
  // Gmaj9 -> A13sus4
  { bass: 43, bass2: 45, pad: [55, 59, 62, 66], keys: [55, 59, 62, 66, 69], keys2: [55, 59, 62, 64, 69], arp: [66, 69, 71, 74, 76, 74, 71, 69] },
];

const PROG_B = [
  // Gmaj9
  { bass: 43, pad: [55, 59, 62, 66], keys: [55, 59, 62, 66, 69], arp: [66, 71, 74, 76, 78, 76, 74, 71] },
  // A6/9
  { bass: 45, pad: [57, 61, 64, 66], keys: [57, 59, 61, 64, 66], arp: [64, 69, 73, 76, 78, 76, 73, 69] },
  // F#m11
  { bass: 42, pad: [54, 57, 61, 64], keys: [54, 57, 59, 61, 64], arp: [64, 69, 71, 73, 76, 73, 71, 69] },
  // Bm9
  { bass: 47, pad: [54, 57, 61, 62], keys: [47, 57, 61, 62, 66], arp: [66, 69, 73, 74, 78, 74, 73, 69] },
];

// Gentle tasteful melodic motifs (bar offset -> [beat, midi, vel])
const MELODY_PHRASE_1 = [
  [0.5, 78, 0.44], [1.5, 76, 0.38], [2.0, 74, 0.46], [3.0, 69, 0.36],
  [4.5, 73, 0.42], [5.5, 74, 0.44], [6.5, 76, 0.46],
  [8.0, 78, 0.48], [9.0, 76, 0.40], [10.0, 74, 0.44], [11.0, 73, 0.38],
  [12.0, 71, 0.42], [13.5, 74, 0.44], [14.5, 76, 0.42],
];

const MELODY_PHRASE_2 = [
  [0.0, 78, 0.48], [1.0, 81, 0.44], [2.0, 78, 0.42], [2.5, 76, 0.36], [3.0, 74, 0.46],
  [4.5, 76, 0.44], [5.5, 73, 0.40], [6.5, 69, 0.38],
  [8.0, 74, 0.46], [9.0, 76, 0.44], [10.0, 78, 0.48], [11.0, 76, 0.40],
  [12.0, 74, 0.46], [13.0, 73, 0.40], [14.0, 71, 0.42], [15.0, 73, 0.38],
];

function schedulePhraseMelody(startBar, phrase, scaleVel = 1.0) {
  for (const [beatOff, midi, vel] of phrase) {
    const t = startBar * BAR + beatOff * BEAT + randSigned() * 0.004;
    if (t < 63.0) {
      renderPluck(t, midi, vel * scaleVel, -0.14 + randSigned() * 0.12);
    }
  }
}

// Schedule Bars 0..24 (0.0s -> 62.5s)
for (let bar = 0; bar < 25; bar++) {
  const tBar = bar * BAR;
  const isProgB = (bar >= 8 && bar < 12) || (bar >= 16 && bar < 20);
  const prog = isProgB ? PROG_B : PROG_A;
  const ch = prog[bar % 4];

  // Dynamic energy per act
  const isIntro = bar < 4;            // 0..10s: Act 1-2 (Homepage & Setup)
  const isBuild = bar >= 4 && bar < 8; // 10..20s: Act 2-3 (Setup & Disambiguation)
  const isGroove1 = bar >= 8 && bar < 14; // 20..35s: Act 4-5 (Autonomous Loop & Provenance)
  const isPeak = bar >= 14 && bar < 22;   // 35..55s: Act 6-7 (Graph, Timeline, Table, Copilot)
  const isCooldown = bar >= 22;           // 55..62.5s: Act 8 (Radar & Dark Mode)

  // --- Pad ---
  const padVel = isIntro ? 0.44 : isBuild ? 0.46 : isPeak ? 0.50 : 0.44;
  renderPadChord(tBar, BAR, ch.pad, padVel);

  // --- Felt Rhodes Chords ---
  const keyVel = isIntro ? 0.62 : isBuild ? 0.66 : isPeak ? 0.72 : 0.66;
  if (ch.keys2) {
    renderChord(tBar, BEAT * 2.1, ch.keys, keyVel, 22);
    renderChord(tBar + BEAT * 2, BEAT * 2.1, ch.keys2, keyVel * 0.94, 20);
  } else {
    renderChord(tBar, BAR * 0.96, ch.keys, keyVel, 20);
    // Gentle syncopated warm re-voicing on beat 3.5 during groove/peak
    if ((isGroove1 || isPeak) && bar % 2 === 1) {
      renderChord(tBar + BEAT * 2.5, BEAT * 1.4, ch.keys.slice(1), keyVel * 0.58, 12);
    }
  }

  // --- Deep Warm Bass ---
  if (!isIntro || bar === 3) {
    const bVel = isIntro ? 0.42 : isBuild ? 0.64 : isPeak ? 0.78 : isCooldown ? 0.65 : 0.72;
    if (ch.bass2) {
      renderBassNote(tBar, BEAT * 1.9, ch.bass, bVel);
      renderBassNote(tBar + BEAT * 2, BEAT * 1.9, ch.bass2, bVel * 0.96);
    } else if (isGroove1 || isPeak) {
      // Gentle rhythmic bass pulse
      renderBassNote(tBar, BEAT * 2.3, ch.bass, bVel);
      renderBassNote(tBar + BEAT * 2.5, BEAT * 1.4, ch.bass, bVel * 0.82);
    } else {
      renderBassNote(tBar, BAR * 0.94, ch.bass, bVel);
    }
  }

  // --- Subtle Soft Percussion ---
  if (isBuild) {
    // Half-density gentle heartbeat kick + soft shaker
    renderKick(tBar, 0.54);
    renderKick(tBar + BEAT * 2.5, 0.42);
    for (let s = 0; s < 8; s++) {
      const swing = (s % 2 === 1) ? 0.012 : 0;
      const v = (s % 2 === 0) ? 0.22 : 0.14;
      renderShaker(tBar + s * (BEAT / 2) + swing, v, -0.20);
    }
  } else if (isGroove1 || isPeak || (isCooldown && bar < 24)) {
    const dScale = isPeak ? 1.0 : isGroove1 ? 0.92 : 0.72;
    // Soft modern chill-tech kick pattern
    renderKick(tBar, 0.76 * dScale);
    renderKick(tBar + BEAT * 1.5, 0.44 * dScale);
    renderKick(tBar + BEAT * 2.5, 0.66 * dScale);
    if (bar % 2 === 1 && isPeak) {
      renderKick(tBar + BEAT * 3.75, 0.36 * dScale);
    }
    // Woody soft rimshot on beats 2 and 4
    renderRim(tBar + BEAT * 1.0, 0.48 * dScale, 0.08);
    renderRim(tBar + BEAT * 3.0, 0.50 * dScale, 0.08);
    // Airy swung 16th shaker
    for (let s = 0; s < 16; s++) {
      const swing = (s % 2 === 1) ? 0.011 : 0;
      const accent = (s % 4 === 0) ? 0.25 : (s % 4 === 2) ? 0.20 : 0.11;
      renderShaker(tBar + s * (BEAT / 4) + swing, accent * dScale, -0.22 + (s % 2) * 0.06);
    }
  } else if (bar === 24) {
    // Gentle drop-out bar leading into Dark Mode & Outro
    renderKick(tBar, 0.56);
    renderRim(tBar + BEAT * 1.0, 0.34, 0.08);
  }

  // --- Sparkling Soft 8th-Note Arpeggio (Peak Showcase: Bars 14..21) ---
  if (isPeak) {
    const arp = ch.arp;
    for (let step = 0; step < 8; step++) {
      const t = tBar + step * (BEAT / 2) + randSigned() * 0.003;
      const v = (step % 2 === 0 ? 0.23 : 0.15) * (0.9 + rand() * 0.16);
      renderPluck(t, arp[step], v, 0.34 + (step % 2 === 0 ? 0.06 : -0.04));
    }
  } else if (isIntro && (bar === 1 || bar === 3)) {
    // Delicate sparse intro sparkles
    renderPluck(tBar + BEAT * 1.5, ch.arp[2], 0.24, 0.22);
    renderPluck(tBar + BEAT * 3.0, ch.arp[4], 0.28, -0.18);
  }
}

// Schedule melodic phrases across key narrative acts
schedulePhraseMelody(4, MELODY_PHRASE_1, 0.72);  // Bars 4..7: Disambiguation
schedulePhraseMelody(8, MELODY_PHRASE_2, 0.92);  // Bars 8..11: Autonomous Execution
schedulePhraseMelody(12, MELODY_PHRASE_1, 0.88); // Bars 12..15: Report & Graph start
schedulePhraseMelody(16, MELODY_PHRASE_2, 1.00); // Bars 16..19: Ecosystem, Table & Copilot
schedulePhraseMelody(20, MELODY_PHRASE_1, 0.80); // Bars 20..23: Copilot -> Radar

// Soft airy transition swells (subtle, classy)
renderSwell(8 * BAR, 1.2, 0.085);   // 20.0s -> Autonomous Agent launches!
renderSwell(14 * BAR, 1.2, 0.095);  // 35.0s -> Citation Graph showcase!
renderSwell(25 * BAR, 1.4, 0.075);  // 62.5s -> Dark Mode & Outro resolve!

// --- Bar 25..27 (62.5s -> 67.63s): Lush Resolving Final Dmaj9 Chord on Outro Card ---
const tOutro = 25 * BAR; // 62.5s
renderPadChord(tOutro, 4.2, [50, 57, 62, 66, 69], 0.46);
renderBassNote(tOutro, 4.2, 38, 0.62); // Warm D2
renderChord(tOutro, 4.4, [50, 57, 61, 64, 66, 69], 0.68, 34); // Wide expressive harp-like roll!
// Final gentle ascending brand chime on the CiteTrace Outro Card (~63.75s - 65.0s)
renderPluck(tOutro + BEAT * 2.0, 74, 0.42, -0.12); // D5
renderPluck(tOutro + BEAT * 2.75, 76, 0.40, 0.04); // E5
renderPluck(tOutro + BEAT * 3.5, 78, 0.48, 0.18);  // F#5
renderPluck(tOutro + BEAT * 4.5, 81, 0.34, 0.00);  // A5 airy tail

// ---------------------------------------------------------------------------
// 7. Stem Processing: Sculpting EQ, Dotted-8th Delay, Sidechain & Freeverb
// ---------------------------------------------------------------------------
console.log("Sculpting stem EQ & stereo delay...");

// Warm lowpass on Rhodes & Pad & Bass
applyBiquad(stemKeys[0], makeBiquad("lpf", 2500, 0.65));
applyBiquad(stemKeys[1], makeBiquad("lpf", 2500, 0.65));
applyBiquad(stemKeys[0], makeBiquad("hpf", 135, 0.707));
applyBiquad(stemKeys[1], makeBiquad("hpf", 135, 0.707));

applyBiquad(stemPad[0], makeBiquad("lpf", 920, 0.65));
applyBiquad(stemPad[1], makeBiquad("lpf", 920, 0.65));
applyBiquad(stemPad[0], makeBiquad("hpf", 140, 0.707));
applyBiquad(stemPad[1], makeBiquad("hpf", 140, 0.707));

applyBiquad(stemBass[0], makeBiquad("lpf", 230, 0.72));
applyBiquad(stemBass[1], makeBiquad("lpf", 230, 0.72));

applyBiquad(stemPluck[0], makeBiquad("lpf", 4200, 0.707));
applyBiquad(stemPluck[1], makeBiquad("lpf", 4200, 0.707));

// Dotted-8th stereo ping-pong delay on Pluck stem (signature chill-tech sheen)
const dL = Math.floor(BEAT * 0.75 * SR); // dotted 8th
const dR = Math.floor(BEAT * 0.50 * SR); // 8th
const delL = new Float64Array(TOTAL_SAMPLES);
const delR = new Float64Array(TOTAL_SAMPLES);
let lpDL = 0, lpDR = 0;
for (let i = 0; i < TOTAL_SAMPLES; i++) {
  const fbL = i >= dR ? delR[i - dR] * 0.34 : 0;
  const fbR = i >= dL ? delL[i - dL] * 0.34 : 0;
  lpDL = 0.76 * lpDL + 0.24 * (stemPluck[0][i] + fbL);
  lpDR = 0.76 * lpDR + 0.24 * (stemPluck[1][i] + fbR);
  delL[i] = lpDL;
  delR[i] = lpDR;
}
for (let i = 0; i < TOTAL_SAMPLES; i++) {
  stemPluck[0][i] += delL[i] * 0.34;
  stemPluck[1][i] += delR[i] * 0.34;
}

// Gentle kick sidechain ducking on Bass & Pad for clean modern punch
const duckEnv = new Float64Array(TOTAL_SAMPLES).fill(1.0);
const duckLen = Math.floor(0.19 * SR);
for (const kt of kickTimes) {
  const start = Math.floor(kt * SR);
  for (let i = 0; i < duckLen; i++) {
    const idx = start + i;
    if (idx >= TOTAL_SAMPLES) break;
    const p = i / duckLen;
    const dip = 1.0 - 0.30 * Math.pow(1.0 - p, 1.8);
    if (dip < duckEnv[idx]) duckEnv[idx] = dip;
  }
}
for (let i = 0; i < TOTAL_SAMPLES; i++) {
  stemBass[0][i] *= duckEnv[i];
  stemBass[1][i] *= duckEnv[i];
  const padDuck = 0.65 + 0.35 * duckEnv[i];
  stemPad[0][i] *= padDuck;
  stemPad[1][i] *= padDuck;
}

// Stereo Freeverb Hall Reverb (4 damped combs + 2 allpass per channel)
console.log("Applying stereo Freeverb hall reverb...");
function freeverbChannel(input, delayOffset) {
  const combDelays = [1557, 1617, 1491, 1422].map((d) => d + delayOffset);
  const apDelays = [225, 556].map((d) => d + delayOffset);
  const combFeedback = 0.80;
  const damp = 0.42;

  const acc = new Float64Array(TOTAL_SAMPLES);
  for (const d of combDelays) {
    const buf = new Float64Array(d);
    let ptr = 0;
    let filt = 0;
    for (let i = 0; i < TOTAL_SAMPLES; i++) {
      const y = buf[ptr];
      filt = y * (1 - damp) + filt * damp;
      buf[ptr] = input[i] + filt * combFeedback;
      acc[i] += y;
      ptr++;
      if (ptr >= d) ptr = 0;
    }
  }
  // 2 cascaded allpass diffusers
  let sig = acc;
  for (const d of apDelays) {
    const buf = new Float64Array(d);
    const out = new Float64Array(TOTAL_SAMPLES);
    let ptr = 0;
    const g = 0.5;
    for (let i = 0; i < TOTAL_SAMPLES; i++) {
      const bufOut = buf[ptr];
      const inp = sig[i];
      out[i] = bufOut - g * inp;
      buf[ptr] = inp + g * bufOut;
      ptr++;
      if (ptr >= d) ptr = 0;
    }
    sig = out;
  }
  return sig;
}

// Build reverb send bus
const sendL = new Float64Array(TOTAL_SAMPLES);
const sendR = new Float64Array(TOTAL_SAMPLES);
for (let i = 0; i < TOTAL_SAMPLES; i++) {
  sendL[i] = stemKeys[0][i] * 0.28 + stemPluck[0][i] * 0.34 + stemPad[0][i] * 0.48 + stemFx[0][i] * 0.40;
  sendR[i] = stemKeys[1][i] * 0.28 + stemPluck[1][i] * 0.34 + stemPad[1][i] * 0.48 + stemFx[1][i] * 0.40;
}
const revL = freeverbChannel(sendL, 0);
const revR = freeverbChannel(sendR, 29);

// ---------------------------------------------------------------------------
// 8. Final Mix, Master Bus Saturation, Smooth Fades & 24-bit Stereo WAV Output
// ---------------------------------------------------------------------------
console.log("Mastering & writing 24-bit 48kHz stereo WAV...");
const mixL = new Float64Array(TOTAL_SAMPLES);
const mixR = new Float64Array(TOTAL_SAMPLES);

const fadeInS = Math.floor(0.65 * SR);
const fadeOutStart = Math.floor(65.4 * SR);
const fadeOutLen = TOTAL_SAMPLES - fadeOutStart;

for (let i = 0; i < TOTAL_SAMPLES; i++) {
  let l = stemKeys[0][i] * 1.18
    + stemPluck[0][i] * 0.95
    + stemPad[0][i] * 0.78
    + stemBass[0][i] * 0.94
    + stemDrums[0][i] * 0.50
    + stemFx[0][i] * 0.65
    + revL[i] * 0.15;

  let r = stemKeys[1][i] * 1.18
    + stemPluck[1][i] * 0.95
    + stemPad[1][i] * 0.78
    + stemBass[1][i] * 0.94
    + stemDrums[1][i] * 0.50
    + stemFx[1][i] * 0.65
    + revR[i] * 0.15;

  // Smooth fade-in and natural tail fade-out
  if (i < fadeInS) {
    const g = 0.5 - 0.5 * Math.cos((Math.PI * i) / fadeInS);
    l *= g;
    r *= g;
  } else if (i >= fadeOutStart) {
    const p = (i - fadeOutStart) / fadeOutLen;
    const g = 0.5 + 0.5 * Math.cos(Math.PI * p);
    l *= g;
    r *= g;
  }

  mixL[i] = l;
  mixR[i] = r;
}

// DC-block HPF at 26Hz
applyBiquad(mixL, makeBiquad("hpf", 26, 0.707));
applyBiquad(mixR, makeBiquad("hpf", 26, 0.707));

// Warm soft-clipping tape saturation + peak normalize to -2.0 dBFS before ffmpeg loudnorm
let peak = 1e-9;
for (let i = 0; i < TOTAL_SAMPLES; i++) {
  mixL[i] = Math.tanh(mixL[i] * 1.12) / 1.12;
  mixR[i] = Math.tanh(mixR[i] * 1.12) / 1.12;
  const a = Math.max(Math.abs(mixL[i]), Math.abs(mixR[i]));
  if (a > peak) peak = a;
}
const normGain = 0.79 / peak; // -2.0 dBFS peak headroom

// Write 16-bit PCM WAV (clean, universal)
const numChannels = 2;
const bitsPerSample = 16;
const byteRate = SR * numChannels * (bitsPerSample / 8);
const blockAlign = numChannels * (bitsPerSample / 8);
const dataBytes = TOTAL_SAMPLES * blockAlign;
const buf = Buffer.alloc(44 + dataBytes);

buf.write("RIFF", 0);
buf.writeUInt32LE(36 + dataBytes, 4);
buf.write("WAVE", 8);
buf.write("fmt ", 12);
buf.writeUInt32LE(16, 16);
buf.writeUInt16LE(1, 20); // PCM
buf.writeUInt16LE(numChannels, 22);
buf.writeUInt32LE(SR, 24);
buf.writeUInt32LE(byteRate, 28);
buf.writeUInt16LE(blockAlign, 32);
buf.writeUInt16LE(bitsPerSample, 34);
buf.write("data", 36);
buf.writeUInt32LE(dataBytes, 40);

let off = 44;
for (let i = 0; i < TOTAL_SAMPLES; i++) {
  const sL = Math.max(-1, Math.min(1, mixL[i] * normGain));
  const sR = Math.max(-1, Math.min(1, mixR[i] * normGain));
  buf.writeInt16LE(Math.round(sL * 32767), off);
  buf.writeInt16LE(Math.round(sR * 32767), off + 2);
  off += 4;
}

fs.writeFileSync(OUT_WAV, buf);
console.log(`Generated: ${OUT_WAV} (${DURATION}s, 48kHz stereo, peak=${peak.toFixed(3)})`);
