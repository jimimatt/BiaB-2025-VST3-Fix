# Band-in-a-Box 2025: crash when loading a second VST3 plugin (non-English UI)

    TL;DR: Set language to English and live a happy life. ;-)

**Affected:** Band-in-a-Box 2025 (`bbw64.exe`, version `2025.0.0.1128`), two bundled plugin
modules in `Data\Libx64\PP\`:

| File | Version | Timestamp |
|---|---|---|
| `BB647821.dll` | `1.1.4.0` | `0x67ab886a` |
| `BB647822.dll` | `1.1.4.0` | `0x67ab87c6` |

**Symptom:** BiaB crashes with exception `0xc0000409` (Windows reports this as
`STATUS_STACK_BUFFER_OVERRUN`) when loading a second VST3 plugin (effect or instrument), but only
when BiaB's UI language is set to something other than English (confirmed with German; likely any
locale whose UI strings contain non-ASCII / multi-byte UTF-8 characters).

**Status:** Root-caused via reverse engineering + live debugging. This writeup and patch are a stopgap, not a
substitute for an official fix.

## Root cause

Both `BB647821.dll` and `BB647822.dll` are themselves small VST plugins bundled with BiaB (each
exports the standard `VSTPluginMain` factory entry point, plus `setHostValues`). Somewhere in
their plugin-selection flow they build a "Selecting VST3" status label to show in a dialog. The
routine that builds this label — present nearly byte-for-byte identically in both DLLs, clearly
compiled from the same shared source — has a classic **UTF-8 length-counting bug**:

1. It walks the source string counting **Unicode codepoints** (correctly decoding multi-byte
   UTF-8 sequences to do so).
2. It allocates a heap buffer sized `codepoint_count + 1` **bytes**.
3. It then calls the CRT's `strcpy_s` to copy the **raw byte string** into that buffer.

For pure ASCII text, byte count and codepoint count are the same number, so this never overflows.
But the moment the label contains any multi-byte UTF-8 character — an umlaut, ß, or any non-Latin
character from a localized UI string — the byte length exceeds the codepoint count the buffer was
sized for. `strcpy_s`'s built-in overflow check catches this and calls the CRT's invalid-parameter
handler, which issues `__fastfail`, terminating the process immediately (no exception a plugin
host can recover from).

The reason it only shows up on the *second* plugin load: the first "Selecting VST3" label is a
hardcoded ASCII literal (safe). Internal state set after the first selection routes subsequent
labels through a different code path that fetches a dynamic, localized name — which is where the
non-ASCII text (and the bug) comes in. This matches both crashes: the first was triggered loading
a second effect plugin (`BB647821.dll`), the second loading a second instrument plugin
(`BB647822.dll`) — same bug, same trigger pattern, two separately-compiled copies of the same
vendor code.

This was confirmed two ways:
- Static analysis in Ghidra of the statically-linked MSVC CRT call chain
  (`strcpy_s` → CRT invalid-parameter handler → `_invoke_watson` → `__fastfail`), independently
  located in both DLLs.
- A live WinDbg attach on `BB647821.dll` that caught the fault in the act: single thread, fully
  synchronous, stack rooted directly in `VSTPluginMain`, landing in `strcpy_s`'s own
  overflow-check path. No threading/race involved — earlier theories (timezone-cache race,
  loader-lock contention) were investigated and ruled out by this evidence.

**Workaround with no patching required:** set BiaB's UI language to English. The bug is specific
to non-ASCII UI text, so an English UI never triggers the faulty code path.

## The fix

A 3-byte patch changes the instruction that turns the (miscounted) codepoint count into the
allocation size:

| | bytes | disassembly |
|---|---|---|
| before | `48 63 CF` | `movsxd rcx, edi` (rcx = codepoint count) |
| after  | `6A 7F 59` | `push 0x7F` / `pop rcx` (rcx = fixed 127) |

Both instruction encodings are exactly 3 bytes, so no other code needs to move. That register
value flows into both the buffer-allocation size and the `strcpy_s` declared-size argument, so
one patch fixes both. 127 bytes is far more than any realistic plugin/vendor name, even with
worst-case UTF-8 overhead (4 bytes/character). Same fix, two different file offsets (one per DLL,
since the surrounding code differs enough between the two builds to shift the address slightly):

| File | Offset |
|---|---|
| `BB647821.dll` | `0x22e1ac` |
| `BB647822.dll` | `0x22e19c` |

This is a **local, mechanical byte patch you apply to your own already-licensed copy** of each
file — see `patch_biab_vst3_crash.py`. Nothing here distributes PG Music's binary or source.

### Applying it

```bash
python patch_biab_vst3_crash.py "C:\bb\Data\Libx64\PP\BB647821.dll"
python patch_biab_vst3_crash.py "C:\bb\Data\Libx64\PP\BB647822.dll"
```

The script auto-detects which of the two known builds a file is (by checking the original bytes
at each known offset) and patches accordingly. It refuses to touch a file that doesn't match
either known build, writes a `.bak` backup next to the target before patching, and is safe to
re-run (does nothing if already patched). Close Band-in-a-Box first — the files can't be written
while loaded.

To revert, restore the `.bak` file the script created for each file.

**This patch is tied to the exact builds listed above.** If PG Music ships an update, the byte
offsets will likely no longer apply — the script's verification check will simply refuse to patch
a mismatched file rather than corrupt it.

## Disclaimer

Modifying a commercial binary is outside its EULA's normal terms of use, and may affect PG
Music's ability to support your installation. This is offered as-is, for personal use on your own
licensed copy, with no warranty. If you'd rather not patch the binary, use the English-UI
workaround above instead.
