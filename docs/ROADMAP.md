# Development roadmap — deferred features

These are maintainer reminders, not released features or authorization to implement unrelated work. Both items are open; review them at the start of each development session. The details below are proposed implementation and validation criteria, to be refined with the maintainer.

## SS-R01 — Correct input color management for DaVinci Resolve

**Status:** Open — investigate, implement and validate.

**Goal:** Carry the correct source color information into Resolve when SceneSlate prepares the Media Pool, so that footage is interpreted correctly before grading. This is input color space / gamma management, not creative grading or a universal LUT.

**Why:** Previous read-only Resolve diagnostics found mixed source types (including Rec.2100 HLG and Rec.709) and inconsistent input color-space labels (Rec.2100 HLG vs Rec.2100 HLG (Scene)) on independent Media Pool occurrences of the same source. This demonstrates the need for a per-source, verifiable policy; it does not establish which interpretation is correct for every source or whether an override was intentional.

**Proposed work:**

- Inspect container/stream metadata with ffprobe (color primaries, transfer characteristics, matrix, range and relevant HDR tags), other reliable camera metadata where available, and existing user-defined input settings. Keep source evidence separate from the chosen Resolve interpretation; handle missing, conflicting or ambiguous evidence without guessing.
- Support a reviewable, per-source input color space and gamma assignment, including HLG/SDR and camera-log material where reliably identified. Allow explicit user overrides, and persist the choice/provenance if agreed. Distinguish HLG scene/display interpretations; do not hard-code a blanket interpretation.
- Integrate the chosen assignments with the existing **direct Lua / F6** transfer. First verify which Resolve scripting APIs and property values are readable/writable in the target Resolve versions and color-management modes (including Free). Do not assume a reported property can be set successfully.
- Audit source identity and independently imported editing occurrences, apply only agreed changes, read back and report actual settings, detect discrepancies and unsupported cases. Repeated transfers/resumes must not overwrite intentional overrides or apply transforms twice.
- Preserve original media, existing grades, project-wide and timeline settings, and unaffected clip occurrences. Any project-level changes or retroactive repairs require separate, explicit approval. Do not silently add LUTs/CST nodes or conflate input interpretation with timeline/output transforms.

**Acceptance:** Reproduce the mixed-input/duplicate-occurrence scenario in a safe test project; verify HLG, SDR, ambiguous/missing metadata and user overrides. Check that the interpreted inputs are correct in the target workflow (including a color-managed project) and report readback or unsupported cases accurately. Validate original preservation, repeat/resume behavior and no regression of existing metadata/native sync transfer. Where a setting cannot be applied reliably through Lua, present a documented manual alternative instead of claiming success.

## SS-R02 — Batch discovery and synchronization of audio/video pairs

**Status:** Open — design, implement and validate.

**Goal:** Given a selected collection of camera videos and external audio files, discover plausible matching recordings and attempt waveform synchronization in bulk, rather than requiring the user to pair every take manually.

**Proposed workflow:**

1. Index source files and inexpensive metadata once: creation and modification timestamps where genuinely available, embedded recording time/timecode when trustworthy, duration, and naturally ordered filename tokens (including consecutive numeric suffixes). Distinguish filesystem creation from metadata creation and modification; timestamps may change when files are copied, clocks/time zones may differ, and sequence numbers may skip, reset or be unrelated.
2. Generate a small, ranked candidate set per recording using temporal windows, likely clock offsets estimated from evidence, compatible durations/overlap, and relative ordering of filename sequences. Use sorted indexes/range searches (or equivalent structures) rather than enumerating every audio × video pair. Filename consecutivity is evidence for ranking, not proof of correspondence.
3. Reuse SceneSlate's existing multiresolution waveform sync engine (camera scratch audio against external audio) for the shortlisted pairs. Cache reusable media analysis; attempt higher-ranked candidates first, expand search only within explicit bounds or on request. Metadata alone does not establish sample-level alignment or an OK match.
4. Resolve competing candidates globally where appropriate; show proposed pairs, confidence, offset, evidence and conflicts. Keep ambiguous and failed matches available for manual review; never force a match or assume every file has a counterpart. Consider long external recordings spanning multiple videos, multicamera material, sequence gaps and missing scratch audio rather than silently enforcing one-to-one pairing.
5. Offer a batch preview/review and explicit confirmation before committing new catalog associations. Reuse the established take and sync-status model, manual Sync Editor and source fingerprints; never replace manually verified assignments or overwrite existing catalog associations without explicit authorization. Preserve original media and allow cancellation, progress reporting and safe retry.

**Performance:** For A audio files and V video files, target indexing/sorting plus a bounded number of expensive waveform comparisons, not A × V. Record the candidate count, waveform attempts, cache reuse, runtime and unresolved cases in benchmarks. A configurable candidate/time-window budget can constrain worst-case work; do not silently fall back to exhaustive search when evidence is weak.

**Acceptance:** Test sequential filenames with different prefixes, gaps and counter resets; copied files/missing timestamps; clock offsets/time zones; mixed recording durations; file reuse; noisy/repetitive/silent audio; ambiguous and unmatched recordings; existing manual matches; and large batches. Compare against known correct pairings and offsets, quantify false matches and unresolved cases, and demonstrate substantially fewer waveform comparisons than the Cartesian product on representative datasets. Verify that existing manual pairing, sync editing, catalog persistence and Resolve export still work.

