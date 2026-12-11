import gsap from 'gsap';
import { SplitText } from 'gsap/SplitText';
import { MorphSVGPlugin } from 'gsap/MorphSVGPlugin';
import { Flip } from 'gsap/Flip';
import { animate, type AnimationPlaybackControls } from 'motion';
import { createTimeline } from 'animejs';
import lottie, { type AnimationItem } from 'lottie-web';
import { getProject } from '@theatre/core';

gsap.registerPlugin(SplitText, MorphSVGPlugin, Flip);

export interface DeterministicSeekAdapter {
  name: string;
  seekFrame: (frame: number, fps: number) => void | Promise<void>;
  destroy?: () => void;
}

declare global {
  interface Window {
    __STUDIO_SEEK__?: (frame: number, fps: number) => Promise<void>;
    __STUDIO_ADAPTERS__?: DeterministicSeekAdapter[];
  }
}

function frameToSeconds(frame: number, fps: number): number {
  if (!Number.isFinite(frame) || !Number.isFinite(fps) || fps <= 0) {
    throw new RangeError(`Invalid frame/fps pair: frame=${frame}, fps=${fps}`);
  }
  return Math.max(0, frame) / fps;
}

/**
 * 1. GSAP deterministic headless seek adapter.
 * Calls gsap.ticker.lagSmoothing(0) so jumps between non-adjacent frames never clamp.
 */
export function createDeterministicGsapAdapter(
  buildTimeline: (tl: gsap.core.Timeline) => void,
) {
  gsap.ticker.lagSmoothing(0);
  const master = gsap.timeline({ paused: true });
  buildTimeline(master);

  return {
    name: 'gsap',
    durationSeconds: () => master.duration(),
    seekFrame: (frame: number, fps: number) => {
      const timeSec = frameToSeconds(frame, fps);
      master.time(timeSec, false);
    },
    seekTime: (timeSec: number) => {
      master.time(Math.max(0, timeSec), false);
    },
    destroy: () => {
      master.kill();
    },
  };
}

/**
 * 2. Motion (motiondivision/motion) deterministic seek adapter.
 * Pauses WAAPI/spring playback controls and scrubs time directly, with optional
 * beat index callback for motion/react layout choreography (`activeBeat`).
 */
export function createDeterministicMotionAdapter(options: {
  buildAnimations?: () => AnimationPlaybackControls[];
  beatDurationSeconds?: number;
  onBeatChange?: (beatIndex: number, timeSeconds: number) => void;
}) {
  const controls = options.buildAnimations ? options.buildAnimations() : [];
  for (const ctrl of controls) {
    ctrl.pause();
  }
  const beatDuration = options.beatDurationSeconds ?? 1.8;

  return {
    name: 'motion',
    seekFrame: (frame: number, fps: number) => {
      const timeSec = frameToSeconds(frame, fps);
      for (const ctrl of controls) {
        ctrl.pause();
        ctrl.time = timeSec;
      }
      if (options.onBeatChange && beatDuration > 0) {
        const beatIndex = Math.floor(timeSec / beatDuration);
        options.onBeatChange(beatIndex, timeSec);
      }
    },
    destroy: () => {
      for (const ctrl of controls) {
        ctrl.stop();
      }
    },
  };
}

/**
 * 3. Anime.js v4 deterministic seek adapter (`createTimeline({ autoplay: false })`).
 */
export function createDeterministicAnimeAdapter(
  configureTimeline?: (tl: ReturnType<typeof createTimeline>) => void,
) {
  const tl = createTimeline({ autoplay: false });

  if (configureTimeline) {
    configureTimeline(tl);
  } else {
    tl.add('.card', {
      translateY: [60, 0],
      opacity: [0, 1],
      duration: 600,
      ease: 'outExpo',
    });
  }

  return {
    name: 'animejs',
    durationMs: () => tl.duration,
    seekFrame: (frame: number, fps: number) => {
      const targetMs = frameToSeconds(frame, fps) * 1000;
      tl.seek(targetMs);
    },
    destroy: () => {
      tl.pause();
    },
  };
}

/**
 * 4. Lottie-web deterministic seek adapter (`autoplay: false` + `goToAndStop`).
 */
export function createDeterministicLottieAdapter(
  container: HTMLElement,
  animationData: Record<string, unknown>,
  renderer: 'svg' | 'canvas' = 'svg',
) {
  const anim: AnimationItem = lottie.loadAnimation({
    container,
    renderer,
    loop: false,
    autoplay: false,
    animationData,
  });

  return {
    name: 'lottie-web',
    totalFrames: () => anim.totalFrames,
    sourceFps: () => anim.frameRate,
    seekFrame: (outputFrame: number, outputFps: number) => {
      const timeSec = frameToSeconds(outputFrame, outputFps);
      const total = Math.max(1, anim.totalFrames || 1);
      const sourceRate = anim.frameRate || 30;
      const lottieFrame = Math.min(total - 1, Math.max(0, timeSec * sourceRate));
      anim.goToAndStop(lottieFrame, true);
    },
    destroy: () => anim.destroy(),
  };
}

/**
 * 5. Theatre.js deterministic seek adapter (`@theatre/core` `sheet.sequence.position`).
 */
export function createDeterministicTheatreAdapter<
  TProps extends Record<string, number> = { cameraZ: number; fov: number; titleOpacity: number },
>(
  projectName: string,
  sheetName: string,
  studioState: Record<string, unknown>,
  initialObjectProps: TProps,
  onValuesChange: (values: TProps) => void,
  objectKey = 'CameraAndHUD',
) {
  const project = getProject(projectName, { state: studioState });
  const sheet = project.sheet(sheetName);
  const rig = sheet.object(objectKey, initialObjectProps);
  const unsubscribe = rig.onValuesChange((vals) => {
    onValuesChange(vals as TProps);
  });

  return {
    name: 'theatre',
    ready: project.ready,
    seekFrame: async (frame: number, fps: number) => {
      await project.ready;
      sheet.sequence.position = frameToSeconds(frame, fps);
    },
    destroy: () => {
      unsubscribe();
    },
  };
}

/**
 * Registers one or more deterministic motion adapters onto `window.__STUDIO_SEEK__(frame, fps)`
 * for headless frame-stepping capture (`capture_bridge.mjs`).
 */
export function registerStudioSeek(
  adapters: DeterministicSeekAdapter[],
  targetWindow: Window = window,
): (frame: number, fps: number) => Promise<void> {
  targetWindow.__STUDIO_ADAPTERS__ = adapters;

  const seekAll = async (frame: number, fps: number): Promise<void> => {
    for (const adapter of adapters) {
      await adapter.seekFrame(frame, fps);
    }
  };

  targetWindow.__STUDIO_SEEK__ = seekAll;
  return seekAll;
}

export { animate };
