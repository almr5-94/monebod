"""The film company's shared vocabulary: what each atomic choice means on screen.

The enums mirror ``schemas/artifacts/shot_specs.schema.json``; the phrase tables are the words the shot
compiler hands to image and video models. Keep both in step: ``tests/lib/test_film_company.py`` checks that
every schema enum value has a phrase here.
"""

from __future__ import annotations

SHOT_SIZE = {
    "extreme_wide": "extreme wide shot, the figure small inside the environment",
    "wide": "wide shot that shows the whole space",
    "full": "full shot, head to toe in frame",
    "medium_wide": "medium wide shot, framed from the knees up",
    "medium": "medium shot, framed from the waist up",
    "medium_close_up": "medium close-up, framed from the chest up",
    "close_up": "close-up on the face",
    "extreme_close_up": "extreme close-up on a single detail",
    "insert": "insert shot of the detail, tightly framed",
    "over_the_shoulder": "over-the-shoulder shot",
    "pov": "point-of-view shot through the character's eyes",
    "two_shot": "two-shot holding both people in frame",
    "group": "group shot",
}

ANGLE = {
    "eye_level": "camera at eye level",
    "low": "low angle looking up",
    "high": "high angle looking down",
    "dutch": "dutch angle, the horizon tilted",
    "overhead": "straight-down overhead angle",
    "worms_eye": "worm's-eye view from the floor",
    "birds_eye": "bird's-eye view from far above",
    "shoulder_level": "camera at shoulder level",
    "hip_level": "camera at hip level",
}

HEIGHT = {
    "ground": "lens on the ground",
    "knee": "lens at knee height",
    "hip": "lens at hip height",
    "chest": "lens at chest height",
    "eye": "lens at eye height",
    "high": "lens above head height",
    "overhead": "lens directly overhead",
    "aerial": "aerial height",
}

MOVE = {
    "static": "locked-off static camera",
    "pan": "the camera pans",
    "tilt": "the camera tilts",
    "dolly_in": "the camera dollies in",
    "dolly_out": "the camera dollies out",
    "truck_left": "the camera trucks left",
    "truck_right": "the camera trucks right",
    "pedestal_up": "the camera rises on a pedestal move",
    "pedestal_down": "the camera lowers on a pedestal move",
    "crane_up": "the camera cranes up",
    "crane_down": "the camera cranes down",
    "handheld": "handheld camera with natural breathing movement",
    "steadicam": "smooth steadicam follow",
    "gimbal": "smooth gimbal move",
    "orbit": "the camera orbits the subject",
    "zoom_in": "slow optical zoom in",
    "zoom_out": "slow optical zoom out",
    "push_in": "the camera pushes in",
    "pull_out": "the camera pulls out",
    "whip_pan": "fast whip pan",
    "rack_focus": "static frame with a rack focus",
    "drone": "drone move",
    "dolly_zoom": "dolly zoom, background stretching while the subject holds size",
    "tracking": "the camera tracks alongside the subject",
}

SPEED = {
    "imperceptible": "so slowly it is barely felt",
    "slow": "slowly",
    "medium": "at a measured pace",
    "fast": "quickly",
    "snap": "in a sudden snap",
}

DOF = {
    "shallow": "shallow depth of field, background falling into soft bokeh",
    "medium": "moderate depth of field, background readable but soft",
    "deep": "deep focus, foreground to background sharp",
}

COMPOSITION = {
    "rule_of_thirds": "composed on the rule of thirds",
    "centered": "centred composition",
    "symmetry": "symmetrical composition",
    "leading_lines": "leading lines draw the eye to the subject",
    "negative_space": "generous negative space around the subject",
    "frame_within_frame": "the subject framed inside a doorway or window",
    "golden_ratio": "composed on the golden ratio",
    "diagonal": "strong diagonal composition",
    "layered_depth": "layered foreground, midground and background",
}

SCREEN_DIR = {
    "left_to_right": "movement and gaze run left to right",
    "right_to_left": "movement and gaze run right to left",
    "toward_camera": "moving toward camera",
    "away_from_camera": "moving away from camera",
    "neutral": "neutral screen direction",
}

LIGHT_SETUP = {
    "high_key": "high-key lighting, bright and even with soft shadows",
    "low_key": "low-key lighting, deep shadows and a single strong source",
    "natural": "natural available light",
    "practical": "lit by practical lamps visible in frame",
    "silhouette": "the subject in silhouette against a bright background",
    "rembrandt": "Rembrandt lighting with a small triangle of light on the shadow cheek",
    "butterfly": "butterfly lighting from above and in front",
    "split": "split lighting, half the face in shadow",
    "loop": "loop lighting with a soft nose shadow",
    "broad": "broad lighting on the side of the face toward camera",
    "short": "short lighting on the side of the face away from camera",
    "chiaroscuro": "chiaroscuro contrast",
    "overcast_soft": "soft overcast daylight",
    "golden_hour": "low warm golden-hour sun",
    "blue_hour": "cool blue-hour ambient light",
    "night_neon": "night lit by coloured neon",
}

KEY_DIR = {
    "front": "key light from the front",
    "front_left": "key light from front left",
    "left": "key light from frame left",
    "back_left": "key light from behind, frame left",
    "back": "key light from behind the subject",
    "back_right": "key light from behind, frame right",
    "right": "key light from frame right",
    "front_right": "key light from front right",
    "top": "key light from directly above",
    "under": "key light from below",
}

QUALITY = {
    "hard": "hard light with crisp shadow edges",
    "soft": "soft light with gentle shadow falloff",
    "diffused": "diffused light through fabric",
    "bounced": "bounced light, very soft",
}

TOD = {
    "dawn": "at dawn", "morning": "in the morning", "midday": "at midday", "afternoon": "in the afternoon",
    "golden_hour": "at golden hour", "sunset": "at sunset", "blue_hour": "at blue hour", "dusk": "at dusk",
    "night": "at night", "interior": "indoors",
}

WEATHER = {
    "clear": "clear sky", "partly_cloudy": "partly cloudy", "overcast": "overcast", "rain": "rain falling",
    "drizzle": "light drizzle", "fog": "fog", "mist": "light mist", "snow": "snow", "dust": "dust in the air",
    "wind": "wind moving fabric and hair", "storm": "storm", "indoor": "",
}

HAZE = {"none": "", "light": "a light atmospheric haze", "medium": "visible haze catching the light",
        "heavy": "heavy haze with strong light shafts"}

# Durations each model accepts (seconds). Omni 1.2 Flash: any whole second 3-15; Veo 3.1 Lite: 4/6/8;
# Runway gen4_turbo and gen4_aleph: 5 or 10.
FLOW_VIDEO_DURATIONS = {"omni-1.2-flash": tuple(range(3, 16)), "veo-lite": (4, 6, 8), "veo-lite-lp": (4, 6, 8)}
RUNWAY_VIDEO_DURATIONS = {"gen4_turbo": (5, 10), "gen4_aleph": (5, 10)}
FLOW_VIDEO_ASPECTS = ("16:9", "9:16")
FLOW_MAX_I2I_REFS = 14
FLOW_MAX_R2V_REFS = 7
FLOW_R2V_REFS_BY_MODEL = {"omni-1.2-flash": 7, "veo-lite": 3, "veo-lite-lp": 3}
FLOW_VIDEO_RESOLUTION = "720p"  # Omni renders 360p/720p; upscale to 1080p afterwards costs 0 credits

RUNWAY_IMAGE_RATIO = {"16:9": "1920:1080", "9:16": "1080:1920", "1:1": "1080:1080", "4:5": "1080:1350",
                      "4:3": "1440:1080", "3:4": "1080:1440", "21:9": "2112:912", "2.39:1": "2112:912",
                      "3:2": "1620:1080", "2:3": "1080:1620"}
RUNWAY_VIDEO_RATIO = {"16:9": "1280:720", "9:16": "720:1280", "1:1": "960:960", "4:3": "1104:832",
                      "3:4": "832:1104", "4:5": "832:1104", "21:9": "1584:672", "2.39:1": "1584:672",
                      "3:2": "1104:832", "2:3": "832:1104"}

PEOPLE_FREE_SIZES = frozenset({"insert", "extreme_close_up"})


def lens_character(mm: float) -> str:
    """What a focal length does to space and faces (full-frame equivalent)."""
    if mm <= 18:
        return f"{mm:g}mm ultra-wide lens, strong perspective stretch"
    if mm <= 28:
        return f"{mm:g}mm wide-angle lens, deep space and slight edge stretch"
    if mm <= 40:
        return f"{mm:g}mm wide-normal lens, natural perspective"
    if mm <= 60:
        return f"{mm:g}mm normal lens, true-to-eye perspective"
    if mm <= 105:
        return f"{mm:g}mm short telephoto lens, flattering compression"
    return f"{mm:g}mm long telephoto lens, compressed background"


def dof_from_aperture(f: float) -> str:
    if f <= 2.0:
        return "shallow"
    if f <= 5.6:
        return "medium"
    return "deep"


def shutter_character(angle: float) -> str:
    if angle < 90:
        return "narrow shutter, crisp staccato motion"
    if angle <= 200:
        return "180-degree shutter, natural motion blur"
    return "wide shutter, smeared dreamy motion"


def kelvin_words(k: int) -> str:
    if k <= 2700:
        return f"{k}K candle-warm amber"
    if k <= 3500:
        return f"{k}K warm tungsten"
    if k <= 4500:
        return f"{k}K warm-neutral"
    if k <= 5800:
        return f"{k}K neutral daylight"
    if k <= 7000:
        return f"{k}K cool daylight"
    return f"{k}K cold blue shade"


def fill_ratio_words(ratio: str) -> str:
    try:
        r = float(str(ratio).split(":")[0])
    except ValueError:
        return ""
    if r <= 2:
        return f"{ratio} key-to-fill, low contrast and open shadows"
    if r <= 4:
        return f"{ratio} key-to-fill, moderate contrast"
    if r <= 8:
        return f"{ratio} key-to-fill, dramatic contrast"
    return f"{ratio} key-to-fill, near-black shadows"


_NAMED = {
    "black": (0, 0, 0), "charcoal": (54, 69, 79), "slate": (112, 128, 144), "grey": (128, 128, 128),
    "silver": (192, 192, 192), "white": (255, 255, 255), "ivory": (255, 255, 240), "linen": (239, 230, 216),
    "sand": (194, 178, 128), "beige": (222, 205, 180), "tan": (210, 180, 140), "brown": (120, 72, 40),
    "chocolate": (82, 50, 30), "rust": (183, 65, 14), "ember orange": (200, 100, 45), "orange": (255, 140, 0),
    "amber": (255, 191, 0), "gold": (212, 175, 55), "mustard": (225, 173, 1), "yellow": (240, 220, 60),
    "olive": (128, 128, 0), "sage": (122, 139, 127), "green": (40, 140, 70), "forest green": (34, 85, 50),
    "teal": (0, 128, 128), "turquoise": (64, 200, 200), "sky blue": (135, 190, 235), "blue": (40, 80, 190),
    "navy": (31, 42, 68), "deep teal-black": (31, 42, 46), "indigo": (75, 0, 130), "violet": (140, 80, 180),
    "plum": (100, 40, 80), "burgundy": (128, 0, 32), "crimson": (190, 20, 50), "red": (210, 40, 40),
    "coral": (255, 127, 80), "blush pink": (230, 180, 180), "pink": (240, 150, 180),
}


def color_name(hex_code: str) -> str:
    """Nearest plain colour name for a hex code, so a model reads 'sage' rather than '#7A8B7F'."""
    h = hex_code.lstrip("#")
    try:
        rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return hex_code
    return min(_NAMED, key=lambda n: sum((a - b) ** 2 for a, b in zip(_NAMED[n], rgb)))

# ---- cartoon shows: routes, beats and the wording each face profile needs
CAMERA_ROUTES = ("flow_keyframe_then_i2v", "flow_r2v", "flow_t2v", "flow_image_only", "runway_gen45", "runway_seedance",
                 "runway_aleph_edit", "runway_multishot", "stock_footage", "archive", "3d_render", "motion_graphics",
                 "supplied_footage")
CARTOON_ROUTES = ("puppet_rig", "drawn_keys", "generated_stepped", "toon_3d", "stop_motion", "rotoscope")
ROUTES = CAMERA_ROUTES + CARTOON_ROUTES

CARTOON_BEATS = ("establishing", "cold_open", "title", "want", "obstacle", "escalation", "complication", "joke_setup",
                 "joke_payoff", "reaction", "runner", "act_break", "low_point", "climax", "resolution", "tag")

FACE_PROFILE_WORDS = {
    "two_eyes": "every face has two drawn eyes, each with its pupil, exactly as on the character's model sheet",
    "dot_eyes": "every face has two plain dot eyes, exactly as on the character's model sheet",
    "one_eye": "the character has one single eye with its pupil, exactly as on the model sheet",
    "many_eyes": "the character has exactly the eyes drawn on the model sheet, no more and no fewer",
    "faceless": "the head stays blank with no eyes, nose or mouth, exactly as on the model sheet",
    "masked": "the mask stays whole and unchanged, exactly as on the model sheet",
}
