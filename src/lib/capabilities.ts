import type { Settings } from './media';

export const statuses = ['available', 'granted', 'prompt', 'denied', 'disabled', 'unsupported', 'unknown'] as const;
export type Status = typeof statuses[number];
export const features = [
  'camera', 'microphone', 'speaker', 'speaker_selection', 'bluetooth', 'usb', 'serial', 'hid', 'midi',
  'geolocation', 'motion', 'orientation', 'nfc', 'webgpu', 'webgl', 'webassembly',
  'language_model', 'speech_synthesis', 'media_recorder'
] as const;
export type Feature = typeof features[number];
export type Capabilities = Record<Feature, Status>;
export type Discovery = {capture: Partial<Capabilities>; sandboxed: Capabilities; trusted: Capabilities};

export const permissionOptions: [Feature, string][] = [
  ['bluetooth', 'Bluetooth'], ['usb', 'USB'], ['serial', 'Serial'], ['hid', 'HID'],
  ['midi', 'MIDI'], ['geolocation', 'Location'], ['motion', 'Motion & orientation'],
  ['webgpu', 'WebGPU'], ['language_model', 'On-device AI']
];

// Only offer switches for controls the current browser recognizes.
// Motion and orientation share sensor directives, so use a single preference.
const directives: Partial<Record<Feature, string[]>> = {
  camera:['camera'], microphone:['microphone'],
  bluetooth:['bluetooth'], usb:['usb'], serial:['serial'], hid:['hid'], midi:['midi'],
  geolocation:['geolocation'], motion:['accelerometer', 'gyroscope', 'magnetometer'],
  language_model:['language-model'], webgpu:['webgpu']
};
type Policy = {features?: () => string[]; allowsFeature: (name: string) => boolean};
export function policy() {
  const doc = document as Document & {featurePolicy?: Policy; permissionsPolicy?: Policy};
  return doc.permissionsPolicy ?? doc.featurePolicy;
}
export function controllable(key: Feature) {
  const supported = policy()?.features?.();
  return !!supported && !!directives[key]?.every(name => supported.includes(name));
}

export function allowed(settings: Settings, key: Feature) {
  if (key === 'camera' || key === 'microphone') return settings[key].enabled;
  if (key === 'orientation') key = 'motion';
  return settings.access[key] === true;
}

export function permissions(settings: Settings, host: string) {
  const supported = policy()?.features?.();
  // Playback is always delegated. Only a trusted origin may request output selection.
  const rules = ['autoplay ' + (host || '*')];
  if (!supported || supported.includes('speaker-selection'))
    rules.push('speaker-selection ' + (host || "'none'"));
  for (const [key, names] of Object.entries(directives)) {
    for (const name of names) {
      if (supported && !supported.includes(name)) continue;
      rules.push(name + ' ' + (host && allowed(settings, key as Feature) ? host : "'none'"));
    }
  }
  return rules.join('; ');
}

export function initial(status: Status): Capabilities {
  return Object.fromEntries(features.map(key => [key, status])) as Capabilities;
}

export function monitorCapture(callback: (states: Partial<Capabilities>) => void) {
  const cleanup = new AbortController();
  const {signal} = cleanup;
  const current: Partial<Capabilities> = {};
  for (const key of ['camera', 'microphone'] as const) {
    if (typeof navigator.mediaDevices?.getUserMedia !== 'function') {
      current[key] = 'unsupported';
      continue;
    }
    current[key] = 'unknown';
    void navigator.permissions?.query({name: key as PermissionName}).then(permission => {
      const change = () => {
        if (signal.aborted) return;
        current[key] = permission.state;
        callback({...current});
      };
      permission.addEventListener('change', change, {signal});
      change();
    }).catch(() => {});
  }
  callback(current);
  return () => cleanup.abort();
}
