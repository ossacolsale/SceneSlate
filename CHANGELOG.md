# Changelog

## 3.12.3
- Harden release workflows with SHA-pinned GitHub Actions and hashed, platform-specific Python build dependencies.
- Build and test with read-only permissions; attach verified Windows and Linux packages and SHA-256 checksums in a separate release job.
- Preserve compatibility with Resolve transfer packages from 3.12.2.

## 3.12.2
- Unified Export action in the top toolbar: SceneSlate reports/review timelines,
  native Resolve Lua, resume package, and explicit XML compatibility.
- Native batch creation of independent original and editing occurrences, global
  ID/path/timecode checks, proven synchronization engine, original readback.
- Existing complete native package is revalidated and reused, not reimported;
  incomplete import blocks reuse. No automatic rollback.
- Real pilot: 44 instances imported in 7 s, 11/11 takes synced in 23 s total,
  22 originals verified, zero reviews. Full-catalog performance unmeasured.

## 3.12.1
- Promote the Resolve editing library to a primary action; separate other exports.
- Default to one scene, explicit multi-scene selection, counts and import warning.
- Three-step XML/Lua/result guide, remembered folders, restart and optional result verification.
- 8 MiB default Lua budget, conservative mode and calibration through 16 MiB (15 MiB cap).
- Includes project recovery and configurable draft folder from experimental builds.
- Single-scene Resolve validation and synthetic capacity tests passed; full-catalog XML import remains unvalidated.

## 3.12.1 experimental.5
- Configurable recovery-draft directory with persistent preference and reset.
- Copy, rebase relative media paths, verify every draft before preference commit;
  archive source copies afterwards. Block conflicts and inaccessible folders.
- Named catalog files and Resolve transfer engine unchanged.

## 3.12.0 experimental.5
- Named projects, independent recovery drafts, recent projects, safe switching and save-as.
- Human-readable export directories and root bins with selected scenes and unique suffix.
- Optional destination name; active project root identity verified during transfer.
- Read-only interactive Lua capacity calibration with exact response, persistent budget and bounded search.
- Per-take progress and per-scene completion; inspect before rerunning a partial package.
- Keep proven synchronization algorithms; no automatic rollback.

## 3.12.0 experimental.4 — Autonomous Resolve transfer
- One command when it fits 30 KiB; staged persistent engine for larger packages.
- Length-prefixed UTF-8 payload, checksum and ordered staging; global preflight before writes.
- Internal audit, no separate SIZE or manual audit copy-back, final status and counts.
- Retain the experimental.3 synchronization algorithms and legacy manual files.
- UI Automation remains read-only diagnostic; new transport requires real Resolve testing.

## 3.12.0 experimental.3 — Resolve audit hardening
- Fix Lua API exceptions, sparse lists and numeric __flags; preserve marker maps.
- Correct Windows WAV basename matching, reject ambiguous names and mismatched full paths.
- Increase configurable command budget to 16,000 bytes; keep SIZE probe.
- Validate package content and all audit results before unlocking manual APPLY.
- Stop APPLY batch on errors; record partial execution, preserve existing sync.
- Read-only Windows UI Automation capability inventory; automatic input/output not yet validated.

## 3.12.0 experimental.2 — Resolve Terminal workflow

- Self-contained numbered one-line commands, size probe, project/identity preflight and copy navigator.
- SetName take codes, five metadata fields and verified Green/Yellow/Red-flag indicators.
- Native sync readback and repeat-safe checks, console report capture; MAM unchanged.

## 3.12.0 experimental.1 — Resolve editing library

- Add scene-selectable MAM library package, manifest and FFprobe metadata report.
- Internal Lua synchronization using verified 25 fps sign/units and marker mode; full-scene validation pending.
- Fix legacy export report version and distinguish omissions from skipped segments.

## 3.11.2 — Local sub-shot structure

- Separate structural edits from linked take propagation, including inherited scene links and reverse assignment grouping.
- Double-click a sub-shot and submit a blank name to remove it locally, with confirmation for nonempty content and Undo.
- Background synchronization no longer copies entire unrelated containers.

## 3.11.1 — Quick review shared audio onset

- Start quick listening at the first significant jointly active audio interval, with 100 ms pre-roll, using signed offsets and independent adaptive energy thresholds.
- Scan long takes in bounded chunks; stop scanning on modal close and keep approval disabled when no shared activity is detected.
- Preserve the suggested synchronization offset and full editor behavior.

## 3.11.0 — Fast synchronization review

- Immediate manual confirmation; quick autoplay review (P), with confirm, editor and close actions.
- Reverse file-to-take navigation from both media browsers, including inherited link grouping.
- Compact action bars, take actions menu and hover hints.
- Adaptive shorter-window analysis, frequency-band GCC corroboration and more permissive evidence-based OK decisions.

## 3.10.1 — Playback, flat catalog and synchronization fixes

- **Clear content…** in the scene/shot/sub-shot context menu removes takes from the selected subtree and linked equivalents after confirmation, preserving node descriptions, hierarchy, link groups and original media; Undo restores the catalog.
- Persistent playback menus and Windows-safe external player launch; player configuration available in the take list and video browser.
- Flat catalog rows and mouse-wheel scrolling in the link selector.
- More tolerant, globally corroborated waveform consensus with explicit rival/outlier checks; automatic REVIEW/KO records are retried.

## 3.10.0 — Faster navigation and spectral evidence

- Persistent custom video player, quick preview shortcuts, Space playback toggle, localized rating codes and shortcuts.
- Explicit scene/shot/sub-shot hierarchy columns, keyboard-scrollable link selector, compact app and README logo.
- Add spectral-change correlation and conservative consensus rescue of REVIEW results; preserve prior OK/manual results.


## 3.9.0 — Playback playhead, sub-shot routing and icon verification

- Moving playback cursor and auto-scrolling waveform timeline in the manual Sync Editor, with bounded asynchronous waveform reload beyond the initial audio window; seeking stops the old playback.
- Shot-level attachment blocked once sub-shots exist; core and UI both reject attachments, and copy/paste cannot bypass the restriction. Legacy direct-shot takes remain untouched.
- Link groups now list every connected destination following the media counts, with a complete multiline tooltip on hover.
- Windows EXE filename is versioned and PyInstaller embeds `sceneslate_logo.ico`; a Windows build verification step inspects PE icon resources before publishing.
- Expanded regression coverage for legacy catalog preservation, blocked drop/paste, linked tooltips and long-recording playhead behavior.


## 3.8.0 — Review ergonomics and filtering

- Windows executable icon included in published binaries.
- Sync Editor undo/redo and stoppable continuous playback across the whole camera recording using bounded chunks.
- Review counter ignores intentional one-sided takes.
- Combinable sync-status and take-presence filters, including SINGLE on mixed subtrees.
- Collapsible descriptions/notes panel with persistent state.
- Inline link destination summaries in the scene tree.
- Improved high-confidence waveform consensus while retaining ambiguity checks.


## 3.7.0 — Multiresolution audio synchronization

- Replaced single global low-rate peak matching with a multi-stage search: waveform correlation, log-amplitude envelope, high-resolution window consensus and partially whitened GCC-PHAT when NumPy is available.
- Refined automatic offset resolution to 0.125 ms before optional sub-sample interpolation; included protection against repetitive material, polarity reversal, quiet passages and conflicting independent windows.
- Added adaptive high-energy verification windows to reduce false `REVIEW` due to speech pauses, and preserved `REVIEW` when multiple plausible offsets or drift exist.
- Added sync diagnostics and explicit FCP7 XML quantization warnings: at 25 fps audio in-points are rounded to 40-ms frames, which is a separate limitation from waveform precision.
- Automatically reanalyze older non-manual synchronization records, while retaining manually verified matches and the original media files.
- Bundled optional NumPy acceleration in standalone release executables; included tests for real AAC media, <5-ms alignment, unrelated tracks, repetitive content and the pure-standard-library fallback.

## 3.6.0 — Logo, take cascading and linked containers

- Added a new SceneSlate logo asset (`sceneslate_logo.png`) and wired it into the desktop UI as the window/app branding.
- Added take-number cascading: when a take number is edited manually, later conflicting take numbers shift upward coherently instead of blocking the edit.
- Added link groups for scenes, shots and sub-shots. Linked items of the same level mirror descriptions and take-level changes automatically.
- Added a **Links… / Collegamenti…** management dialog and tree indicators (`⇄`) so linked items can be selected or unlinked from any member.
- Pasted content no longer carries link-group metadata into the destination.

## 3.5.0 — Precision manual synchronization editor

- Added a bilingual, modal editor with stacked camera and recorder waveforms, pan/zoom, draggable external-audio offset, direct seconds input and 1/10/100 ms plus 1-second nudges.
- Added non-destructive stereo listening previews with simultaneous left-camera/right-recorder monitoring, mixed audio or independent source audition.
- Added explicit manual confirmation (`method: manual`, `manual_verified: true`), source fingerprint checks and protection against background workers overwriting approved offsets.
- Manual OK uses existing take statuses, filters and XML exports; requires no schema migration and no extra Python packages. FFmpeg/ffprobe remain necessary for decoding; a WAV player is required on Linux.
- Added integration, persistence, UI and signed-offset preview tests. The FCP7 XML interchange remains frame-based, even though manually stored offsets are millisecond-precise.

## 3.4 — Opt-in FFmpeg setup on Windows

- Consent-based user-local FFmpeg/ffprobe installation from the Windows builds provider linked by ffmpeg.org, after matching its published SHA-256 checksum.
- Non-blocking download and extraction with a progress dialog and cancellation; installation requires no administrator rights or changes to PATH.
- Per-user `Do not ask again` preference; the setup prompt is shown at subsequent launches when tools are missing unless disabled, with a recovery command under Tools.
- Windows-managed FFmpeg is found automatically; after installation, missing-dependency KO synchronization results are automatically retried.
- Installer works with the existing English/Italian UI, including translated setup and progress messages.
- Offline installer tests cover integrity, cancellation, missing members, settings persistence, and recovery, without network access.

## 3.3 — Waveform sync and non-destructive review timelines

- Background audio synchronization for explicitly paired files using embedded camera audio versus external sound via FFmpeg, without modifying media.
- Per-take waveform offset, confidence score, fingerprint, diagnostics, and conservative OK / REVIEW / KO / PENDING / SINGLE statuses.
- Sync status columns for takes and the scene / shot / sub-shot hierarchy, with an unsynced-only filter and per-take retry/details controls.
- Four selectable exports: existing CSV metadata/reports, individual take FCP7 XML sequences, shot review sequences, and scene review sequences.
- Audio is included in XML only when its waveform match is confidently OK; otherwise no invented alignment and a clear report warning.
- Catalog schema 5; compatibility with schema 1–4 and upgrade backups.
- Regression tests for waveform lag direction, silence/unrelated audio rejection, fallback without NumPy, real FFmpeg media, XML in/out points, migration and GUI statuses.

## 3.2 — Bilingual interface and English output naming

- Added runtime **English / Italiano** selection, with English on first launch.
- Stored UI language in the per-user session; the catalog schema is language-independent.
- Translated interface controls, sorting options, prompts, status text and dialog labels.
- Standardized English-only export file names and headers: `full_catalog.csv`, `shot_summary.csv`, `resolve_metadata.csv`, `export_report.txt`.
- Standardized English-only Resolve comments, keywords and export warnings.
- Renamed `avvia_windows.bat` to `launch_windows.bat`, `avvia_linux.sh` to `launch_linux.sh`, and `esempio.sceneslate.json` to `example.sceneslate.json`.
- Renamed unnamed autosave `bozza_autosalvata.sceneslate.json` to `autosaved_draft.sceneslate.json`, with legacy draft recovery preserved.
- Added localization and legacy-compatibility tests. Existing catalog data and media paths remain untouched.
- Normalized Windows junction/8.3 short-path aliases for reliable file matching and relative media path recovery.

## 3.1 — Optional sub-shots, reusing media, notes

- Scene/shot/sub-shot hierarchy; arbitrary sub-shot names.
- Copy/paste catalog content across scene-tree nodes without duplicating media.
- Take-level description and annotation; scene/shot/sub-shot descriptions.
- Sequential take numbers, optional manual overrides.
- Source and build scripts, GitHub Actions tests for Windows and Linux.
