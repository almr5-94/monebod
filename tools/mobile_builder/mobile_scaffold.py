"""Mobile project scaffold tool for Flutter and React Native / Expo.

Generates a multi-platform Flutter project (via ``flutter create`` with a clean
offline fallback) or an Expo TypeScript project, injects the Xcode
``DEVELOPMENT_TEAM`` setting into ``ios/Runner.xcodeproj/project.pbxproj``,
writes the ``ar-KW-u-nu-latn`` Latin-digit formatter helper, and verifies
the Flutter project with ``flutter analyze``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

DEFAULT_FLUTTER_BIN = Path.home() / "flutter" / "bin" / "flutter"
DEFAULT_TEAM_ID = "CHZPP8J8LH"
DEFAULT_LOCALE_TAG = "ar-KW-u-nu-latn"
DEFAULT_PLATFORMS = ["android", "ios", "web"]
ARABIC_INDIC_DIGITS_RE = re.compile(r"[\u0660-\u0669\u06F0-\u06F9]")


def find_flutter_bin(flutter_bin: Optional[str] = None) -> Optional[Path]:
    """Locate the Flutter CLI binary across Linux, macOS, and PATH installs."""
    candidates: list[Path] = []
    if flutter_bin:
        candidates.append(Path(flutter_bin).expanduser())
    env_bin = os.environ.get("FLUTTER_BIN")
    if env_bin:
        candidates.append(Path(env_bin).expanduser())
    candidates.extend([
        DEFAULT_FLUTTER_BIN,
        Path.home() / "development" / "flutter" / "bin" / "flutter",
        Path("/opt/homebrew/bin/flutter"),
        Path("/opt/homebrew/Caskroom/flutter/latest/flutter/bin/flutter"),
        Path("/usr/local/bin/flutter"),
    ])
    which_flutter = shutil.which("flutter")
    if which_flutter:
        candidates.append(Path(which_flutter))

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def build_flutter_env(flutter_path: Optional[Path] = None) -> dict[str, str]:
    """Build subprocess environment with Flutter/Dart on PATH."""
    env = dict(os.environ)
    if flutter_path is not None:
        bin_dir = str(flutter_path.parent)
        current_path = env.get("PATH", "")
        if bin_dir not in current_path.split(os.pathsep):
            env["PATH"] = f"{bin_dir}{os.pathsep}{current_path}" if current_path else bin_dir
    return env


def run_tool_subprocess(
    cmd: list[str],
    *,
    cwd: Optional[Path] = None,
    timeout: int = 300,
    env: Optional[dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a subprocess with UTF-8 decoding and without raising on non-zero."""
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def detect_framework(project_dir: Path) -> str:
    """Detect mobile framework ('flutter' or 'expo') from project files."""
    if (project_dir / "pubspec.yaml").is_file():
        return "flutter"
    if (project_dir / "app.json").is_file() or (project_dir / "package.json").is_file():
        return "expo"
    return "flutter"


def extract_development_team(pbxproj_path: Path) -> Optional[str]:
    """Extract DEVELOPMENT_TEAM from an Xcode project.pbxproj if present."""
    if not pbxproj_path.is_file():
        return None
    text = pbxproj_path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"DEVELOPMENT_TEAM\s*=\s*([A-Za-z0-9_\"']+);", text)
    if not match:
        return None
    return match.group(1).strip().strip('"').strip("'")


def sanitize_dart_package_name(raw_name: str) -> str:
    """Convert an arbitrary app name into a valid Dart snake_case identifier."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", raw_name.strip().lower()).strip("_")
    if not cleaned:
        return "monebod_app"
    if cleaned[0].isdigit():
        cleaned = f"app_{cleaned}"
    return cleaned


def sanitize_slug(raw_name: str) -> str:
    """Convert an arbitrary app name into an Expo/npm slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9-]+", "-", raw_name.strip().lower()).strip("-")
    return cleaned or "monebod-app"


def inject_development_team(pbxproj_path: Path, team_id: str) -> bool:
    """Inject or update ``DEVELOPMENT_TEAM = <team_id>;`` in Xcode buildSettings.

    Targets Runner application build configurations (and updates any existing
    DEVELOPMENT_TEAM directives) so Xcode Mac signing works out of the box.
    """
    if not pbxproj_path.is_file():
        return False

    content = pbxproj_path.read_text(encoding="utf-8")
    updated = content

    # Replace existing DEVELOPMENT_TEAM entries if any exist.
    if re.search(r"DEVELOPMENT_TEAM\s*=\s*[^;]*;", updated):
        updated = re.sub(
            r"DEVELOPMENT_TEAM\s*=\s*[^;]*;",
            f"DEVELOPMENT_TEAM = {team_id};",
            updated,
        )

    # Ensure every Runner target buildSettings block has DEVELOPMENT_TEAM.
    block_pattern = re.compile(r"(buildSettings\s*=\s*\{)([^}]*)(\})")

    def _inject_block(match: re.Match[str]) -> str:
        header, body, footer = match.group(1), match.group(2), match.group(3)
        if "DEVELOPMENT_TEAM" in body:
            return match.group(0)
        is_target_block = (
            "INFOPLIST_FILE = Runner/Info.plist;" in body
            or "ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon;" in body
            or "PRODUCT_BUNDLE_IDENTIFIER" in body
        )
        if not is_target_block:
            return match.group(0)
        indent = "\t\t\t\t"
        line_match = re.search(r"\n([ \t]+)[A-Z_\"[]", body)
        if line_match:
            indent = line_match.group(1)
        injection = f"\n{indent}DEVELOPMENT_TEAM = {team_id};"
        return f"{header}{injection}{body}{footer}"

    updated = block_pattern.sub(_inject_block, updated)

    if updated != content:
        pbxproj_path.write_text(updated, encoding="utf-8")
        return True
    return "DEVELOPMENT_TEAM" in updated


def _render_dart_formatters(locale_tag: str = DEFAULT_LOCALE_TAG) -> str:
    """Return the Dart Latin-digit formatter helper module."""
    return f"""/// Locale and Latin-digit formatting helpers pinned to `{locale_tag}`.
///
/// Enforces Latin digits (0-9) everywhere, including Arabic/RTL views.
library;

const String kDefaultLocaleTag = '{locale_tag}';
const bool kDefaultIsRtl = true;

const Map<int, String> _arabicIndicToLatin = <int, String>{{
  0x0660: '0',
  0x0661: '1',
  0x0662: '2',
  0x0663: '3',
  0x0664: '4',
  0x0665: '5',
  0x0666: '6',
  0x0667: '7',
  0x0668: '8',
  0x0669: '9',
  0x06F0: '0',
  0x06F1: '1',
  0x06F2: '2',
  0x06F3: '3',
  0x06F4: '4',
  0x06F5: '5',
  0x06F6: '6',
  0x06F7: '7',
  0x06F8: '8',
  0x06F9: '9',
}};

/// Convert any Arabic-Indic or Persian digits in [input] to ASCII Latin 0-9.
String toLatinDigits(String input) {{
  final StringBuffer buffer = StringBuffer();
  for (final int codeUnit in input.codeUnits) {{
    final String? mapped = _arabicIndicToLatin[codeUnit];
    if (mapped != null) {{
      buffer.write(mapped);
    }} else {{
      buffer.writeCharCode(codeUnit);
    }}
  }}
  return buffer.toString();
}}

/// Format [value] with Latin digits and thousands grouping for `{locale_tag}`.
String formatNumberLatin(
  num value, {{
  int decimalDigits = 0,
  String locale = kDefaultLocaleTag,
}}) {{
  assert(locale.isNotEmpty);
  final bool isNegative = value < 0;
  final num absValue = value.abs();
  final String fixed = absValue.toStringAsFixed(decimalDigits);
  final List<String> parts = fixed.split('.');
  final String intPart = parts[0];
  final StringBuffer grouped = StringBuffer();
  for (int i = 0; i < intPart.length; i++) {{
    final int remaining = intPart.length - i;
    if (i > 0 && remaining % 3 == 0) {{
      grouped.write(',');
    }}
    grouped.write(intPart[i]);
  }}
  final String sign = isNegative ? '-' : '';
  final String result = parts.length > 1
      ? '$sign${{grouped.toString()}}.${{parts[1]}}'
      : '$sign${{grouped.toString()}}';
  return toLatinDigits(result);
}}

/// Format a currency amount (default KWD, 3 decimals) with Latin digits 0-9.
String formatCurrencyKwd(
  num amount, {{
  int decimalDigits = 3,
  String currencyCode = 'KWD',
  String locale = kDefaultLocaleTag,
}}) {{
  final String formatted = formatNumberLatin(
    amount,
    decimalDigits: decimalDigits,
    locale: locale,
  );
  return '$formatted $currencyCode';
}}

/// Format [date] as YYYY-MM-DD using Latin digits 0-9.
String formatDateLatin(
  DateTime date, {{
  String locale = kDefaultLocaleTag,
}}) {{
  assert(locale.isNotEmpty);
  final String y = date.year.toString().padLeft(4, '0');
  final String m = date.month.toString().padLeft(2, '0');
  final String d = date.day.toString().padLeft(2, '0');
  return toLatinDigits('$y-$m-$d');
}}

/// Format [value] as a percentage string with Latin digits 0-9.
String formatPercentLatin(
  num value, {{
  int decimalDigits = 0,
  bool isFraction = false,
  String locale = kDefaultLocaleTag,
}}) {{
  final num pct = isFraction ? value * 100 : value;
  final String formatted = formatNumberLatin(
    pct,
    decimalDigits: decimalDigits,
    locale: locale,
  );
  return '$formatted%';
}}
"""


def _render_offline_pbxproj(bundle_id: str, team_id: str) -> str:
    """Minimal valid Xcode Runner project.pbxproj for offline scaffolding."""
    return f"""// !$*UTF8*$!
{{
\tarchiveVersion = 1;
\tclasses = {{
\t}};
\tobjectVersion = 54;
\tobjects = {{
\t\t97C147061CF9000F007C117D /* Debug */ = {{
\t\t\tisa = XCBuildConfiguration;
\t\t\tbuildSettings = {{
\t\t\t\tDEVELOPMENT_TEAM = {team_id};
\t\t\t\tASSETCATALOG_COMPILER_APPICON_NAME = AppIcon;
\t\t\t\tCODE_SIGN_STYLE = Automatic;
\t\t\t\tINFOPLIST_FILE = Runner/Info.plist;
\t\t\t\tPRODUCT_BUNDLE_IDENTIFIER = {bundle_id};
\t\t\t\tPRODUCT_NAME = "$(TARGET_NAME)";
\t\t\t\tSWIFT_VERSION = 5.0;
\t\t\t}};
\t\t\tname = Debug;
\t\t}};
\t\t97C147071CF9000F007C117D /* Release */ = {{
\t\t\tisa = XCBuildConfiguration;
\t\t\tbuildSettings = {{
\t\t\t\tDEVELOPMENT_TEAM = {team_id};
\t\t\t\tASSETCATALOG_COMPILER_APPICON_NAME = AppIcon;
\t\t\t\tCODE_SIGN_STYLE = Automatic;
\t\t\t\tINFOPLIST_FILE = Runner/Info.plist;
\t\t\t\tPRODUCT_BUNDLE_IDENTIFIER = {bundle_id};
\t\t\t\tPRODUCT_NAME = "$(TARGET_NAME)";
\t\t\t\tSWIFT_VERSION = 5.0;
\t\t\t}};
\t\t\tname = Release;
\t\t}};
\t}};
\trootObject = 97C146E61CF9000F007C117D /* Project object */;
}}
"""


def _write_offline_flutter_skeleton(
    project_dir: Path,
    package_name: str,
    app_title: str,
    bundle_id: str,
    team_id: str,
    platforms: list[str],
) -> list[str]:
    """Generate a clean Flutter project structure when Flutter CLI is offline/unavailable."""
    written: list[str] = []

    def _write(rel: str, content: str) -> None:
        target = project_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            comp_dir = project_dir / "components"
            comp_dir.mkdir(parents=True, exist_ok=True)
            archived = comp_dir / target.name
            idx = 1
            while archived.exists():
                archived = comp_dir / f"{target.stem}_v{idx}{target.suffix}"
                idx += 1
            target.replace(archived)
        target.write_text(content, encoding="utf-8")
        written.append(str(target))

    _write(
        "pubspec.yaml",
        f"""name: {package_name}
description: "{app_title}"
publish_to: 'none'
version: 1.0.0+1

environment:
  sdk: ^3.5.0

dependencies:
  flutter:
    sdk: flutter

dev_dependencies:
  flutter_test:
    sdk: flutter
  flutter_lints: ^5.0.0

flutter:
  uses-material-design: true
""",
    )
    _write(
        "analysis_options.yaml",
        "include: package:flutter_lints/flutter.yaml\n",
    )
    _write(
        "lib/main.dart",
        f"""import 'package:flutter/material.dart';
import 'utils/formatters.dart';

void main() {{
  runApp(const MonebodApp());
}}

class MonebodApp extends StatelessWidget {{
  const MonebodApp({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return MaterialApp(
      title: '{app_title}',
      debugShowCheckedModeBanner: false,
      home: Directionality(
        textDirection: TextDirection.rtl,
        child: Scaffold(
          appBar: AppBar(title: const Text('{app_title}')),
          body: Center(
            child: Text(formatCurrencyKwd(12.5)),
          ),
        ),
      ),
    );
  }}
}}
""",
    )
    _write(
        "test/widget_test.dart",
        f"""import 'package:flutter_test/flutter_test.dart';
import 'package:{package_name}/utils/formatters.dart';

void main() {{
  test('formatNumberLatin enforces Latin 0-9 digits', () {{
    expect(toLatinDigits('١٢٣٤'), '1234');
    expect(formatNumberLatin(1250), '1,250');
    expect(formatCurrencyKwd(12.5), '12.500 KWD');
  }});
}}
""",
    )

    if "ios" in platforms:
        _write("ios/Runner.xcodeproj/project.pbxproj", _render_offline_pbxproj(bundle_id, team_id))
        _write(
            "ios/Runner/Info.plist",
            f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
\t<key>CFBundleDisplayName</key>
\t<string>{app_title}</string>
\t<key>CFBundleIdentifier</key>
\t<string>$(PRODUCT_BUNDLE_IDENTIFIER)</string>
\t<key>CFBundleName</key>
\t<string>{package_name}</string>
</dict>
</plist>
""",
        )
        _write(
            "ios/Runner/Assets.xcassets/AppIcon.appiconset/Contents.json",
            json.dumps({"images": [], "info": {"version": 1, "author": "xcode"}}, indent=2) + "\n",
        )

    if "android" in platforms:
        _write(
            "android/app/src/main/AndroidManifest.xml",
            f"""<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application
        android:label="{app_title}"
        android:icon="@mipmap/ic_launcher">
    </application>
</manifest>
""",
        )
        _write(
            "android/app/build.gradle.kts",
            f"""android {{
    namespace = "{bundle_id}"
    defaultConfig {{
        applicationId = "{bundle_id}"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
    }}
}}
""",
        )

    if "web" in platforms:
        _write(
            "web/index.html",
            f"""<!DOCTYPE html>
<html lang="ar-KW-u-nu-latn" dir="rtl">
<head>
  <meta charset="UTF-8">
  <title>{app_title}</title>
</head>
<body>
  <script src="flutter_bootstrap.js" async></script>
</body>
</html>
""",
        )

    return written


def _scaffold_expo(
    project_dir: Path,
    slug: str,
    app_title: str,
    bundle_id: str,
    locale_tag: str,
    rtl: bool,
) -> list[str]:
    """Generate a React Native + Expo TypeScript project with navigation and ar-KW-u-nu-latn."""
    written: list[str] = []

    def _write(rel: str, content: str) -> None:
        target = project_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            comp_dir = project_dir / "components"
            comp_dir.mkdir(parents=True, exist_ok=True)
            archived = comp_dir / target.name
            idx = 1
            while archived.exists():
                archived = comp_dir / f"{target.stem}_v{idx}{target.suffix}"
                idx += 1
            target.replace(archived)
        target.write_text(content, encoding="utf-8")
        written.append(str(target))

    app_json = {
        "expo": {
            "name": app_title,
            "slug": slug,
            "version": "1.0.0",
            "orientation": "portrait",
            "scheme": slug,
            "userInterfaceStyle": "automatic",
            "ios": {
                "supportsTablet": True,
                "bundleIdentifier": bundle_id,
            },
            "android": {
                "package": bundle_id,
                "adaptiveIcon": {
                    "foregroundImage": "./assets/adaptive-icon.png",
                    "backgroundColor": "#0F172A",
                },
            },
            "web": {
                "bundler": "metro",
            },
            "extra": {
                "locale": locale_tag,
                "rtl": rtl,
                "latinDigitsOnly": True,
            },
        }
    }
    _write("app.json", json.dumps(app_json, indent=2, ensure_ascii=False) + "\n")

    package_json = {
        "name": slug,
        "version": "1.0.0",
        "main": "node_modules/expo/AppEntry.js",
        "scripts": {
            "start": "expo start",
            "android": "expo start --android",
            "ios": "expo start --ios",
            "web": "expo start --web",
            "typecheck": "tsc --noEmit",
        },
        "dependencies": {
            "@react-navigation/native": "^7.0.0",
            "@react-navigation/native-stack": "^7.0.0",
            "expo": "~52.0.0",
            "react": "18.3.1",
            "react-native": "0.76.5",
            "react-native-safe-area-context": "4.12.0",
            "react-native-screens": "~4.4.0",
        },
        "devDependencies": {
            "@types/react": "~18.3.12",
            "typescript": "^5.7.2",
        },
        "private": True,
    }
    _write("package.json", json.dumps(package_json, indent=2) + "\n")

    tsconfig = {
        "extends": "expo/tsconfig.base",
        "compilerOptions": {
            "strict": True,
            "baseUrl": ".",
            "paths": {
                "@/*": ["src/*"],
            },
        },
        "include": ["App.tsx", "src/**/*.ts", "src/**/*.tsx"],
    }
    _write("tsconfig.json", json.dumps(tsconfig, indent=2) + "\n")

    _write(
        "src/utils/formatters.ts",
        f"""/**
 * Locale and Latin-digit formatting helpers pinned to {locale_tag}.
 * Latin digits (0-9) only everywhere, including Arabic/RTL views.
 */

export const DEFAULT_LOCALE = "{locale_tag}";
export const DEFAULT_IS_RTL = {"true" if rtl else "false"};

const ARABIC_INDIC_MAP: Record<string, string> = {{
  "\\u0660": "0",
  "\\u0661": "1",
  "\\u0662": "2",
  "\\u0663": "3",
  "\\u0664": "4",
  "\\u0665": "5",
  "\\u0666": "6",
  "\\u0667": "7",
  "\\u0668": "8",
  "\\u0669": "9",
  "\\u06F0": "0",
  "\\u06F1": "1",
  "\\u06F2": "2",
  "\\u06F3": "3",
  "\\u06F4": "4",
  "\\u06F5": "5",
  "\\u06F6": "6",
  "\\u06F7": "7",
  "\\u06F8": "8",
  "\\u06F9": "9",
}};

export function toLatinDigits(input: string): string {{
  return input.replace(/[\\u0660-\\u0669\\u06F0-\\u06F9]/g, (ch) => ARABIC_INDIC_MAP[ch] ?? ch);
}}

export function formatNumberLatin(
  value: number,
  decimalDigits = 0,
  locale: string = DEFAULT_LOCALE,
): string {{
  const formatted = new Intl.NumberFormat(locale, {{
    minimumFractionDigits: decimalDigits,
    maximumFractionDigits: decimalDigits,
  }}).format(value);
  return toLatinDigits(formatted);
}}

export function formatCurrencyKwd(
  amount: number,
  decimalDigits = 3,
  locale: string = DEFAULT_LOCALE,
): string {{
  return `${{formatNumberLatin(amount, decimalDigits, locale)}} KWD`;
}}

export function formatDateLatin(
  date: Date,
  locale: string = DEFAULT_LOCALE,
): string {{
  const formatted = new Intl.DateTimeFormat(locale, {{
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }}).format(date);
  return toLatinDigits(formatted);
}}
""",
    )

    _write(
        "src/screens/HomeScreen.tsx",
        f"""import React from "react";
import {{ StyleSheet, Text, View }} from "react-native";
import type {{ NativeStackScreenProps }} from "@react-navigation/native-stack";
import type {{ RootStackParamList }} from "../navigation/AppNavigator";
import {{ formatCurrencyKwd }} from "../utils/formatters";

type Props = NativeStackScreenProps<RootStackParamList, "Home">;

export function HomeScreen(_props: Props): React.JSX.Element {{
  return (
    <View style={{styles.container}}>
      <Text style={{styles.title}}>{app_title}</Text>
      <Text style={{styles.value}}>{{formatCurrencyKwd(12.5)}}</Text>
    </View>
  );
}}

const styles = StyleSheet.create({{
  container: {{
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#0F172A",
    padding: 24,
  }},
  title: {{
    fontSize: 22,
    fontWeight: "700",
    color: "#F8FAFC",
    marginBottom: 8,
  }},
  value: {{
    fontSize: 16,
    color: "#38BDF8",
  }},
}});
""",
    )

    _write(
        "src/navigation/AppNavigator.tsx",
        f"""import React from "react";
import {{ NavigationContainer }} from "@react-navigation/native";
import {{ createNativeStackNavigator }} from "@react-navigation/native-stack";
import {{ HomeScreen }} from "../screens/HomeScreen";

export type RootStackParamList = {{
  Home: undefined;
}};

const Stack = createNativeStackNavigator<RootStackParamList>();

export function AppNavigator(): React.JSX.Element {{
  return (
    <NavigationContainer>
      <Stack.Navigator
        initialRouteName="Home"
        screenOptions={{{{
          headerStyle: {{ backgroundColor: "#0F172A" }},
          headerTintColor: "#F8FAFC",
        }}}}
      >
        <Stack.Screen
          name="Home"
          component={{HomeScreen}}
          options={{{{ title: "{app_title}" }}}}
        />
      </Stack.Navigator>
    </NavigationContainer>
  );
}}
""",
    )

    _write(
        "App.tsx",
        f"""import React, {{ useEffect }} from "react";
import {{ I18nManager }} from "react-native";
import {{ AppNavigator }} from "./src/navigation/AppNavigator";

export default function App(): React.JSX.Element {{
  useEffect(() => {{
    const shouldRtl = {"true" if rtl else "false"};
    if (I18nManager.isRTL !== shouldRtl) {{
      I18nManager.allowRTL(shouldRtl);
      I18nManager.forceRTL(shouldRtl);
    }}
  }}, []);

  return <AppNavigator />;
}}
""",
    )

    return written


class MobileScaffold(BaseTool):
    name = "mobile_scaffold"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "mobile_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = (
        "Install Flutter on PATH, via Homebrew (macOS), ~/flutter/bin/flutter, or FLUTTER_BIN "
        "(offline template fallback is built in); Expo projects require Node.js only for running."
    )

    capabilities = [
        "flutter_scaffold",
        "expo_scaffold",
        "ios_team_id_injection",
        "ar_kw_latin_digit_formatter",
        "flutter_analyze",
    ]
    supports = {
        "frameworks": ["flutter", "expo"],
        "platforms": ["android", "ios", "web"],
        "locale": DEFAULT_LOCALE_TAG,
        "latin_digits_only": True,
        "offline_fallback": True,
    }
    best_for = [
        "Creating a Flutter (android, ios, web) app with Xcode DEVELOPMENT_TEAM and ar-KW-u-nu-latn formatters",
        "Creating a React Native + Expo TypeScript app with typed navigation and ar-KW-u-nu-latn formatters",
    ]
    not_good_for = [
        "Direct App Store submission from Linux (export Xcode workspace via mobile_package_export for Mac signing)",
    ]

    input_schema = {
        "type": "object",
        "required": ["project_dir"],
        "properties": {
            "project_dir": {
                "type": "string",
                "description": "Target directory where the mobile app project will be scaffolded.",
            },
            "framework": {
                "type": "string",
                "enum": ["flutter", "expo"],
                "default": "flutter",
            },
            "app_name": {
                "type": "string",
                "description": "Display/project name. Defaults to the project_dir folder name.",
            },
            "org": {
                "type": "string",
                "default": "com.monebod",
                "description": "Reverse-domain organization prefix for Flutter/Expo bundle IDs.",
            },
            "bundle_id": {
                "type": "string",
                "description": "Explicit bundle/application ID (overrides org + app_name).",
            },
            "team_id": {
                "type": "string",
                "default": DEFAULT_TEAM_ID,
                "description": "Apple Developer Team ID injected as DEVELOPMENT_TEAM in project.pbxproj.",
            },
            "platforms": {
                "type": "array",
                "items": {"type": "string"},
                "default": DEFAULT_PLATFORMS,
            },
            "locale": {
                "type": "string",
                "default": DEFAULT_LOCALE_TAG,
            },
            "rtl": {
                "type": "boolean",
                "default": True,
            },
            "offline": {
                "type": "boolean",
                "default": False,
                "description": "Skip online pub resolution / use offline template fallback directly.",
            },
            "run_analyze": {
                "type": "boolean",
                "default": True,
                "description": "Run `flutter analyze` after scaffolding Flutter projects.",
            },
            "flutter_bin": {
                "type": "string",
                "description": "Optional override path to the flutter CLI binary.",
            },
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "framework": {"type": "string"},
            "project_dir": {"type": "string"},
            "app_name": {"type": "string"},
            "bundle_id": {"type": "string"},
            "team_id": {"type": "string"},
            "locale_tag": {"type": "string"},
            "formatters_path": {"type": "string"},
            "pbxproj_path": {"type": "string"},
            "analyze_passed": {"type": "boolean"},
            "analyze_output": {"type": "string"},
            "offline_generated": {"type": "boolean"},
            "files_created": {"type": "array", "items": {"type": "string"}},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=250, network_required=False
    )
    side_effects = ["creates mobile project directory and configuration files on disk"]
    user_visible_verification = [
        "Inspect lib/utils/formatters.dart (or src/utils/formatters.ts) and ios/Runner.xcodeproj/project.pbxproj",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        raw_dir = inputs.get("project_dir") or inputs.get("output_dir")
        if not raw_dir:
            return ToolResult(success=False, error="project_dir is required")

        project_dir = Path(str(raw_dir)).expanduser().resolve()
        project_dir.mkdir(parents=True, exist_ok=True)

        framework = str(inputs.get("framework", "flutter")).strip().lower()
        if framework not in ("flutter", "expo"):
            return ToolResult(
                success=False,
                error=f"Unsupported framework {framework!r}; expected 'flutter' or 'expo'.",
            )

        app_title = str(inputs.get("app_name") or project_dir.name).strip() or "Monebod App"
        org = str(inputs.get("org") or "com.monebod").strip().rstrip(".")
        locale_tag = str(inputs.get("locale") or DEFAULT_LOCALE_TAG).strip()
        rtl = bool(inputs.get("rtl", True))
        team_id = str(inputs.get("team_id") or DEFAULT_TEAM_ID).strip()

        if framework == "expo":
            slug = sanitize_slug(app_title)
            bundle_id = str(inputs.get("bundle_id") or f"{org}.{slug.replace('-', '')}")
            files_created = _scaffold_expo(
                project_dir=project_dir,
                slug=slug,
                app_title=app_title,
                bundle_id=bundle_id,
                locale_tag=locale_tag,
                rtl=rtl,
            )
            return ToolResult(
                success=True,
                data={
                    "framework": "expo",
                    "project_dir": str(project_dir),
                    "app_name": app_title,
                    "slug": slug,
                    "bundle_id": bundle_id,
                    "locale_tag": locale_tag,
                    "app_json_path": str(project_dir / "app.json"),
                    "formatters_path": str(project_dir / "src" / "utils" / "formatters.ts"),
                    "navigator_path": str(project_dir / "src" / "navigation" / "AppNavigator.tsx"),
                    "files_created": files_created,
                },
                artifacts=files_created,
                duration_seconds=round(time.monotonic() - started, 3),
            )

        # ---- Flutter scaffold ----
        package_name = sanitize_dart_package_name(app_title)
        bundle_id = str(inputs.get("bundle_id") or f"{org}.{package_name}")
        platforms = [str(p).strip().lower() for p in (inputs.get("platforms") or DEFAULT_PLATFORMS)]
        offline_mode = bool(inputs.get("offline", False))
        run_analyze = bool(inputs.get("run_analyze", True))

        flutter_path = find_flutter_bin(inputs.get("flutter_bin"))
        flutter_env = build_flutter_env(flutter_path)

        files_created: list[str] = []
        offline_generated = False
        flutter_create_output = ""

        if flutter_path is not None and not offline_mode:
            cmd = [
                str(flutter_path),
                "create",
                f"--platforms={','.join(platforms)}",
                "--org",
                org,
                "--project-name",
                package_name,
                str(project_dir),
            ]
            proc = run_tool_subprocess(cmd, env=flutter_env, timeout=240)
            flutter_create_output = (proc.stdout or "") + (proc.stderr or "")
            if proc.returncode != 0:
                # Retry once with --offline in case pub.dev is unreachable.
                offline_proc = run_tool_subprocess(
                    cmd + ["--offline"], env=flutter_env, timeout=180
                )
                flutter_create_output += "\n" + (offline_proc.stdout or "") + (offline_proc.stderr or "")
                if offline_proc.returncode != 0:
                    offline_generated = True
        else:
            offline_generated = True

        if offline_generated or not (project_dir / "pubspec.yaml").is_file():
            offline_generated = True
            files_created.extend(
                _write_offline_flutter_skeleton(
                    project_dir=project_dir,
                    package_name=package_name,
                    app_title=app_title,
                    bundle_id=bundle_id,
                    team_id=team_id,
                    platforms=platforms,
                )
            )

        # Write localized ar-KW-u-nu-latn Latin-digit formatter helper.
        formatters_path = project_dir / "lib" / "utils" / "formatters.dart"
        formatters_path.parent.mkdir(parents=True, exist_ok=True)
        formatters_path.write_text(_render_dart_formatters(locale_tag), encoding="utf-8")
        if str(formatters_path) not in files_created:
            files_created.append(str(formatters_path))

        # Inject DEVELOPMENT_TEAM into ios/Runner.xcodeproj/project.pbxproj.
        pbxproj_path = project_dir / "ios" / "Runner.xcodeproj" / "project.pbxproj"
        team_injected = False
        if pbxproj_path.is_file():
            team_injected = inject_development_team(pbxproj_path, team_id)
            if str(pbxproj_path) not in files_created:
                files_created.append(str(pbxproj_path))

        analyze_passed = False
        analyze_output = ""
        if run_analyze and flutter_path is not None and not offline_generated:
            analyze_proc = run_tool_subprocess(
                [str(flutter_path), "analyze"],
                cwd=project_dir,
                env=flutter_env,
                timeout=180,
            )
            analyze_output = ((analyze_proc.stdout or "") + "\n" + (analyze_proc.stderr or "")).strip()
            analyze_passed = analyze_proc.returncode == 0
        elif run_analyze and flutter_path is not None and (project_dir / ".dart_tool").exists():
            analyze_proc = run_tool_subprocess(
                [str(flutter_path), "analyze"],
                cwd=project_dir,
                env=flutter_env,
                timeout=180,
            )
            analyze_output = ((analyze_proc.stdout or "") + "\n" + (analyze_proc.stderr or "")).strip()
            analyze_passed = analyze_proc.returncode == 0

        return ToolResult(
            success=True if (not run_analyze or offline_generated or analyze_passed) else False,
            error=(
                None
                if (not run_analyze or offline_generated or analyze_passed)
                else f"flutter analyze failed: {analyze_output}"
            ),
            data={
                "framework": "flutter",
                "project_dir": str(project_dir),
                "app_name": app_title,
                "package_name": package_name,
                "bundle_id": bundle_id,
                "platforms": platforms,
                "team_id": team_id,
                "team_injected": team_injected,
                "locale_tag": locale_tag,
                "formatters_path": str(formatters_path),
                "pbxproj_path": str(pbxproj_path),
                "analyze_passed": analyze_passed,
                "analyze_output": analyze_output,
                "offline_generated": offline_generated,
                "flutter_create_output": flutter_create_output.strip(),
                "files_created": files_created,
            },
            artifacts=files_created,
            duration_seconds=round(time.monotonic() - started, 3),
        )
