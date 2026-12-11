import { Circle, Layout, Line, Rect, Txt, makeScene2D } from '@motion-canvas/2d';
import {
  all,
  chain,
  createRef,
  createSignal,
  easeInOutCubic,
  easeOutBack,
  easeOutExpo,
  sequence,
  useScene,
  waitFor,
  waitUntil,
} from '@motion-canvas/core';

export default makeScene2D(function* (view) {
  const accentHex = useScene().variables.get('accentHex', '#E05A2B');
  const lineHex = useScene().variables.get('lineHex', '#F5C443');

  // Reactive signals drive live HUD telemetry without manual text tweening
  const circleScaleSignal = createSignal(1);
  const lineProgressSignal = createSignal(0);

  const stageFrame = createRef<Rect>();
  const circle = createRef<Circle>();
  const line = createRef<Line>();
  const badgeRow = createRef<Layout>();
  const cardRefs = [createRef<Rect>(), createRef<Rect>(), createRef<Rect>()];

  view.fill('#102D27');

  view.add(
    <Rect
      ref={stageFrame}
      width={1620}
      height={880}
      radius={20}
      fill="#16181D"
      stroke="#E6A942"
      lineWidth={18}
      shadowColor="rgba(0, 0, 0, 0.45)"
      shadowBlur={42}
      shadowOffsetY={18}
    >
      {/* Top-left code callout matching PDF Page 46 */}
      <Rect
        x={-420}
        y={-210}
        width={620}
        height={210}
        radius={12}
        fill="#0D0F13"
        stroke="#2B303B"
        lineWidth={2}
        layout
        direction="column"
        padding={28}
        gap={10}
      >
        <Txt
          text="RENDER - 03 · MOTION CANVAS"
          fill="#94A3B8"
          fontSize={20}
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        />
        <Txt
          text="yield* circle().scale(2, 0.6);"
          fill="#F8FAFC"
          fontSize={28}
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        />
        <Txt
          text="yield* line().end(1);"
          fill="#F5C443"
          fontSize={28}
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        />
      </Rect>

      {/* Reactive signal telemetry panel */}
      <Layout
        x={-420}
        y={40}
        width={620}
        layout
        direction="row"
        justifyContent="space-between"
      >
        <Txt
          text={() => `scale: ${circleScaleSignal().toFixed(2)}x`}
          fill="#E05A2B"
          fontSize={26}
          fontFamily="JetBrains Mono, monospace"
        />
        <Txt
          text={() => `line.end: ${(lineProgressSignal() * 100).toFixed(0)}%`}
          fill="#F5C443"
          fontSize={26}
          fontFamily="JetBrains Mono, monospace"
        />
      </Layout>

      {/* Primary faceted circle (PDF Page 46 focal graphic) */}
      <Circle
        ref={circle}
        x={340}
        y={-60}
        width={150}
        height={150}
        fill={accentHex()}
        stroke="#F97316"
        lineWidth={6}
        scale={() => circleScaleSignal()}
        shadowColor="rgba(224, 90, 43, 0.45)"
        shadowBlur={30}
      />

      {/* Progressive vector line sweep */}
      <Line
        ref={line}
        points={[
          [-640, 220],
          [640, 140],
        ]}
        stroke={lineHex()}
        lineWidth={12}
        lineCap="round"
        end={() => lineProgressSignal()}
      />

      {/* Custom Layout node row for staggered pipeline milestones */}
      <Layout
        ref={badgeRow}
        y={310}
        layout
        direction="row"
        gap={36}
        alignItems="center"
      >
        {['GENERATOR TIMELINE', 'REACTIVE SIGNALS', 'FFMPEG EXPORTER'].map(
          (label, idx) => (
            <Rect
              key={label}
              ref={cardRefs[idx]}
              padding={[16, 28]}
              radius={10}
              fill="#1E2430"
              stroke="#334155"
              lineWidth={2}
              opacity={0}
              scale={0.85}
            >
              <Txt
                text={label}
                fill="#E2E8F0"
                fontSize={22}
                fontWeight={700}
                fontFamily="Inter, sans-serif"
              />
            </Rect>
          ),
        )}
      </Layout>
    </Rect>,
  );

  // Beat 1: Wait for voiceover marker or immediate start
  yield* waitUntil('intro_circle');

  // Exact PDF Page 46 idiom executed via reactive signal binding
  yield* circleScaleSignal(2, 0.6, easeOutBack);
  yield* lineProgressSignal(1, 0.85, easeOutExpo);

  // Beat 2: Parallel execution with all() + sequential pipeline with chain()
  yield* waitUntil('transform_combo');
  yield* all(
    chain(
      circle().position.x(440, 0.5, easeInOutCubic),
      circle().position.x(340, 0.5, easeInOutCubic),
    ),
    circle().fill('#F59E0B', 0.8),
    stageFrame().stroke('#38BDF8', 0.8),
  );

  // Beat 3: Staggered 0.14s cascade via sequence()
  yield* sequence(
    0.14,
    ...cardRefs.map((card) =>
      all(
        card().opacity(1, 0.45, easeOutExpo),
        card().scale(1, 0.45, easeOutBack),
      ),
    ),
  );

  yield* waitFor(1.2);
});
