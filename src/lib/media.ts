import type { Feature } from './capabilities';

export type Input = 'camera' | 'microphone';
type DeviceSetting = { enabled: boolean; deviceId: string };
export type Settings = { name: string; trusted: boolean; access: Partial<Record<Feature,boolean>> } & Record<Input, DeviceSetting>;
export type Capture = {
  type: 'image' | 'audio' | 'video';
  duration: number | null;
  audio: boolean;
  token: string;
};

export const storageKey = 'portal.viewer';

function readDevice(value?: Partial<DeviceSetting> | string): DeviceSetting {
  // Older viewers stored the device ID directly, with an empty string for off.
  if (typeof value === 'string') return { enabled: !!value, deviceId: value || 'default' };
  if (typeof value?.deviceId !== 'string' || !value.deviceId)
    return { enabled: false, deviceId: 'default' };
  return { enabled: value.enabled === true, deviceId: value.deviceId };
}

export function defaultSettings(): Settings {
  return { name: '', trusted: false, access: {}, camera: readDevice(), microphone: readDevice() };
}

export function loadSettings(): Settings {
  let saved: Partial<{ name: string; access: Settings['access'] } & Record<Input, DeviceSetting | string>> = {};
  try { saved = JSON.parse(localStorage.getItem(storageKey) || '{}') || {}; } catch {}
  const suffix = crypto.getRandomValues(new Uint32Array(1))[0].toString(16).padStart(8, '0').slice(0, 6);
  const settings = {
    name: typeof saved.name === 'string' && saved.name.trim() ? saved.name.trim().slice(0, 64) : 'Device ' + suffix,
    trusted: false, // Approval lasts for this open tab only.
    access: saved.access && typeof saved.access === 'object' ? saved.access : {},
    camera: readDevice(saved.camera),
    microphone: readDevice(saved.microphone)
  };
  if (!saved.name) {
    try { localStorage.setItem(storageKey, JSON.stringify(settings)); } catch {}
  }
  return settings;
}

export function browserIdentity() {
  const key = 'portal.identity';
  const generated = Array.from(crypto.getRandomValues(new Uint8Array(32)), n => n.toString(16).padStart(2, '0')).join('');
  try {
    const saved = localStorage.getItem(key);
    if (saved && /^[a-f0-9]{64}$/.test(saved)) return saved;
    localStorage.setItem(key, generated);
  } catch { /* Ephemeral identity when storage is unavailable. */ }
  return generated;
}

export function device(id: string): MediaTrackConstraints | boolean {
  if (!id) return false;
  return id === 'default' ? true : { deviceId: { exact: id } };
}

function stop(stream: MediaStream) {
  for (const track of stream.getTracks()) track.stop();
}

async function image(stream: MediaStream, signal: AbortSignal): Promise<Blob> {
  const video = document.createElement('video');
  video.muted = true;
  video.playsInline = true;
  video.srcObject = stream;
  try {
    await video.play();
    signal.throwIfAborted();
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d')!.drawImage(video, 0, 0);
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error('Encoding failed')), 'image/jpeg', 0.9);
    });
  } finally {
    video.srcObject = null;
  }
}

function record(stream: MediaStream, duration: number, signal: AbortSignal): Promise<Blob> {
  const video = stream.getVideoTracks().length > 0;
  const formats = video ? ['video/webm', 'video/mp4'] : ['audio/webm', 'audio/mp4', 'audio/ogg'];
  const mimeType = formats.find(format => MediaRecorder.isTypeSupported(format));
  if (!mimeType) throw new Error('Unsupported recording format');
  const recorder = new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 2_000_000, audioBitsPerSecond: 96_000 });
  return new Promise((resolve, reject) => {
    const chunks: Blob[] = [];
    recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    recorder.onerror = () => reject(new Error('Recording failed'));
    recorder.onstop = () => {
      clearTimeout(timer);
      if (chunks.length) resolve(new Blob(chunks, { type: mimeType }));
      else reject(new Error('Empty recording'));
    };
    recorder.start();
    const timer = window.setTimeout(() => {
      if (recorder.state !== 'inactive') recorder.stop();
    }, duration * 1000);
    signal.addEventListener('abort', () => {
      clearTimeout(timer);
      if (recorder.state !== 'inactive') recorder.stop();
      reject(signal.reason);
    }, { once: true });
  });
}

export async function capture(job: Capture, settings: Settings, signal: AbortSignal): Promise<Blob> {
  const camera = job.type !== 'audio';
  const microphone = job.type === 'audio' || job.audio;
  if ((camera && !settings.camera.enabled) || (microphone && !settings.microphone.enabled)) {
    throw new DOMException('Input disabled', 'NotAllowedError');
  }
  // Show the indicator before opening any device, including for still images.
  await new Promise(resolve => setTimeout(resolve, 1000));
  signal.throwIfAborted();
  const stream = await navigator.mediaDevices.getUserMedia({
    video: camera && device(settings.camera.deviceId),
    audio: microphone && device(settings.microphone.deviceId)
  });
  const release = () => stop(stream);
  try {
    // A browser permission prompt can outlive cancellation or disconnection.
    signal.throwIfAborted();
    signal.addEventListener('abort', release, { once: true });
    if (camera !== !!stream.getVideoTracks().length || microphone !== !!stream.getAudioTracks().length)
      throw new Error('Missing input');
    return await (job.type === 'image' ? image(stream, signal) : record(stream, job.duration ?? 5, signal));
  } finally {
    signal.removeEventListener('abort', release);
    release();
  }
}
