import React, { useMemo } from 'react';
import { ThreeCanvas } from '@remotion/three';
import { useCurrentFrame, useVideoConfig, spring, interpolate } from 'remotion';
import * as THREE from 'three';
import { createBayerHalftoneMaterial } from '../shaders/BayerHalftoneMaterial';

export type CharacterPose = 'whisper' | 'grin' | 'gestureCards';

const CURLS: [number, number, number, number][] = [
  [-0.55, 0.72, 0.15, 0.34],
  [-0.18, 0.88, 0.22, 0.36],
  [0.24, 0.86, 0.18, 0.35],
  [0.58, 0.68, 0.12, 0.33],
  [-0.72, 0.38, 0.05, 0.31],
  [0.72, 0.36, 0.04, 0.30],
  [0.0, 0.92, -0.22, 0.38],
  [-0.45, 0.62, -0.35, 0.34],
  [0.45, 0.60, -0.35, 0.34],
];

const CharacterRig: React.FC<{ pose: CharacterPose; startFrame: number }> = ({ pose, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sp = spring({
    frame: Math.max(0, frame - startFrame),
    fps,
    config: { damping: 14, stiffness: 120 },
  });

  const skin = useMemo(() => createBayerHalftoneMaterial(0xf0f0f0), []);
  const hair = useMemo(() => createBayerHalftoneMaterial(0x3a3a3a), []);
  const shirt = useMemo(() => createBayerHalftoneMaterial(0xa8a8a8), []);
  const eye = useMemo(() => new THREE.MeshBasicMaterial({ color: 0x0b0c10 }), []);
  const shine = useMemo(() => new THREE.MeshBasicMaterial({ color: 0xffffff }), []);

  const headY =
    pose === 'whisper'
      ? interpolate(sp, [0, 1], [0.25, -0.18])
      : pose === 'grin'
        ? interpolate(sp, [0, 1], [-0.18, -0.05])
        : interpolate(sp, [0, 1], [-0.05, 0.28]);
  const armZ = pose === 'whisper' ? 2.15 : pose === 'gestureCards' ? 1.15 : 0.35;
  const armX = pose === 'whisper' ? -0.55 : pose === 'gestureCards' ? -0.25 : 0.0;

  return (
    <group position={[0, -0.65 + Math.sin(frame * 0.08) * 0.035, 0]} scale={1.15}>
      <mesh position={[0, -0.85, 0]} material={shirt}>
        <capsuleGeometry args={[0.92, 0.9, 12, 24]} />
      </mesh>
      <mesh position={[0.32, -0.78, 0.86]} material={hair}>
        <boxGeometry args={[0.38, 0.34, 0.06]} />
      </mesh>
      <mesh position={[0, -0.02, 0]} material={skin}>
        <cylinderGeometry args={[0.26, 0.3, 0.35, 20]} />
      </mesh>

      <group position={[0, 0.62, 0]} rotation={[0, headY, pose === 'grin' ? 0.08 : -0.04]}>
        <mesh material={skin}>
          <sphereGeometry args={[0.82, 32, 32]} />
        </mesh>
        <mesh position={[-0.82, -0.05, 0]} material={skin}>
          <sphereGeometry args={[0.18, 16, 16]} />
        </mesh>
        <mesh position={[0.82, -0.05, 0]} material={skin}>
          <sphereGeometry args={[0.18, 16, 16]} />
        </mesh>
        {CURLS.map(([x, y, z, r], i) => (
          <mesh key={i} position={[x, y, z]} material={hair}>
            <icosahedronGeometry args={[r, 2]} />
          </mesh>
        ))}
        {[-0.24, 0.24].map((ex, i) => (
          <group key={i} position={[ex, 0.06, 0.74]}>
            <mesh material={eye}>
              <sphereGeometry args={[0.11, 16, 16]} />
            </mesh>
            <mesh position={[-0.035, 0.04, 0.095]} material={shine}>
              <sphereGeometry args={[0.032, 10, 10]} />
            </mesh>
          </group>
        ))}
        {pose === 'whisper' ? (
          <mesh position={[0, -0.24, 0.76]} rotation={[0, 0, Math.PI]} material={eye}>
            <torusGeometry args={[0.14, 0.028, 10, 20, Math.PI]} />
          </mesh>
        ) : (
          <mesh position={[0, -0.24, 0.75]} rotation={[0, 0, Math.PI]} material={eye}>
            <circleGeometry args={[0.18, 20, 0, Math.PI]} />
          </mesh>
        )}
      </group>

      <group position={[0.88, -0.35, 0.1]} rotation={[armX, 0, armZ]}>
        <mesh position={[0, -0.45, 0]} material={skin}>
          <capsuleGeometry args={[0.21, 0.65, 10, 16]} />
        </mesh>
      </group>
    </group>
  );
};

/**
 * Procedural 3D halftone mascot rendered inside a transparent Remotion ThreeCanvas.
 */
export const HalftoneCharacter: React.FC<{
  pose: CharacterPose;
  width: number;
  height: number;
  startFrame: number;
}> = ({ pose, width, height, startFrame }) => (
  <ThreeCanvas
    width={width}
    height={height}
    camera={{ position: [0, 0.35, 5.2], fov: 34 }}
    style={{ background: 'transparent' }}
  >
    <CharacterRig pose={pose} startFrame={startFrame} />
  </ThreeCanvas>
);
