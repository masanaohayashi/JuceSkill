#!/usr/bin/env python3
"""Best-effort, read-only inventory of a JUCE project."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Iterable


EXCLUDED_DIRS = {
    ".git",
    ".svn",
    ".hg",
    ".cache",
    ".idea",
    ".vscode",
    "node_modules",
    "DerivedData",
    "cmake-build-debug",
    "cmake-build-release",
}
BUILD_DIR_PATTERN = re.compile(r"^(?:build|out)(?:[-_].*)?$", re.IGNORECASE)


def read_text(file_path: Path, limit: int = 2_000_000) -> str:
    try:
        if file_path.stat().st_size > limit:
            return ""
        return file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def relative(file_path: Path, root: Path) -> str:
    try:
        return file_path.relative_to(root).as_posix()
    except ValueError:
        return file_path.as_posix()


def walk_files(root: Path) -> Iterable[Path]:
    for current, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = sorted(
            name
            for name in directories
            if name not in EXCLUDED_DIRS and not BUILD_DIR_PATTERN.match(name)
        )
        current_path = Path(current)
        for filename in sorted(filenames):
            yield current_path / filename


def extract_calls(text: str, function: str) -> list[str]:
    """Extract balanced CMake calls, ignoring comments and quoted parens."""
    calls: list[str] = []
    matcher = re.compile(rf"\b{re.escape(function)}\s*\(", re.IGNORECASE)
    for match in matcher.finditer(text):
        index = match.end()
        depth = 1
        quote = ""
        escaped = False
        comment = False
        while index < len(text) and depth:
            char = text[index]
            if comment:
                if char == "\n":
                    comment = False
            elif quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = ""
            elif char in {'"', "'"}:
                quote = char
            elif char == "#":
                comment = True
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            index += 1
        if depth == 0:
            calls.append(text[match.start() : index])
    return calls


def first_argument(call: str) -> str | None:
    match = re.search(r"\(\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s\)]+))", call)
    if not match:
        return None
    return next((value for value in match.groups() if value), None)


def strip_cmake_comments(fragment: str) -> str:
    output: list[str] = []
    quote = ""
    escaped = False
    comment = False
    for char in fragment:
        if comment:
            if char == "\n":
                comment = False
                output.append(char)
        elif quote:
            output.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
        elif char in {'"', "'"}:
            quote = char
            output.append(char)
        elif char == "#":
            comment = True
        else:
            output.append(char)
    return "".join(output)


def cmake_tokens(fragment: str) -> list[str]:
    return re.findall(
        r'"([^"\\]*(?:\\.[^"\\]*)*)"|([^\s()#]+)',
        strip_cmake_comments(fragment),
    )


def flattened_tokens(fragment: str) -> list[str]:
    return [quoted or bare for quoted, bare in cmake_tokens(fragment)]


def values_after_keyword(call: str, keyword: str, stop_words: set[str]) -> list[str]:
    tokens = flattened_tokens(call)
    upper = [token.upper() for token in tokens]
    try:
        index = upper.index(keyword.upper()) + 1
    except ValueError:
        return []
    values: list[str] = []
    for token in tokens[index:]:
        if token.upper() in stop_words:
            break
        if not token.startswith("#"):
            values.append(token)
    return values


def discover_juce_version(texts: dict[Path, str]) -> list[str]:
    versions: set[str] = set()
    version_macro = re.compile(
        r"#\s*define\s+JUCE_(MAJOR_VERSION|MINOR_VERSION|BUILDNUMBER)\s+(\d+)"
    )
    macro_parts: dict[str, str] = {}
    for file_path, text in texts.items():
        for name, value in version_macro.findall(text):
            macro_parts[name] = value
        if file_path.name == "CMakeLists.txt":
            for call in extract_calls(text, "find_package"):
                tokens = flattened_tokens(call)
                if tokens and tokens[0].upper() == "FIND_PACKAGE" and len(tokens) > 2:
                    if tokens[1].upper() == "JUCE" and re.fullmatch(r"\d+(?:\.\d+){0,2}", tokens[2]):
                        versions.add(f"find_package: {tokens[2]}")
            if re.search(r"\bJUCE\b", text, re.IGNORECASE):
                for tag in re.findall(r"\bGIT_TAG\s+([^\s\)#]+)", text, re.IGNORECASE):
                    versions.add(f"FetchContent GIT_TAG: {tag.strip(chr(34) + chr(39))}")
    if {"MAJOR_VERSION", "MINOR_VERSION", "BUILDNUMBER"} <= macro_parts.keys():
        versions.add(
            "local headers: "
            + ".".join(
                macro_parts[key]
                for key in ("MAJOR_VERSION", "MINOR_VERSION", "BUILDNUMBER")
            )
        )
    return sorted(versions)


def inspect(root: Path) -> dict[str, object]:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"not a directory: {root}")

    all_files = list(walk_files(root))
    vendored_juce_roots: set[Path] = set()
    for item in all_files:
        if item.name != "juce_StandardHeader.h":
            continue
        parts = item.parts
        for index in range(len(parts) - 2):
            if parts[index : index + 3] == ("modules", "juce_core", "system"):
                candidate = Path(*parts[:index])
                if candidate != root:
                    vendored_juce_roots.add(candidate)
                break

    def belongs_to_vendored_juce(file_path: Path) -> bool:
        return any(base == file_path or base in file_path.parents for base in vendored_juce_roots)

    cmake_files = [
        item
        for item in all_files
        if item.name == "CMakeLists.txt" and not belongs_to_vendored_juce(item)
    ]
    jucer_files = [
        item
        for item in all_files
        if item.suffix.lower() == ".jucer" and not belongs_to_vendored_juce(item)
    ]
    preset_files = [
        item
        for item in all_files
        if item.name in {"CMakePresets.json", "CMakeUserPresets.json"}
    ]
    workflow_files = [
        item
        for item in all_files
        if ".github/workflows/" in f"/{relative(item, root)}"
        and item.suffix.lower() in {".yml", ".yaml"}
        and not belongs_to_vendored_juce(item)
    ]

    interesting = set(cmake_files + jucer_files)
    interesting.update(
        item
        for item in all_files
        if item.name
        in {
            "juce_StandardHeader.h",
            ".gitmodules",
            "BREAKING_CHANGES.md",
            "CHANGE_LIST.md",
        }
    )
    texts = {item: read_text(item) for item in interesting}

    targets: list[dict[str, str]] = []
    modules: set[str] = set()
    formats: set[str] = set()
    projects: set[str] = set()
    has_find_package = False
    has_add_subdirectory = False
    has_fetch_content = False
    has_ctest = False

    plugin_stop_words = {
        "VERSION", "BUILD_VERSION", "PRODUCT_NAME", "COMPANY_NAME", "BUNDLE_ID",
        "PLUGIN_MANUFACTURER_CODE", "PLUGIN_CODE", "DESCRIPTION", "COPYRIGHT",
        "FORMATS", "VST2_CATEGORY", "VST3_CATEGORIES", "AU_MAIN_TYPE",
        "AU_EXPORT_PREFIX", "AAX_CATEGORY", "PLUGINHOST_AU", "IS_SYNTH",
        "NEEDS_MIDI_INPUT", "NEEDS_MIDI_OUTPUT", "IS_MIDI_EFFECT",
        "EDITOR_WANTS_KEYBOARD_FOCUS", "COPY_PLUGIN_AFTER_BUILD",
        "NEEDS_CURL", "NEEDS_WEB_BROWSER", "MICROPHONE_PERMISSION_ENABLED",
        "MICROPHONE_PERMISSION_TEXT", "HARDENED_RUNTIME_ENABLED",
    }

    for file_path in cmake_files:
        text = texts.get(file_path, "")
        modules.update(re.findall(r"\bjuce::([A-Za-z0-9_]+)", text))
        has_find_package |= bool(re.search(r"\bfind_package\s*\(\s*JUCE\b", text, re.I))
        has_add_subdirectory |= bool(re.search(r"\badd_subdirectory\s*\([^\n)]*JUCE", text, re.I))
        has_fetch_content |= bool(re.search(r"\bFetchContent", text) and re.search(r"\bJUCE\b", text, re.I))
        has_ctest |= bool(re.search(r"\b(?:enable_testing|add_test)\s*\(", text, re.I))
        for call in extract_calls(text, "project"):
            name = first_argument(call)
            if name:
                projects.add(name)
        for function, kind in (
            ("juce_add_plugin", "plugin"),
            ("juce_add_gui_app", "gui_app"),
            ("juce_add_console_app", "console_app"),
            ("juce_add_module", "module"),
        ):
            for call in extract_calls(text, function):
                name = first_argument(call)
                if name:
                    targets.append(
                        {"name": name, "kind": kind, "file": relative(file_path, root)}
                    )
                if kind == "plugin":
                    formats.update(values_after_keyword(call, "FORMATS", plugin_stop_words))

    jucer_metadata: list[dict[str, str]] = []
    for file_path in jucer_files:
        text = texts.get(file_path, "")
        root_tag = re.search(r"<JUCERPROJECT\b([^>]*)>", text, re.I | re.S)
        attrs = root_tag.group(1) if root_tag else ""

        def attr(name: str) -> str:
            found = re.search(rf'\b{re.escape(name)}="([^"]*)"', attrs, re.I)
            return found.group(1) if found else ""

        modules.update(re.findall(r'<MODULE\s+[^>]*\bid="([^"]+)"', text, re.I))
        formats.update(
            item.removeprefix("build")
            for item in attr("pluginFormats").split(",")
            if item.startswith("build")
        )
        jucer_metadata.append(
            {
                "file": relative(file_path, root),
                "name": attr("name"),
                "project_type": attr("projectType"),
                "jucer_version": attr("jucerVersion"),
            }
        )

    has_generated_dirs = any(
        item.is_dir() for item in (root / "Builds", root / "JuceLibraryCode")
    )
    build_system = (
        "mixed"
        if cmake_files and jucer_files
        else "cmake"
        if cmake_files
        else "projucer"
        if jucer_files
        else "unknown"
    )

    test_markers = {
        "CTest": has_ctest,
        "Catch2": any("Catch2" in text for text in texts.values()),
        "GoogleTest": any(re.search(r"\b(?:GTest|gtest)\b", text) for text in texts.values()),
        "JUCE UnitTest": any("juce::UnitTest" in text or "JUCE_UNIT_TESTS" in text for text in texts.values()),
    }
    warnings: list[str] = []
    if build_system == "mixed":
        warnings.append("CMake and .jucer files coexist; determine the source of truth before editing generated files.")
    if has_generated_dirs:
        warnings.append("Generated JUCE directories are present; confirm whether Projucer owns them.")
    versions = discover_juce_version(texts)
    if not versions:
        warnings.append("No pinned JUCE version was detected; inspect the dependency checkout/package configuration.")
    if any(target["kind"] == "plugin" for target in targets) and not formats:
        warnings.append("A plug-in target was found but FORMATS was not statically detectable.")

    return {
        "root": str(root),
        "build_system": build_system,
        "projects": sorted(projects),
        "cmake_files": [relative(item, root) for item in cmake_files],
        "presets": [relative(item, root) for item in preset_files],
        "jucer_projects": jucer_metadata,
        "juce_dependency": {
            "find_package": has_find_package,
            "add_subdirectory": has_add_subdirectory,
            "fetch_content": has_fetch_content,
            "vendored_source": bool(vendored_juce_roots),
            "versions": versions,
        },
        "targets": targets,
        "plugin_formats": sorted(formats),
        "juce_modules": sorted(modules),
        "tests": sorted(name for name, present in test_markers.items() if present),
        "ci_workflows": [relative(item, root) for item in workflow_files],
        "generated_directories_present": has_generated_dirs,
        "warnings": warnings,
    }


def print_human(report: dict[str, object]) -> None:
    print(f"root: {report['root']}")
    print(f"build system: {report['build_system']}")
    for key in ("projects", "presets", "plugin_formats", "juce_modules", "tests", "ci_workflows"):
        values = report[key]
        print(f"{key.replace('_', ' ')}: {', '.join(values) if values else '-'}")
    dependency = report["juce_dependency"]
    assert isinstance(dependency, dict)
    methods = [
        name
        for name in (
            "find_package",
            "add_subdirectory",
            "fetch_content",
            "vendored_source",
        )
        if dependency[name]
    ]
    print(f"JUCE dependency: {', '.join(methods) if methods else 'not detected'}")
    versions = dependency["versions"]
    print(f"JUCE version clues: {', '.join(versions) if versions else '-'}")
    targets = report["targets"]
    if targets:
        print("targets:")
        for target in targets:
            print(f"  - {target['name']} ({target['kind']}, {target['file']})")
    else:
        print("targets: -")
    jucer_projects = report["jucer_projects"]
    if jucer_projects:
        print("Projucer projects:")
        for project in jucer_projects:
            details = ", ".join(
                f"{key}={value}" for key, value in project.items() if key != "file" and value
            )
            print(f"  - {project['file']}{': ' + details if details else ''}")
    for warning in report["warnings"]:
        print(f"warning: {warning}")


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="inspect-juce-project-") as temp_dir:
        root = Path(temp_dir)
        (root / "CMakeLists.txt").write_text(
            """
            cmake_minimum_required(VERSION 3.22)
            project(TestPlugin VERSION 1.2.3)
            find_package(JUCE 9.0 CONFIG REQUIRED)
            juce_add_plugin(TestTarget
                PLUGIN_MANUFACTURER_CODE Test
                FORMATS VST3 AU Standalone # The formats to build
                PRODUCT_NAME \"Test Plug-in\")
            target_link_libraries(TestTarget PRIVATE juce::juce_audio_utils)
            enable_testing()
            """,
            encoding="utf-8",
        )
        report = inspect(root)
        assert report["build_system"] == "cmake"
        assert report["projects"] == ["TestPlugin"]
        assert report["plugin_formats"] == ["AU", "Standalone", "VST3"]
        assert report["juce_modules"] == ["juce_audio_utils"]
        assert report["tests"] == ["CTest"]
        dependency = report["juce_dependency"]
        assert isinstance(dependency, dict)
        assert dependency["versions"] == ["find_package: 9.0"]
        assert report["targets"] == [
            {"name": "TestTarget", "kind": "plugin", "file": "CMakeLists.txt"}
        ]

    with tempfile.TemporaryDirectory(prefix="inspect-juce-jucer-") as temp_dir:
        root = Path(temp_dir)
        (root / "Demo.jucer").write_text(
            """<?xml version="1.0" encoding="UTF-8"?>
            <JUCERPROJECT name="Demo" projectType="audioplug"
              pluginFormats="buildAUv3,buildStandalone,buildVST3">
              <MODULES><MODULE id="juce_audio_utils"/></MODULES>
            </JUCERPROJECT>
            """,
            encoding="utf-8",
        )
        report = inspect(root)
        assert report["build_system"] == "projucer"
        assert report["plugin_formats"] == ["AUv3", "Standalone", "VST3"]
        assert report["juce_modules"] == ["juce_audio_utils"]
    print("self-test: ok")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root", nargs="?", default=".")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument("--self-test", action="store_true", help="run built-in smoke tests")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0

    try:
        report = inspect(Path(args.project_root))
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        print_human(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
