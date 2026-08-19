# State, parameters, and editor bindings

Use this reference for APVTS, automation, presets, serialization, editor
attachments, and migrations.

## Parameter contract

Treat a published parameter as part of the plug-in ABI:

- Keep its ID stable. Display names may change; IDs should not change without an
  explicit migration and format-specific compatibility plan.
- Preserve the intended range, skew, interval, default, units, text conversion,
  automatable/meta/discrete/category flags, and version hint.
- Construct the full parameter layout before exposing the processor to the host.
  Do not dynamically reorder or conditionally remove published parameters.
- In DSP, read real-time values through the project's established atomic path,
  commonly APVTS `getRawParameterValue()`. Convert normalized/plain values using
  the parameter/range API rather than duplicating formulas.
- Smooth values that cause discontinuities. Do not smooth switches or values
  whose semantics require sample-accurate steps unless the design says so.

When changing a parameter programmatically, use the host-notifying parameter API
and begin/end gestures when it represents a user gesture. Prefer JUCE attachments
for ordinary controls so UI, automation, and parameter state do not diverge.

## Attachment and editor lifetime

The editor is a temporary view:

- The processor must run, restore state, and render without an editor.
- Do not make controls the source of DSP truth or store an unguarded editor
  pointer in the processor.
- Destroy attachments/listeners before the controls and parameters they refer to.
  Because C++ members are destroyed in reverse declaration order, declare
  controls before their attachments when both are members.
- Remove manually registered listeners in every lifetime path.
- Perform component mutation on the message thread. Parameter callbacks should
  capture a value/flag and defer UI work.

Avoid polling the processor for everything at paint rate. Poll cheap meter
snapshots; use attachments or coalesced updates for semantic state.

## Serialized state

State loading is an external-input boundary. Validate type, size, tree/tag,
version, ranges, and required fields before replacing live state. Reject or
default corrupted data without leaving a half-applied processor.

For APVTS-based state:

- `copyState()` and `replaceState()` use locks and are not real-time-safe.
- Serialize a coherent copy, not the mutable tree while another thread changes
  it.
- Include all host-visible parameters, including a custom bypass parameter.
- Store a schema version for non-trivial custom state and migrate older schemas
  in one explicit place.
- Round-trip unknown-but-supported fields when forward/backward compatibility is
  a product requirement.

Never rename a ValueTree type or property used in released sessions casually.
Keep migrations deterministic, idempotent, and independent of the editor.

## Focused checks

Add the smallest checks that match the change:

1. Current state save -> reset processor -> restore -> compare meaningful state.
2. Oldest supported fixture -> migrate -> save -> reload.
3. Invalid/truncated/wrong-root data -> safe rejection or documented defaults.
4. Parameter min/default/max and text round-trips.
5. Attachment destruction and editor recreate with processing continuing.
6. Rapid automation while rendering; verify finite output and no race report.

Do not compare serialized byte order unless byte-for-byte stability is actually
the contract. Prefer semantic tree/parameter comparisons.
