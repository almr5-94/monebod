import React, { Suspense, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { ThreeCanvas } from '@remotion/three';
import { useFrame, useThree } from '@react-three/fiber';
import {
  ContactShadows,
  Environment,
  Html,
  Lightformer,
  RoundedBox,
} from '@react-three/drei';

interface HeroCubeProps {
  basePos: [number, number, number];
  baseRot: [number, number, number];
  color: string;
  phase: number;
  striped?: boolean;
  floatAmplitude: number;
  frameOverride: { frame: number; fps: number };
}

function createCorrugatedBumpTexture(): THREE.CanvasTexture | null {
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  for (let y = 0; y < 256; y++) {
    const v = Math.floor(128 + 110 * Math.sin((y / 256) * Math.PI * 32));
    ctx.fillStyle = `rgb(${v},${v},${v})`;
    ctx.fillRect(0, y, 256, 1);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  return tex;
}

const HeroCube: React.FC<HeroCubeProps> = ({
  basePos,
  baseRot,
  color,
  phase,
  striped = false,
  floatAmplitude,
  frameOverride,
}) => {
  const meshRef = useRef<THREE.Mesh>(null);
  const bumpMap = useMemo(() => (striped ? createCorrugatedBumpTexture() : null), [striped]);

  const t = frameOverride.frame / frameOverride.fps;
  const pos: [number, number, number] = [
    basePos[0],
    basePos[1] + Math.sin(t * 1.4 + phase) * floatAmplitude,
    basePos[2],
  ];
  const rot: [number, number, number] = [
    baseRot[0] + Math.sin(t * 0.9 + phase) * 0.14,
    baseRot[1] + t * 0.35,
    baseRot[2] + Math.cos(t * 0.8 + phase) * 0.1,
  ];

  useFrame(() => {
    const mesh = meshRef.current;
    if (!mesh) return;
    mesh.position.set(pos[0], pos[1], pos[2]);
    mesh.rotation.set(rot[0], rot[1], rot[2]);
  });

  return (
    <RoundedBox
      ref={meshRef}
      args={[0.82, 0.82, 0.82]}
      radius={0.03}
      smoothness={3}
      position={pos}
      rotation={rot}
      castShadow
      receiveShadow
    >
      <meshStandardMaterial
        color={color}
        roughness={0.82}
        metalness={0.04}
        bumpMap={bumpMap}
        bumpScale={striped ? 0.025 : 0}
      />
    </RoundedBox>
  );
};

export interface DioramaSceneContentProps {
  frameOverride: { frame: number; fps: number };
  showHtmlPill?: boolean;
  cubeSpread?: number;
  floatAmplitude?: number;
}

export const DioramaSceneContent: React.FC<DioramaSceneContentProps> = ({
  frameOverride,
  showHtmlPill = false,
  cubeSpread = 1.35,
  floatAmplitude = 0.18,
}) => {
  const heroCubes: Array<{
    pos: [number, number, number];
    rot: [number, number, number];
    color: string;
    phase: number;
    striped?: boolean;
  }> = [
    { pos: [-cubeSpread * 0.72, 2.75, 0.25], rot: [0.35, 0.55, 0.2], color: '#3b73c4', phase: 0.0, striped: true },
    { pos: [-0.05, 3.25, -0.05], rot: [0.22, -0.45, 0.12], color: '#e67e66', phase: 2.1 },
    { pos: [cubeSpread * 0.68, 2.78, 0.2], rot: [-0.28, 0.62, -0.22], color: '#e6a82e', phase: 4.2 },
  ];

  return (
    <>
      <color attach="background" args={['#103028']} />

      <Suspense fallback={null}>
        <Environment resolution={256}>
          <Lightformer form="rect" intensity={2.2} position={[4, 6, 4]} scale={[6, 6, 1]} color="#fff5e4" />
          <Lightformer form="rect" intensity={1.1} position={[-5, 3, -3]} scale={[5, 4, 1]} color="#7cb2ff" />
        </Environment>
      </Suspense>

      <directionalLight
        position={[4.5, 8, 5]}
        intensity={2.2}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-bias={-0.0004}
      />

      {/* Matte forest-green studio floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
        <planeGeometry args={[22, 22]} />
        <meshStandardMaterial color="#184739" roughness={0.93} />
      </mesh>

      {/* Sky-blue base platform */}
      <mesh position={[0, 0.04, 0]} receiveShadow castShadow>
        <boxGeometry args={[4.2, 0.08, 3.0]} />
        <meshStandardMaterial color="#6796dc" roughness={0.86} />
      </mesh>

      {/* Blue paper-craft frame */}
      <group position={[0, 0.08, 0.25]}>
        {(
          [
            [[0, 2.45, 0], [2.75, 0.22, 0.14]],
            [[0, 0.11, 0], [2.75, 0.22, 0.14]],
            [[-1.265, 1.28, 0], [0.22, 2.56, 0.14]],
            [[1.265, 1.28, 0], [0.22, 2.56, 0.14]],
          ] as [[number, number, number], [number, number, number]][]
        ).map(([pos, args], i) => (
          <mesh key={i} position={pos} castShadow receiveShadow>
            <boxGeometry args={args} />
            <meshStandardMaterial color="#215cb6" roughness={0.8} />
          </mesh>
        ))}
      </group>

      {/* White inner backing card */}
      <mesh position={[0, 1.32, -0.22]} receiveShadow castShadow>
        <boxGeometry args={[2.28, 2.1, 0.08]} />
        <meshStandardMaterial color="#e8edf2" roughness={0.9} />
      </mesh>

      {/* Three mini isometric cubes */}
      <group position={[0, 1.28, -0.02]}>
        {[
          { x: -0.58, y: -0.05, c: '#2d6bc4' },
          { x: 0.0, y: 0.12, c: '#e05a3a' },
          { x: 0.58, y: -0.02, c: '#e8a825' },
        ].map((mini, idx) => (
          <mesh
            key={idx}
            position={[mini.x, mini.y, 0]}
            rotation={[Math.atan(1 / Math.SQRT2), Math.PI / 4, 0]}
            castShadow
            receiveShadow
          >
            <boxGeometry args={[0.28, 0.28, 0.28]} />
            <meshStandardMaterial color={mini.c} roughness={0.78} />
          </mesh>
        ))}

        {showHtmlPill && (
          <Html position={[0, -0.62, 0.08]} center transform distanceFactor={3.8}>
            <div
              style={{
                padding: '6px 18px',
                borderRadius: 999,
                background: '#fff',
                border: '2px solid #cbd5e1',
                fontFamily: 'monospace',
                fontSize: 15,
                fontWeight: 700,
                color: '#1e293b',
                whiteSpace: 'nowrap',
              }}
            >
              {'<Canvas/>'}
            </div>
          </Html>
        )}
      </group>

      {heroCubes.map((cube, i) => (
        <HeroCube
          key={i}
          basePos={cube.pos}
          baseRot={cube.rot}
          color={cube.color}
          phase={cube.phase}
          striped={cube.striped}
          floatAmplitude={floatAmplitude}
          frameOverride={frameOverride}
        />
      ))}

      <ContactShadows position={[0, 0.09, 0]} opacity={0.42} scale={8} blur={2.1} far={4.5} />
    </>
  );
};

const CameraRig: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const { camera } = useThree();

  const introSpring = spring({ frame, fps, config: { damping: 18, stiffness: 90 } });
  const orbitAngle = interpolate(frame, [0, durationInFrames], [-0.18, 0.18]);
  const radius = interpolate(introSpring, [0, 1], [9.2, 7.6]);

  camera.position.set(Math.sin(orbitAngle) * radius, 3.0, Math.cos(orbitAngle) * radius);
  camera.lookAt(0, 1.55, 0);
  return null;
};

/**
 * Deterministic Remotion <ThreeCanvas> R3F diorama composition (§3.2).
 */
export const R3FDioramaComposition: React.FC<{ showHtmlPill?: boolean }> = ({
  showHtmlPill = false,
}) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();

  return (
    <AbsoluteFill style={{ backgroundColor: '#103028' }}>
      <ThreeCanvas
        width={width}
        height={height}
        shadows="percentage"
        camera={{ position: [0, 3.0, 7.6], fov: 34 }}
        gl={{ antialias: true, preserveDrawingBuffer: true }}
      >
        <CameraRig />
        <DioramaSceneContent frameOverride={{ frame, fps }} showHtmlPill={showHtmlPill} />
      </ThreeCanvas>
    </AbsoluteFill>
  );
};
