/* global Buffer, __dirname */
/**
 * Genera los sonidos de la app (WAV mono 16 bits) a partir de tonos sintetizados.
 * Uso: node scripts/generate-sounds.js
 */
const fs = require('fs');
const path = require('path');

const RATE = 44100;

function tone(notes) {
  const total = notes.reduce((a, n) => Math.max(a, n.start + n.dur), 0);
  const samples = new Float32Array(Math.ceil(total * RATE));
  for (const n of notes) {
    const start = Math.floor(n.start * RATE);
    const len = Math.floor(n.dur * RATE);
    for (let i = 0; i < len; i++) {
      const t = i / RATE;
      const attack = Math.min(1, t / 0.005);
      const release = Math.exp(-t * (n.decay ?? 9));
      const v = Math.sin(2 * Math.PI * n.freq * t) * 0.7 + Math.sin(4 * Math.PI * n.freq * t) * 0.15;
      samples[start + i] += v * attack * release * (n.gain ?? 0.35);
    }
  }
  return samples;
}

function wav(samples) {
  const buf = Buffer.alloc(44 + samples.length * 2);
  buf.write('RIFF', 0);
  buf.writeUInt32LE(36 + samples.length * 2, 4);
  buf.write('WAVEfmt ', 8);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(1, 22);
  buf.writeUInt32LE(RATE, 24);
  buf.writeUInt32LE(RATE * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write('data', 36);
  buf.writeUInt32LE(samples.length * 2, 40);
  samples.forEach((s, i) => buf.writeInt16LE(Math.round(Math.max(-1, Math.min(1, s)) * 32767), 44 + i * 2));
  return buf;
}

const SOUNDS = {
  tick: [{ freq: 1320, start: 0, dur: 0.06, decay: 40, gain: 0.25 }],
  tap: [{ freq: 880, start: 0, dur: 0.05, decay: 50, gain: 0.2 }],
  correct: [
    { freq: 784, start: 0, dur: 0.18 },
    { freq: 1175, start: 0.08, dur: 0.25 },
  ],
  wrong: [
    { freq: 330, start: 0, dur: 0.22, decay: 7 },
    { freq: 247, start: 0.1, dur: 0.28, decay: 7 },
  ],
  complete: [
    { freq: 659, start: 0, dur: 0.2 },
    { freq: 880, start: 0.1, dur: 0.2 },
    { freq: 1319, start: 0.2, dur: 0.45, decay: 5 },
  ],
};

const out = path.join(__dirname, '..', 'assets', 'sounds');
fs.mkdirSync(out, { recursive: true });
for (const [name, notes] of Object.entries(SOUNDS)) {
  fs.writeFileSync(path.join(out, `${name}.wav`), wav(tone(notes)));
  console.log('ok', name);
}
