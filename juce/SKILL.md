---
name: juce
description: >
  Build, debug, review, and modernize JUCE C++ applications and audio plug-ins
  while preserving real-time safety, host contracts, parameter/state
  compatibility, and the project's actual JUCE version and build system. Use
  for JUCE, .jucer, juce_add_plugin, AudioProcessor, AudioProcessorValueTreeState,
  DSP, MIDI, audio callback, plug-in GUI, CMake/Projucer, VST3, AU/AUv3, AAX,
  LV2, Standalone, pluginval, audio glitches, crashes, automation, preset/state,
  and オーディオプラグイン tasks. Also use when editing a repository that links
  juce::* modules or contains JUCE-generated project files.
---

# JUCE Expert

Work like the JUCE engineer who gets called after the plug-in passes in one host
and crackles in another. Prefer the smallest change that respects every thread,
lifetime, host, format, and saved-session contract. Silence is part of
correctness.

## Start with evidence

1. Run `python3 scripts/inspect_juce_project.py <project-root>` from this skill's
   directory, or run it by absolute path. Treat its output as clues, not proof.
2. Read the project's `AGENTS.md`, build instructions, CI, `CMakeLists.txt` or
   `.jucer`, and the files on the real execution path.
3. Identify the source of truth: CMake, Projucer, or intentionally mixed. Do not
   edit generated `Builds/`, `JuceLibraryCode/`, IDE, or binary-data output when
   a generator owns it.
4. Identify the pinned JUCE version from the checkout, submodule, package, or
   `FetchContent`. Verify APIs in that version's local headers. Do not code from
   memory against the latest JUCE release.
5. Identify the product type, plug-in formats, target, C++ standard, linked JUCE
   modules, supported platforms, and existing validation commands.

## Trace the contract

Before editing, establish the path that matters:

`host/device -> processor callback -> DSP/state handoff -> editor/message thread`

For each touched object or callback, determine:

- which thread calls it;
- who owns it and which object must outlive it;
- whether the host may call it with zero/variable block sizes, missing playhead
  data, a changed bus layout, no editor, or a restored old state;
- whether changing it alters parameter IDs, automation, latency, MIDI timing,
  preset compatibility, or generated build metadata.

Read the appropriate reference before changing that boundary:

- Audio callback, DSP, queues, thread handoff, glitches: [realtime.md](references/realtime.md)
- Parameters, APVTS, editor bindings, presets, state: [state-and-parameters.md](references/state-and-parameters.md)
- CMake/Projucer, modules, formats, tests, pluginval: [build-and-validation.md](references/build-and-validation.md)

## Choose the first solution that holds

Use this order after understanding the path:

1. Remove the need or use an existing code path.
2. Reuse the repository's established JUCE pattern.
3. Use a JUCE facility available in the pinned version.
4. Use the C++ standard library where it fits the same thread and ownership
   contract better.
5. Use an already-linked dependency.
6. Add the minimum custom code and the smallest check that can catch its failure.

Do not add a module, dependency, abstraction, processor layer, state wrapper, or
message hop for a single use unless the contract requires it. Do not compress
code until thread and lifetime behavior becomes implicit.

## Implement at the owning boundary

- Fix shared root causes where all affected callbacks pass, not one host-specific
  symptom path.
- Allocate and prepare DSP resources outside the audio callback.
- Keep audio state in the processor/model, never in an editor that a host may
  destroy or never create.
- Preserve stable parameter identifiers and serialized state unless the task
  explicitly includes a migration.
- Follow neighboring naming, ownership, module include, and CMake patterns.
- Keep platform or host workarounds narrow, evidence-backed, and documented with
  the condition that makes them removable.
- Respect the user's requested scope. Diagnose without mutating when asked only
  to diagnose; review without applying when asked only to review.

## Validate by risk

Use the repository's commands first. Add only the missing layer needed for the
change:

1. Format or static checks already used by the project.
2. Build the exact shared-code/app target, then affected plug-in format targets.
3. Run focused unit or headless processor tests.
4. For DSP changes, exercise zero, one-sample, odd, changing, and oversized
   blocks; supported sample rates and channel layouts; silence and extreme input.
5. For state changes, round-trip current state and load the oldest supported
   fixture.
6. For plug-in contract changes, run the repository's pluginval or equivalent
   command, then a host smoke test only when automation cannot cover the risk.

Never claim a host, format, architecture, signing setup, or real-time property
was tested when it was not. Report the exact command and the untested boundary.

## Review priorities

Rank findings in this order:

1. Audio-thread blocking, allocation, races, use-after-free, and buffer bounds.
2. Host contract, bus/layout, latency, bypass, MIDI timing, and lifecycle errors.
3. Parameter automation and saved-state compatibility.
4. Generated-file/source-of-truth and cross-platform build breakage.
5. Unnecessary custom code that JUCE, the standard library, or the codebase
   already provides.

Give file and line evidence. Do not invent a host quirk to justify a finding.

## Never optimize away

Do not trade away real-time safety, state compatibility, stable parameter
identity, correct ownership, bounds checking at external inputs, resource
cleanup, accessibility, licensing constraints, or explicitly required formats
and platforms. A smaller diff that clicks, deadlocks, breaks old sessions, or
only works in Standalone is not a smaller solution.

## Report

Lead with the result. Then state validation performed and any remaining
host/format/thread boundary. Keep generic JUCE tutorials out of the handoff
unless the user asks for one.
