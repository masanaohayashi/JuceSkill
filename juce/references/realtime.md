# Real-time audio and thread boundaries

Use this reference for `processBlock`, DSP setup, audio/UI communication,
background workers, glitches, and races.

## Audio callback contract

Assume the host may provide:

- blocks whose size changes on every callback, including zero and sizes larger
  than the `prepareToPlay` hint;
- channel counts and bus layouts that differ from the common stereo case;
- output-only channels containing garbage until explicitly written or cleared;
- missing playhead information and MIDI events timestamped relative to the
  current block;
- repeated prepare/release cycles, precision changes, offline rendering, and
  processing with no editor alive.

Never retain callback buffer pointers, MIDI iterators, or the playhead pointer
beyond the callback. Use `getBusBuffer` for multi-bus processors. Handle input
and output aliasing deliberately.

## Keep the callback bounded

Do not perform these operations on the real-time path:

- heap allocation or deallocation, container growth, reference-counted final
  release, or lazy initialization;
- mutex/RW-lock acquisition, condition-variable waits, blocking atomics, thread
  joins, or sleep;
- filesystem, network, console/log output, process launch, plug-in scanning, or
  OS/UI calls;
- `AudioProcessorValueTreeState::copyState()` or `replaceState()`;
- arbitrary listener/broadcaster callbacks whose thread behavior is not proven.

Do not assume `AsyncUpdater::triggerAsyncUpdate()` is hard-real-time-safe: JUCE
documents that posting the system message may block. Prefer an atomic dirty flag
polled by a message-thread timer, or a preallocated single-producer/single-
consumer queue when every event matters. Use `AbstractFifo` only with one writer
and one reader and store payloads in preallocated memory.

## Prepare, then process

In `prepareToPlay` or an equivalent non-real-time setup path:

- validate the sample rate and expected block size;
- resize scratch buffers, prepare `juce::dsp` processors, reset histories, and
  configure smoothers;
- account for the active processing precision when double processing is
  supported;
- record enough capacity to detect an unexpected larger block without growing
  storage in the callback.

If a host exceeds prepared capacity, use a design that already supports
chunking/views, a bounded safe fallback, or explicit silence rather than an
audio-thread resize. Pick the behavior appropriate to the product and test it.

In `processBlock`:

- accept zero and variable sample counts;
- clear unused output channels before they escape;
- keep loops bounded by actual buffer/channel sizes;
- use `juce::ScopedNoDenormals` or an established project equivalent where
  denormals can occur;
- smooth audible parameter discontinuities with `SmoothedValue` or an existing
  processor ramp. Remember that multiplicative smoothing cannot reach zero;
- keep bypass and reported latency behavior coherent.

## Cross-thread data patterns

Choose by semantics, not convenience:

| Need | Pattern |
|---|---|
| Latest scalar parameter value | Lock-free scalar atomic, commonly APVTS `getRawParameterValue()` |
| Latest UI meter value | Atomic snapshot; UI polls and may drop intermediate values |
| Every ordered event | Preallocated SPSC queue; define overflow behavior |
| Large immutable configuration | Build off-thread, publish a proven safe snapshot, reclaim off audio thread |
| Destructive reconfiguration | Stop/suspend processing or use a prepared handoff protocol |

Verify that atomics used on the callback are lock-free on supported targets.
Memory ordering should encode the real publication relationship; do not sprinkle
`seq_cst` as a substitute for an ownership design.

Parameter-listener callbacks may arrive on an audio or host thread. Store a
value/flag and defer UI or heavyweight work. Message-thread callbacks must not
reach into processor data that the audio thread mutates without a defined
handoff.

## DSP checks

Keep a deterministic, headless check close to new non-trivial DSP. Cover the
failure mode, not every method:

- impulse response for routing/latency/filter changes;
- silence and finite-output checks for NaN/Inf/denormal-sensitive paths;
- block-boundary equivalence using different block partitions;
- parameter extremes and rapid automation;
- reset/prepare cycles and sample-rate changes;
- supported mono/stereo/surround bus layouts as applicable.

Measure real-time behavior with a profiler or callback timing harness. A code
review can identify obvious violations but cannot prove glitch-free execution.
