import { useSyncExternalStore } from "react";
import type { StudioLocale } from "../utils/formatters";

export type WorkbenchId =
  | "command-hub"
  | "co-production"
  | "nanobanana-lab"
  | "3d-relight"
  | "print-qa"
  | "app-simulator"
  | "film-company";

export type StudioTheme = "dark" | "light";

export type SseStatus = "connecting" | "connected" | "reconnecting" | "static";

export type StudioPillarId =
  | "orchestration"
  | "video-cinema"
  | "nanobanana"
  | "worlds-3d"
  | "print-maison"
  | "app-device";

export interface StageStateSummary {
  name: string;
  status: string;
}

export interface ProjectSummary {
  project_id: string;
  title: string;
  pipeline_type: string;
  has_pipeline_state: boolean;
  poster: string | null;
  live: boolean;
  last_activity: number;
  active_stage: string | null;
  awaiting_human: boolean;
  stage_states: StageStateSummary[];
  completed_count: number;
  render_count: number;
  scene_count: number;
  error?: string;
}

export interface BoardStage {
  name: string;
  status: string;
  stalled?: boolean;
  stalled_minutes?: number;
  human_approved?: boolean;
  review?: Record<string, unknown>;
  artifacts?: Record<string, unknown>;
  history?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export interface BoardState {
  project_id: string;
  title: string;
  pipeline: {
    pipeline_type: string;
    category?: string;
    description?: string;
    stages?: Array<{ name: string } | string>;
    [key: string]: unknown;
  };
  style_playbook?: string | null;
  created_at?: string | null;
  has_marker: boolean;
  has_pipeline_state: boolean;
  stages: BoardStage[];
  artifacts: Record<string, unknown>;
  storyboard?: {
    total_duration_seconds?: number;
    scenes?: Array<Record<string, unknown>>;
  } | null;
  media?: {
    renders?: Array<Record<string, unknown>>;
    [key: string]: unknown;
  };
  events: Array<Record<string, unknown>>;
  cost?: {
    total_spent_usd?: number;
    [key: string]: unknown;
  } | null;
  last_activity: number;
  live: boolean;
  poster: string | null;
}

export interface DoctorToolStatus {
  id: string;
  label: string;
  labelAr: string;
  category: string;
  status: "ready" | "standby" | "offline" | "probing";
  version: string;
  detail: string;
}

export interface PipelineSampleMeta {
  poster: string;
  video?: string;
  showcase?: string;
  mediaKind: string;
  outputSpec: string;
  caption: string;
  captionAr: string;
}

export interface PipelineSpec {
  id: string;
  title: string;
  titleAr: string;
  category: string;
  pillar: StudioPillarId;
  workbench: WorkbenchId;
  description: string;
  stages: string[];
  engineBadge: string;
  source: "manifest" | "omnimedia";
  sample?: PipelineSampleMeta;
}

export interface CreateProjectPayload {
  project_id: string;
  title: string;
  pipeline_type: string;
  style_playbook?: string;
  brief?: string;
}

export interface CreateProjectResult {
  ok: boolean;
  project_id: string;
  fallbackCommand?: string;
  error?: string;
}

export const WORKBENCH_META: ReadonlyArray<{
  id: WorkbenchId;
  label: string;
  labelAr: string;
  shortCode: string;
  description: string;
}> = [
  {
    id: "command-hub",
    label: "Command Hub",
    labelAr: "مركز القيادة",
    shortCode: "01",
    description: "Hardware doctor, 6 studio pillars, 30-pipeline launcher & live project deck",
  },
  {
    id: "co-production",
    label: "Co-Production",
    labelAr: "الإنتاج المشترك",
    shortCode: "02",
    description: "Living storyboard, stage rail, approval gates & Runway MCP asset election",
  },
  {
    id: "nanobanana-lab",
    label: "NanoBanana Lab",
    labelAr: "مختبر نانو بنانا",
    shortCode: "03",
    description: "RGBA sprite sheets, specular live text editing & parallax Web layers",
  },
  {
    id: "3d-relight",
    label: "3D & Relight",
    labelAr: "الإضاءة الثلاثية",
    shortCode: "04",
    description: "Three.js deferred PBR relighting, Blender 4.5 MCP & procedural worlds",
  },
  {
    id: "print-qa",
    label: "Print & QA",
    labelAr: "الطباعة والجودة",
    shortCode: "05",
    description: "Maison editorial typography, anti-AI-tells gate, face gate & PDF preflight",
  },
  {
    id: "app-simulator",
    label: "App Simulator",
    labelAr: "محاكي التطبيقات",
    shortCode: "06",
    description: "Flutter & Android SDK interactive viewport, frame-accurate motion & ADB telemetry",
  },
  {
    id: "film-company",
    label: "Film Company",
    labelAr: "شركة الإنتاج",
    shortCode: "07",
    description:
      "Departments & role cards, production bible, atomic shot board, compiled Flow/Runway prompts, office, deliverables & QC",
  },
];

export const DEFAULT_DOCTOR_TOOLS: DoctorToolStatus[] = [
  {
    id: "blender-4.5",
    label: "Blender 4.5",
    labelAr: "بلندر 4.5",
    category: "3D / MCP",
    status: "standby",
    version: "4.5 LTS",
    detail: "Cycles PBR + MCP procedural bridge",
  },
  {
    id: "rtx-5060-ti",
    label: "RTX 5060 Ti",
    labelAr: "RTX 5060 Ti",
    category: "GPU / CUDA",
    status: "standby",
    version: "16 GB VRAM",
    detail: "NVENC HEVC + WebGL2/CUDA compute",
  },
  {
    id: "ffmpeg",
    label: "FFmpeg",
    labelAr: "FFmpeg",
    category: "Mux / Encode",
    status: "standby",
    version: "7.x",
    detail: "ProRes 4444 + 10-bit HEVC + loudnorm",
  },
  {
    id: "remotion",
    label: "Remotion",
    labelAr: "Remotion",
    category: "React Video",
    status: "standby",
    version: "4.x",
    detail: "Deterministic JSX frame render",
  },
  {
    id: "hyperframes",
    label: "HyperFrames",
    labelAr: "HyperFrames",
    category: "HTML -> MP4",
    status: "standby",
    version: "Agent-Native",
    detail: "DOM storyboard to headless capture",
  },
  {
    id: "flutter",
    label: "Flutter",
    labelAr: "Flutter",
    category: "Cross-Platform",
    status: "standby",
    version: "3.x",
    detail: "Hot-reload Impeller mobile stage",
  },
  {
    id: "android-sdk",
    label: "Android SDK",
    labelAr: "Android SDK",
    category: "ADB / Emulator",
    status: "standby",
    version: "API 35",
    detail: "ADB device bridge & APK QA runner",
  },
];

/**
 * Complete pipeline catalog: the canonical `pipeline_defs/*.yaml` manifests
 * plus the specialized omnimedia / 3D / relighting / app simulation workflows.
 */
export const PIPELINE_CATALOG: PipelineSpec[] = [
  {
    id: "cinematic",
    title: "Cinematic Film & 3D Flythrough",
    titleAr: "فيلم سينمائي وجولات ثلاثية الأبعاد",
    category: "cinematic",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Mood-led trailers, brand films, montages, and explicit 3D-world flythroughs.",
    stages: ["research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Runway MCP + FFmpeg",
    source: "manifest",
  },
  {
    id: "animated-explainer",
    title: "Animated Explainer",
    titleAr: "شرح متحرك",
    category: "generated",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Generated explainer video with narration, visual diagrams, and synchronized score.",
    stages: ["research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Remotion + TTS",
    source: "manifest",
  },
  {
    id: "animation",
    title: "Motion Graphics & Kinetic Type",
    titleAr: "موشن جرافيكس وتايبوجرافي حركي",
    category: "animation",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Diagram-led explainers, kinetic typography, and procedural motion math.",
    stages: ["research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Motion Canvas + Remotion",
    source: "manifest",
  },
  {
    id: "character-animation",
    title: "Character Animation Series",
    titleAr: "تحريك الشخصيات",
    category: "animation",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Reusable cartoon character design, rig planning, emotion states, and lip-sync.",
    stages: ["research", "proposal", "script", "character_design", "rig_plan", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Rig Plan + HyperFrames",
    source: "manifest",
  },
  {
    id: "documentary-montage",
    title: "Documentary Montage",
    titleAr: "مونتاج وثائقي",
    category: "documentary",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Retrieval-first thematic montage built from semantic real-world footage corpora.",
    stages: ["idea", "scene_plan", "assets", "edit", "compose"],
    engineBadge: "Corpus Retrieval + FFmpeg",
    source: "manifest",
  },
  {
    id: "talking-head",
    title: "Talking Head Production",
    titleAr: "فيديو متحدث مباشر",
    category: "talking_head",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Transcript-first talking-head cut, B-roll pacing, and clean loudness mastering.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Transcript Cut + B-Roll",
    source: "manifest",
  },
  {
    id: "screen-demo",
    title: "Screen Demo & Product Tour",
    titleAr: "عرض تطبيقي وتصوير شاشة",
    category: "screen_recording",
    pillar: "app-device",
    workbench: "app-simulator",
    description: "Real screen capture or staged interactive UI tour with zoom callouts and captions.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "HyperFrames + Playwright",
    source: "manifest",
  },
  {
    id: "hybrid",
    title: "Hybrid Footage + Designed Layers",
    titleAr: "إنتاج هجين",
    category: "hybrid",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Combines live source footage with designed graphics and Runway MCP inserts.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Runway MCP + Remotion",
    source: "manifest",
  },
  {
    id: "avatar-spokesperson",
    title: "Avatar Spokesperson",
    titleAr: "مقدم افتراضي",
    category: "custom",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Presenter-led spokesperson pipeline for internal updates, onboarding, and intros.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Runway Aleph + Audio",
    source: "manifest",
  },
  {
    id: "clip-factory",
    title: "Clip Factory Multi-Cut",
    titleAr: "مصنع المقاطع القصيرة",
    category: "custom",
    pillar: "orchestration",
    workbench: "co-production",
    description: "Extracts scored vertical & landscape clips from webinars, streams, and talks.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "WhisperX + FFmpeg",
    source: "manifest",
  },
  {
    id: "podcast-repurpose",
    title: "Podcast Repurpose Studio",
    titleAr: "تحويل البودكاست لفيديو",
    category: "custom",
    pillar: "orchestration",
    workbench: "co-production",
    description: "Transforms long-form podcast audio or video into captioned multi-aspect reels.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Diarization + Waveform",
    source: "manifest",
  },
  {
    id: "localization-dub",
    title: "Localization & RTL Dub",
    titleAr: "التوطين والدبلجة العربية",
    category: "custom",
    pillar: "orchestration",
    workbench: "co-production",
    description: "Transcript-first subtitle translation, Arabic/EN dubbing, and Latin-digit QA.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "RTL Subtitles + TTS",
    source: "manifest",
  },
  {
    id: "kli-daily-reel",
    title: "KLI Daily Arabic Reel",
    titleAr: "ريلز القانون الكويتي اليومي",
    category: "custom",
    pillar: "orchestration",
    workbench: "co-production",
    description: "Unattended 9:16 Arabic legal reel with automated judge gate and Latin digits.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "judge", "publish"],
    engineBadge: "KLI Judge + ar-KW",
    source: "manifest",
  },
  {
    id: "editorial-magazine",
    title: "Editorial Art Magazine",
    titleAr: "مجلة فنية تحريرية",
    category: "print",
    pillar: "print-maison",
    workbench: "print-qa",
    description: "Art-led magazine built from CC0 museum collections, colour systems, and OFL type.",
    stages: ["feeling_brief", "art_system", "assets", "fragments", "matching_parts", "geometric_layers", "fashion_direction", "collage", "layout", "review_gate", "publish", "motion"],
    engineBadge: "Print Studio + OFL",
    source: "manifest",
  },
  {
    id: "magazine",
    title: "Multi-Page Publication",
    titleAr: "منشور متعدد الصفحات",
    category: "print",
    pillar: "print-maison",
    workbench: "print-qa",
    description: "Zines, brochures, catalogs, and illustrated reports in English and Arabic.",
    stages: ["brief", "concept", "editorial", "layout", "assets", "render", "review", "publish"],
    engineBadge: "WeasyPrint / Chromium PDF",
    source: "manifest",
  },
  {
    id: "image-studio",
    title: "Image Studio & Carousels",
    titleAr: "استوديو الصور الثابتة",
    category: "print",
    pillar: "nanobanana",
    workbench: "nanobanana-lab",
    description: "Finished single images, editorial carousels, posters, ad stills, and thumbnails.",
    stages: ["brief", "concept", "layout", "assets", "render", "review", "publish"],
    engineBadge: "Print Studio + Runway",
    source: "manifest",
  },
  {
    id: "family-tree",
    title: "Family Tree Wall Print",
    titleAr: "شجرة العائلة",
    category: "print",
    pillar: "print-maison",
    workbench: "print-qa",
    description:
      "A painted family tree for the wall, made from the family's own list, with every name checked. Separate prints for the men, the women of the family, and everyone.",
    stages: ["brief", "records", "concept", "assets", "render", "review", "publish"],
    engineBadge: "Painted Tree + Name Check",
    source: "manifest",
  },
  {
    id: "maison-issue",
    title: "Maison Collectible Issue",
    titleAr: "إصدار ميزون الفني",
    category: "print",
    pillar: "print-maison",
    workbench: "print-qa",
    description: "Collectible house monograph with face gate, anti-AI-tells, and local critique.",
    stages: ["house_brief", "inventory", "cover_object", "assets", "writing", "layout", "critique", "publish", "motion"],
    engineBadge: "Maison Critique + QA",
    source: "manifest",
  },
  {
    id: "maison-campaign",
    title: "Maison Luxury Campaign",
    titleAr: "حملة ميزون الإعلانية",
    category: "print",
    pillar: "print-maison",
    workbench: "print-qa",
    description: "One idea and one object per execution with strict house doctrine and brand lint.",
    stages: ["campaign_brief", "treatments", "assets", "layout", "critique", "publish", "motion"],
    engineBadge: "Brand Lint + Face Gate",
    source: "manifest",
  },
  {
    id: "maison-drawing-series",
    title: "Maison Drawing Series",
    titleAr: "سلسلة رسوم ميزون",
    category: "print",
    pillar: "print-maison",
    workbench: "print-qa",
    description: "Numbered drawing series locked to a fixed hand, medium, and paper stock.",
    stages: ["series_brief", "hand", "assets", "style_lock", "layout", "critique", "publish"],
    engineBadge: "Style Lock + Critique",
    source: "manifest",
  },
  {
    id: "framework-smoke",
    title: "Framework Contract Smoke",
    titleAr: "اختبار عقود الإطار",
    category: "custom",
    pillar: "orchestration",
    workbench: "co-production",
    description: "Minimal two-stage manifest verifying schema contracts, checkpoints, and gates.",
    stages: ["research", "script"],
    engineBadge: "Contract Gate",
    source: "manifest",
  },
  // 10 Omnimedia Master Guide Manifests (pipeline_defs/*.yaml)
  {
    id: "3d-world-and-film",
    title: "3D World & Procedural Film",
    titleAr: "عالم ثلاثي الأبعاد وفيلم إجرائي",
    category: "3d",
    pillar: "worlds-3d",
    workbench: "3d-relight",
    description: "End-to-end 3D world and procedural animated film supporting Blender 4.5 MCP and Three.js.",
    stages: ["research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Blender 4.5 MCP + Three.js",
    source: "manifest",
  },
  {
    id: "dynamic-relighting",
    title: "Dynamic PBR Relighting",
    titleAr: "إعادة الإضاءة الفيزيائية الفورية",
    category: "interactive",
    pillar: "worlds-3d",
    workbench: "3d-relight",
    description: "Interactive photorealistic relighting from a single 2D photo via G-buffers & GLSL.",
    stages: ["brief", "concept", "assets", "build", "qa", "publish"],
    engineBadge: "Three.js + GLSL",
    source: "manifest",
  },
  {
    id: "geospatial-strategy-map",
    title: "Geospatial Hex Strategy Map",
    titleAr: "خريطة استراتيجية جغرافية",
    category: "geospatial",
    pillar: "worlds-3d",
    workbench: "3d-relight",
    description: "Public-data hexagonal strategy map built from USGS 3DEP DEMs, NLCD cover, and TIGER/Line.",
    stages: ["brief", "ingest", "assets", "build", "qa", "publish"],
    engineBadge: "H3 + DEM + WebGL",
    source: "manifest",
  },
  {
    id: "parallax-scrollytelling",
    title: "Parallax Scrollytelling Web",
    titleAr: "مواقع التمرير المتوازي",
    category: "interactive",
    pillar: "nanobanana",
    workbench: "nanobanana-lab",
    description: "Multi-plane RGBA parallax website and scroll-scrubbed product scrollytelling pipeline.",
    stages: ["brief", "concept", "assets", "build", "qa", "publish"],
    engineBadge: "Motion + RGBA Plates",
    source: "manifest",
  },
  {
    id: "sprite-and-2d-game",
    title: "Sprite Sheet & 2D Game",
    titleAr: "سبرايت شفاف وألعاب ثنائية الأبعاد",
    category: "games",
    pillar: "nanobanana",
    workbench: "nanobanana-lab",
    description: "Nano Banana 3 RGBA sprite-sheet generation, live specular text editing, and 2D game world.",
    stages: ["brief", "concept", "assets", "build", "qa", "publish"],
    engineBadge: "NanoBanana 3 RGBA",
    source: "manifest",
  },
  {
    id: "website-builder",
    title: "Interactive Website Builder",
    titleAr: "مُنشئ المواقع التفاعلية",
    category: "web",
    pillar: "nanobanana",
    workbench: "nanobanana-lab",
    description: "End-to-end website design, scaffold, interactive media integration, and browser QA.",
    stages: ["brief", "design", "assets", "build", "qa", "publish"],
    engineBadge: "Vite + Motion + QA",
    source: "manifest",
  },
  {
    id: "beat-synced-mv",
    title: "Beat-Synced Music Video",
    titleAr: "فيديو موسيقي متزامن مع الإيقاع",
    category: "audio",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Beat-synced 2D anime and stylized music video driven by voice brief and master audio.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "DSP Beat + Runway MCP",
    source: "manifest",
  },
  {
    id: "motion-canvas-explainer",
    title: "Motion Canvas Explainer",
    titleAr: "شرح Motion Canvas البرمجي",
    category: "animation",
    pillar: "video-cinema",
    workbench: "co-production",
    description: "Programmatic motion-graphics explainer combining generator choreography and FFmpeg mux.",
    stages: ["research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "Motion Canvas + FFmpeg",
    source: "manifest",
  },
  {
    id: "cv-biomechanics-hud",
    title: "CV Biomechanics Coaching HUD",
    titleAr: "تحليل الحركة والبيوميكانيك",
    category: "cv",
    pillar: "orchestration",
    workbench: "co-production",
    description: "33-keypoint sports and exercise biomechanics analyzer with coaching HUD telemetry.",
    stages: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    engineBadge: "MediaPipe + Remotion HUD",
    source: "manifest",
  },
  {
    id: "mobile-app-builder",
    title: "Mobile App & Device Builder",
    titleAr: "بناء تطبيقات الجوال",
    category: "mobile",
    pillar: "app-device",
    workbench: "app-simulator",
    description: "End-to-end iOS and Android mobile app scaffold, Flutter/Android SDK build, and device QA.",
    stages: ["brief", "design", "assets", "build", "qa", "publish"],
    engineBadge: "Flutter + Android SDK",
    source: "manifest",
  },
];

export const STUDIO_PILLARS: ReadonlyArray<{
  id: StudioPillarId;
  title: string;
  titleAr: string;
  subtitle: string;
  workbench: WorkbenchId;
  accent: "amber" | "green" | "blue" | "red";
  pipelineCount: number;
  metricsLabel: string;
}> = [
  {
    id: "orchestration",
    title: "Command & Orchestration",
    titleAr: "القيادة والتنسيق",
    subtitle: "30 manifests, SSE live watcher, CV HUD, clip extraction & KLI gates",
    workbench: "command-hub",
    accent: "amber",
    pipelineCount: 6,
    metricsLabel: "SSE + 30 PIPELINES",
  },
  {
    id: "video-cinema",
    title: "Cinema & Motion Engines",
    titleAr: "السينما والموشن",
    subtitle: "Runway MCP Gen-4.5, Remotion, Motion Canvas, beat-synced MV & FFmpeg",
    workbench: "co-production",
    accent: "green",
    pipelineCount: 9,
    metricsLabel: "RUNWAY MCP + MOTION",
  },
  {
    id: "nanobanana",
    title: "NanoBanana Visual Lab",
    titleAr: "مختبر نانو بنانا",
    subtitle: "4-channel RGBA sprites, specular text inpainting, parallax & web builder",
    workbench: "nanobanana-lab",
    accent: "amber",
    pipelineCount: 4,
    metricsLabel: "RGBA + PARALLAX",
  },
  {
    id: "worlds-3d",
    title: "3D Worlds & PBR Relight",
    titleAr: "العوالم الثلاثية والإضاءة",
    subtitle: "Three.js deferred G-Buffer relighting, Blender 4.5 MCP & H3 geo maps",
    workbench: "3d-relight",
    accent: "blue",
    pipelineCount: 3,
    metricsLabel: "THREE.JS + BLENDER 4.5",
  },
  {
    id: "print-maison",
    title: "Maison Print & QA Gates",
    titleAr: "المطبوعات وضمان الجودة",
    subtitle: "Offline OFL typography, anti-AI-tells, face gate, brand lint & CMYK PDF",
    workbench: "print-qa",
    accent: "red",
    pipelineCount: 5,
    metricsLabel: "OFL + 4 QA GATES",
  },
  {
    id: "app-device",
    title: "App & Device Simulator",
    titleAr: "محاكي التطبيقات والأجهزة",
    subtitle: "Flutter Impeller viewport, Android SDK ADB bridge & interactive screen demos",
    workbench: "app-simulator",
    accent: "green",
    pipelineCount: 2,
    metricsLabel: "FLUTTER + ANDROID SDK",
  },
];

interface StudioState {
  workbench: WorkbenchId;
  theme: StudioTheme;
  locale: StudioLocale;
  projects: ProjectSummary[];
  projectsLoading: boolean;
  projectsError: string | null;
  activeProjectId: string | null;
  activeProject: BoardState | null;
  activeProjectLoading: boolean;
  activeProjectError: string | null;
  pipelines: PipelineSpec[];
  doctor: DoctorToolStatus[];
  doctorLastChecked: number | null;
  doctorProbing: boolean;
  hasGeminiKey: boolean;
  sseStatus: SseStatus;
  lastSseEventAt: number | null;
  commandPaletteOpen: boolean;
  launcherOpen: boolean;
  launcherPreselectedPipeline: string | null;
}

const THEME_KEY = "backlot.theme";
const LOCALE_KEY = "backlot.locale";

function readInitialTheme(): StudioTheme {
  if (typeof window === "undefined") return "dark";
  try {
    return window.localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

function readInitialLocale(): StudioLocale {
  if (typeof window === "undefined") return "en";
  try {
    return window.localStorage.getItem(LOCALE_KEY) === "ar" ? "ar" : "en";
  } catch {
    return "en";
  }
}

function isStaticMode(): boolean {
  if (typeof window === "undefined") return false;
  return new URLSearchParams(window.location.search).has("static");
}

function parseRouteFromLocation(): { workbench: WorkbenchId; projectId: string | null } {
  if (typeof window === "undefined") {
    return { workbench: "command-hub", projectId: null };
  }
  const path = window.location.pathname;
  const params = new URLSearchParams(window.location.search);
  const queryWb = params.get("workbench") as WorkbenchId | null;

  if (path.startsWith("/p/")) {
    const rawId = path.slice("/p/".length).split("/")[0] || "";
    const decoded = rawId ? decodeURIComponent(rawId) : null;
    const validWb =
      queryWb && WORKBENCH_META.some((w) => w.id === queryWb)
        ? queryWb
        : "co-production";
    return { workbench: validWb, projectId: decoded };
  }

  if (queryWb && WORKBENCH_META.some((w) => w.id === queryWb)) {
    return { workbench: queryWb, projectId: null };
  }
  return { workbench: "command-hub", projectId: null };
}

function applyDomTheme(theme: StudioTheme): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = theme;
  try {
    window.localStorage.setItem(THEME_KEY, theme);
  } catch {
    // ignore storage quota errors
  }
}

function applyDomLocale(locale: StudioLocale): void {
  if (typeof document === "undefined") return;
  document.documentElement.lang = locale === "ar" ? "ar-KW" : "en";
  document.documentElement.dir = locale === "ar" ? "rtl" : "ltr";
  try {
    window.localStorage.setItem(LOCALE_KEY, locale);
  } catch {
    // ignore storage quota errors
  }
}

const initialRoute = parseRouteFromLocation();

let state: StudioState = {
  workbench: initialRoute.workbench,
  theme: readInitialTheme(),
  locale: readInitialLocale(),
  projects: [],
  projectsLoading: true,
  projectsError: null,
  activeProjectId: initialRoute.projectId,
  activeProject: null,
  activeProjectLoading: Boolean(initialRoute.projectId),
  activeProjectError: null,
  pipelines: PIPELINE_CATALOG,
  doctor: DEFAULT_DOCTOR_TOOLS,
  doctorLastChecked: null,
  doctorProbing: false,
  hasGeminiKey: false,
  sseStatus: isStaticMode() ? "static" : "connecting",
  lastSseEventAt: null,
  commandPaletteOpen: false,
  launcherOpen: false,
  launcherPreselectedPipeline: null,
};

applyDomTheme(state.theme);
applyDomLocale(state.locale);

const listeners = new Set<() => void>();

function emit(): void {
  for (const listener of listeners) {
    listener();
  }
}

function setState(patch: Partial<StudioState>): void {
  state = { ...state, ...patch };
  emit();
}

export function subscribeStudioStore(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getStudioSnapshot(): StudioState {
  return state;
}

export function useStudioStore(): StudioState {
  return useSyncExternalStore(subscribeStudioStore, getStudioSnapshot, getStudioSnapshot);
}

export function useStudioSelector<T>(selector: (s: StudioState) => T): T {
  return useSyncExternalStore(
    subscribeStudioStore,
    () => selector(getStudioSnapshot()),
    () => selector(getStudioSnapshot())
  );
}

function syncBrowserUrl(workbench: WorkbenchId, projectId: string | null): void {
  if (typeof window === "undefined") return;
  const currentParams = new URLSearchParams(window.location.search);
  const nextParams = new URLSearchParams();
  if (currentParams.has("static")) {
    nextParams.set("static", currentParams.get("static") || "1");
  }

  let targetPath = "/";
  if (projectId && workbench === "co-production") {
    targetPath = `/p/${encodeURIComponent(projectId)}`;
  } else if (projectId) {
    targetPath = `/p/${encodeURIComponent(projectId)}`;
    nextParams.set("workbench", workbench);
  } else if (workbench !== "command-hub") {
    nextParams.set("workbench", workbench);
  }

  const query = nextParams.toString();
  const nextUrl = query ? `${targetPath}?${query}` : targetPath;
  if (window.location.pathname + window.location.search !== nextUrl) {
    window.history.pushState({ workbench, projectId }, "", nextUrl);
  }
}

let projectEventsSource: EventSource | null = null;
let libraryEventsSource: EventSource | null = null;
let libraryDebounceTimer: number | null = null;
let projectDebounceTimer: number | null = null;

function teardownProjectEvents(): void {
  if (projectEventsSource) {
    projectEventsSource.close();
    projectEventsSource = null;
  }
  if (projectDebounceTimer !== null) {
    window.clearTimeout(projectDebounceTimer);
    projectDebounceTimer = null;
  }
}

function attachProjectEvents(projectId: string | null): void {
  teardownProjectEvents();
  if (!projectId || typeof window === "undefined" || isStaticMode()) return;

  const url = `/api/project/${encodeURIComponent(projectId)}/events`;
  const source = new EventSource(url);
  projectEventsSource = source;

  source.onmessage = (ev) => {
    try {
      const payload = JSON.parse(ev.data) as { type?: string };
      if (payload.type === "hello" || payload.type === "heartbeat") {
        setState({ sseStatus: "connected", lastSseEventAt: Date.now() });
        return;
      }
      if (payload.type === "change") {
        setState({ sseStatus: "connected", lastSseEventAt: Date.now() });
        if (projectDebounceTimer !== null) window.clearTimeout(projectDebounceTimer);
        projectDebounceTimer = window.setTimeout(() => {
          void fetchProjectState(projectId);
        }, 250);
      }
    } catch {
      // ignore malformed SSE payloads
    }
  };

  source.onerror = () => {
    setState({ sseStatus: "reconnecting" });
  };
}

export const studioActions = {
  setTheme(theme: StudioTheme): void {
    applyDomTheme(theme);
    setState({ theme });
  },

  toggleTheme(): void {
    const next: StudioTheme = state.theme === "dark" ? "light" : "dark";
    studioActions.setTheme(next);
  },

  setLocale(locale: StudioLocale): void {
    applyDomLocale(locale);
    setState({ locale });
  },

  toggleLocale(): void {
    const next: StudioLocale = state.locale === "en" ? "ar" : "en";
    studioActions.setLocale(next);
  },

  setWorkbench(workbench: WorkbenchId, projectId?: string | null): void {
    const resolvedProjectId =
      projectId !== undefined
        ? projectId
        : workbench === "command-hub"
          ? state.activeProjectId
          : state.activeProjectId;

    setState({ workbench, activeProjectId: resolvedProjectId });
    syncBrowserUrl(workbench, workbench === "command-hub" ? null : resolvedProjectId);

    if (resolvedProjectId && workbench === "co-production") {
      void fetchProjectState(resolvedProjectId);
      attachProjectEvents(resolvedProjectId);
    }
  },

  openProject(projectId: string, workbench: WorkbenchId = "co-production"): void {
    setState({
      activeProjectId: projectId,
      workbench,
      activeProjectLoading: true,
      activeProjectError: null,
    });
    syncBrowserUrl(workbench, projectId);
    void fetchProjectState(projectId);
    attachProjectEvents(projectId);
  },

  setCommandPaletteOpen(open: boolean): void {
    setState({ commandPaletteOpen: open });
  },

  openLauncher(pipelineId: string | null = null): void {
    setState({ launcherOpen: true, launcherPreselectedPipeline: pipelineId });
  },

  closeLauncher(): void {
    setState({ launcherOpen: false, launcherPreselectedPipeline: null });
  },

  handlePopState(): void {
    const next = parseRouteFromLocation();
    setState({ workbench: next.workbench, activeProjectId: next.projectId });
    if (next.projectId) {
      void fetchProjectState(next.projectId);
      attachProjectEvents(next.projectId);
    } else {
      teardownProjectEvents();
    }
  },
};

export async function fetchProjects(): Promise<void> {
  setState({ projectsLoading: state.projects.length === 0, projectsError: null });
  try {
    const res = await fetch("/api/projects", { headers: { Accept: "application/json" } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = (await res.json()) as ProjectSummary[];
    setState({
      projects: Array.isArray(data) ? data : [],
      projectsLoading: false,
      projectsError: null,
    });
  } catch (err) {
    setState({
      projectsLoading: false,
      projectsError: err instanceof Error ? err.message : "Failed to load projects",
    });
  }
}

export async function fetchProjectState(projectId: string): Promise<void> {
  if (!projectId) return;
  setState({ activeProjectLoading: true, activeProjectError: null });
  try {
    const res = await fetch(`/api/project/${encodeURIComponent(projectId)}/state`, {
      headers: { Accept: "application/json" },
    });
    if (!res.ok) {
      const msg = res.status === 404 ? "PROJECT NOT FOUND" : `HTTP ${res.status}`;
      throw new Error(msg);
    }
    const data = (await res.json()) as BoardState;
    setState({
      activeProject: data,
      activeProjectLoading: false,
      activeProjectError: null,
    });
  } catch (err) {
    setState({
      activeProject: null,
      activeProjectLoading: false,
      activeProjectError: err instanceof Error ? err.message : "Failed to load project state",
    });
  }
}

export async function fetchPipelines(): Promise<void> {
  try {
    const res = await fetch("/api/pipelines", { headers: { Accept: "application/json" } });
    if (!res.ok) return;
    type RawPipe = {
      name?: string;
      id?: string;
      category?: string;
      description?: string;
      stages?: Array<string | { name: string }>;
      sample?: PipelineSampleMeta;
    };
    const json = (await res.json()) as RawPipe[] | { pipelines?: RawPipe[] };
    const raw = Array.isArray(json) ? json : json.pipelines || [];
    if (!Array.isArray(raw) || raw.length === 0) return;

    const byId = new Map(PIPELINE_CATALOG.map((p) => [p.id, p]));
    for (const item of raw) {
      const id = item.id || item.name;
      if (!id) continue;
      const existing = byId.get(id);
      const stages = (item.stages || []).map((s) => (typeof s === "string" ? s : s.name));
      // A pipeline without a recorded sample gets no poster path (the hub shows a "no sample yet" slate).
      const defaultSample: PipelineSampleMeta = item.sample || {
        poster: "",
        mediaKind: "PIPELINE",
        outputSpec: "Deterministic Studio Output",
        caption: existing?.description || item.description || id,
        captionAr: existing?.titleAr || id,
      };
      if (existing) {
        byId.set(id, {
          ...existing,
          description: item.description || existing.description,
          stages: stages.length ? stages : existing.stages,
          sample: item.sample || existing.sample || defaultSample,
        });
      } else {
        byId.set(id, {
          id,
          title: id.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()),
          titleAr: id,
          category: item.category || "custom",
          pillar: "orchestration",
          workbench: "co-production",
          description: item.description || "OpenMontage pipeline manifest",
          stages,
          engineBadge: "Manifest",
          source: "manifest",
        });
      }
    }
    setState({ pipelines: Array.from(byId.values()) });
  } catch {
    // The built-in catalog already holds every pipeline.
  }
}

export async function runDoctorProbe(): Promise<void> {
  setState({
    doctorProbing: true,
    doctor: state.doctor.map((t) => ({ ...t, status: "probing" })),
  });

  try {
    const [healthRes, doctorRes] = await Promise.allSettled([
      fetch("/api/health", { headers: { Accept: "application/json" } }),
      fetch("/api/doctor", { headers: { Accept: "application/json" } }),
    ]);

    const serverOk =
      healthRes.status === "fulfilled" && healthRes.value.ok;

    if (doctorRes.status === "fulfilled" && doctorRes.value.ok) {
      const payload = (await doctorRes.value.json()) as {
        has_gemini_key?: boolean;
        tools?: Record<string, { name?: string; category?: string; ok?: boolean; status?: string; version?: string; detail?: string }>;
        checks?: Array<{ id?: string; name?: string; category?: string; ok?: boolean; status?: string; version?: string; detail?: string }>;
      };

      const nextTools = DEFAULT_DOCTOR_TOOLS.map((base) => {
        const fromDict = payload.tools?.[base.id];
        const fromArr = payload.checks?.find(
          (c) => c.id === base.id || c.name?.toLowerCase() === base.label.toLowerCase()
        );
        const match = fromDict || fromArr;
        if (!match) {
          return { ...base, status: serverOk ? ("ready" as const) : ("standby" as const) };
        }
        const resolvedStatus: DoctorToolStatus["status"] =
          match.status === "ready" || match.ok === true
            ? "ready"
            : match.status === "offline" || match.ok === false
              ? "offline"
              : "standby";
        return {
          ...base,
          label: base.id === "rtx-5060-ti" && match.name ? match.name : base.label,
          category: match.category || base.category,
          status: resolvedStatus,
          version: match.version || base.version,
          detail: match.detail || base.detail,
        };
      });

      setState({
        doctor: nextTools,
        doctorLastChecked: Date.now(),
        doctorProbing: false,
        hasGeminiKey: Boolean(payload.has_gemini_key),
      });
      return;
    }

    // Backend doesn't expose /api/doctor yet; probe browser WebGL2 + server health honestly.
    let webglDetail = "NVENC HEVC + WebGL2/CUDA compute";
    let gpuReady = false;
    try {
      const canvas = document.createElement("canvas");
      const gl = canvas.getContext("webgl2");
      if (gl) {
        const dbg = gl.getExtension("WEBGL_debug_renderer_info");
        if (dbg) {
          const renderer = gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL);
          if (typeof renderer === "string" && renderer.trim()) {
            webglDetail = renderer.slice(0, 48);
          }
        }
        gpuReady = true;
      }
    } catch {
      gpuReady = false;
    }

    const nextTools: DoctorToolStatus[] = DEFAULT_DOCTOR_TOOLS.map((tool) => {
      if (tool.id === "rtx-5060-ti") {
        return {
          ...tool,
          status: gpuReady ? "ready" : "standby",
          detail: webglDetail,
        };
      }
      return {
        ...tool,
        status: serverOk ? "standby" : "offline",
        detail: serverOk
          ? `${tool.detail} (API standby)`
          : "Backlot server unreachable",
      };
    });

    setState({
      doctor: nextTools,
      doctorLastChecked: Date.now(),
      doctorProbing: false,
    });
  } catch {
    setState({
      doctor: DEFAULT_DOCTOR_TOOLS.map((t) => ({ ...t, status: "offline" })),
      doctorLastChecked: Date.now(),
      doctorProbing: false,
    });
  }
}

export async function createProject(payload: CreateProjectPayload): Promise<CreateProjectResult> {
  const cleanId = payload.project_id
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9-_]+/g, "-")
    .replace(/^-+|-+$/g, "");

  if (!cleanId) {
    return {
      ok: false,
      project_id: "",
      error: "Project ID must contain letters or digits.",
    };
  }

  const cliFallback = `bin/om new ${cleanId} --pipeline ${payload.pipeline_type} --title "${payload.title.replace(/"/g, '\\"')}"`;

  try {
    const res = await fetch("/api/projects", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        project_id: cleanId,
        title: payload.title.trim() || cleanId,
        pipeline_type: payload.pipeline_type,
        style_playbook: payload.style_playbook || undefined,
        brief: payload.brief?.trim() || undefined,
      }),
    });

    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const errJson = (await res.json()) as { detail?: string; error?: string };
        detail = errJson.detail || errJson.error || detail;
      } catch {
        // ignore non-json body
      }
      return {
        ok: false,
        project_id: cleanId,
        fallbackCommand: cliFallback,
        error: detail,
      };
    }

    await fetchProjects();
    studioActions.closeLauncher();
    studioActions.openProject(cleanId, "co-production");
    return { ok: true, project_id: cleanId };
  } catch (err) {
    return {
      ok: false,
      project_id: cleanId,
      fallbackCommand: cliFallback,
      error: err instanceof Error ? err.message : "Network error creating project",
    };
  }
}

export function startStudioSync(): () => void {
  void fetchProjects();
  void fetchPipelines();
  void runDoctorProbe();

  if (state.activeProjectId) {
    void fetchProjectState(state.activeProjectId);
    attachProjectEvents(state.activeProjectId);
  }

  const onPopState = () => studioActions.handlePopState();
  window.addEventListener("popstate", onPopState);

  if (!isStaticMode()) {
    setState({ sseStatus: "connecting" });
    const libSource = new EventSource("/api/library/events");
    libraryEventsSource = libSource;

    libSource.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data) as { type?: string; project_id?: string };
        if (data.type === "hello" || data.type === "heartbeat") {
          setState({ sseStatus: "connected", lastSseEventAt: Date.now() });
          return;
        }
        if (data.type === "change") {
          setState({ sseStatus: "connected", lastSseEventAt: Date.now() });
          if (libraryDebounceTimer !== null) window.clearTimeout(libraryDebounceTimer);
          libraryDebounceTimer = window.setTimeout(() => {
            void fetchProjects();
            if (state.activeProjectId && data.project_id === state.activeProjectId) {
              void fetchProjectState(state.activeProjectId);
            }
          }, 250);
        }
      } catch {
        // ignore malformed SSE payloads
      }
    };

    libSource.onerror = () => {
      setState({ sseStatus: "reconnecting" });
    };
  } else {
    setState({ sseStatus: "static" });
  }

  return () => {
    window.removeEventListener("popstate", onPopState);
    if (libraryEventsSource) {
      libraryEventsSource.close();
      libraryEventsSource = null;
    }
    if (libraryDebounceTimer !== null) {
      window.clearTimeout(libraryDebounceTimer);
      libraryDebounceTimer = null;
    }
    teardownProjectEvents();
  };
}
