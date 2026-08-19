# Build systems, formats, and validation

Use this reference for CMake, Projucer, module/link errors, cross-platform
configuration, plug-in formats, CI, and validation.

## Establish the source of truth

Inspect before editing:

- `CMakeLists.txt`, `CMakePresets.json`, toolchain files, lockfiles, and CI;
- `.jucer`, `JuceLibraryCode/`, and `Builds/` for Projucer projects;
- the JUCE submodule revision, `FetchContent` tag, installed package version, or
  vendored `JUCE_MAJOR_VERSION` macros;
- `juce_add_plugin`/`juce_add_gui_app` targets, `FORMATS`, compile definitions,
  linked modules, binary-data targets, and platform conditions.

If CMake is authoritative, edit CMake and regenerate. If `.jucer` is
authoritative, edit project settings through the established workflow and
resave; direct generated-project edits will be lost. In an intentionally mixed
project, identify which layer owns each field.

Do not introduce `JuceHeader.h` when the project uses direct module includes, or
remove it as drive-by modernization. Do not raise the C++ or CMake minimum, add a
JUCE module, change plug-in formats, enable copy-after-build, or alter signing
unless the task needs it.

## Respect the pinned JUCE version

JUCE APIs and module boundaries change across releases. Search local headers and
the pinned checkout's `BREAKING_CHANGES.md`, `CHANGE_LIST.md`, examples, and
`docs/CMake API.md` before using a remembered symbol. For example, current JUCE
9 source has additional headless audio-processor modules; that is not evidence
that a JUCE 7/8 project should use them.

Prefer version-neutral code that already appears in the project. When a version
conditional is unavoidable, isolate it and test both supported sides.

## Build the right targets

For CMake projects:

1. Reuse a checked-in preset or documented configure command.
2. Build the main app or plug-in shared-code target for fast compile feedback.
3. Build each affected format target explicitly; compiling Standalone does not
   prove VST3/AU/AAX/LV2 wrappers link or package.
4. Use the same configuration and architecture as CI/release when the bug is
   configuration-specific.

For Projucer projects, regenerate only through the repository's supported
Projucer version/workflow, then build the generated target. Do not normalize the
entire generated project in a focused fix.

Expect format/platform prerequisites: AU/AUv3 are Apple-specific, AAX requires
its SDK and packaging rules, signing/notarization may be release-only, and hosts
may scan a copied artifact rather than the build-tree artifact. Report which
artifact was actually loaded.

## Diagnose by layer

Keep failures in their layer:

- Configure failure: JUCE discovery, generator, SDK/toolchain, deployment target,
  cache, or CMake API mismatch.
- Compile failure: missing module include/link, config macro visibility, C++
  standard, or pinned-version API mismatch.
- Link/package failure: format target, entry point, binary data, SDK, architecture,
  bundle metadata, or signing.
- Scan/validation failure: duplicated IDs, invalid bus/parameter declarations,
  state/lifecycle behavior, crash, timeout, or wrong installed artifact.
- Host-only failure: first reproduce with the exact format/build and compare a
  minimal second host or validator before adding a host workaround.
- Audio glitch: follow [realtime.md](realtime.md), then measure callback timing
  and allocations.

Delete stale build caches only with user approval when they contain material or
when the target is ambiguous. Prefer a new build directory for clean diagnosis.

## Validation ladder

Use the narrowest sufficient ladder and record exact commands:

1. Existing formatter/linter/static analysis.
2. Focused compile and unit tests.
3. Headless processor/DSP/state tests.
4. All affected plug-in format targets.
5. Existing pluginval command at the repository's strictness and repeat count.
6. Host smoke test with the exact built artifact.
7. Release architecture, signing, packaging, and install checks when in scope.

Useful test dimensions include sample rates, zero/one/odd/large and changing
block sizes, supported channel layouts, float/double paths if advertised,
prepare/release/reset cycles, editor create/destroy, state round-trip, old state,
automation extremes, bypass, latency/tail, MIDI boundary timestamps, and offline
rendering.

Sanitizers and thread checkers are valuable non-real-time diagnostics, but their
timing is not evidence of real-time performance. Conversely, a pluginval pass is
not proof that the DSP sounds correct.
