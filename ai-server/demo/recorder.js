// Records the microphone in the browser and returns 16 kHz mono WAV,
// the format the server (and Azure) expects. Used by /demo and /session.
// Browsers allow the microphone only on http://localhost or HTTPS.
const HanziRecorder = (() => {
  const RATE = 16000;
  let current = null;

  async function start() {
    if (!navigator.mediaDevices) {
      throw new Error("The microphone only works on http://localhost.");
    }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const context = new AudioContext();
    const source = context.createMediaStreamSource(stream);
    const node = context.createScriptProcessor(4096, 1, 1);
    const chunks = [];
    node.onaudioprocess = (e) => chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
    source.connect(node); node.connect(context.destination);
    current = { stream, context, node, chunks };
  }

  function stop() {
    const { stream, context, node, chunks } = current;
    current = null;
    node.disconnect(); stream.getTracks().forEach((t) => t.stop());
    const samples = downsample(concat(chunks), context.sampleRate, RATE);
    context.close();
    return new Blob([wav(samples, RATE)], { type: "audio/wav" });
  }

  function concat(chunks) {
    const out = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
    let i = 0; for (const c of chunks) { out.set(c, i); i += c.length; }
    return out;
  }

  function downsample(samples, from, to) {
    if (from === to) return samples;
    const ratio = from / to, out = new Float32Array(Math.floor(samples.length / ratio));
    for (let i = 0; i < out.length; i++) {   // average each block: a simple low-pass
      const a = Math.floor(i * ratio), b = Math.floor((i + 1) * ratio);
      let sum = 0; for (let k = a; k < b; k++) sum += samples[k];
      out[i] = sum / (b - a);
    }
    return out;
  }

  function wav(samples, rate) {
    const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
    const text = (o, s) => [...s].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)));
    text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE");
    text(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
    view.setUint16(22, 1, true); view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
    view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    text(36, "data"); view.setUint32(40, samples.length * 2, true);
    samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true));
    return view.buffer;
  }

  return { start, stop, isRecording: () => current !== null };
})();
