import { makeProject } from '@motion-canvas/core';
import render03Scene from './scenes/render03Scene?scene';
import voiceoverAudio from './audio/voiceover.wav';

const DISALLOWED_AUDIO_EXTENSIONS = ['.mp3', '.aac', '.m4a', '.ogg', '.opus', '.flac'];

/**
 * Guard against compressed audio imports in Motion Canvas.
 *
 * MP3/AAC encoders prepend 528-1,152 priming samples (11-24 ms) and VBR seeks
 * drift progressively against waitUntil() markers. Only uncompressed linear
 * PCM `.wav` (48000 Hz, pcm_s16le, stereo) guarantees zero-drift sample-exact
 * synchronization between the browser waveform editor and FFmpeg muxing.
 */
export function assertWavAudioPath(audioPath: string): string {
  const normalized = audioPath.split('?')[0].split('#')[0].trim().toLowerCase();
  if (!normalized.endsWith('.wav')) {
    const matched = DISALLOWED_AUDIO_EXTENSIONS.find((ext) => normalized.endsWith(ext));
    const found = matched ?? (normalized.includes('.') ? normalized.slice(normalized.lastIndexOf('.')) : 'unknown');
    throw new Error(
      `Motion Canvas requires uncompressed 48000 Hz pcm_s16le .wav audio; got "${audioPath}" (${found}). ` +
        `Transcode first: ffmpeg -y -i input${found} -acodec pcm_s16le -ar 48000 -ac 2 src/audio/voiceover.wav`,
    );
  }
  return audioPath;
}

const guardedAudio = assertWavAudioPath(voiceoverAudio);

export default makeProject({
  name: 'studio-render-03',
  scenes: [render03Scene],
  audio: guardedAudio,
  variables: {
    accentHex: '#E05A2B',
    lineHex: '#F5C443',
  },
});
