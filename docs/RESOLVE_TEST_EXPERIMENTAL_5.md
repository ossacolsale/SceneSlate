# Experimental.5 — Windows / Resolve Free
1. Open SceneSlate; name or rename current catalog (Tools > Rename project).
2. New creates a distinct recovery draft. Switch using Recent projects, verify prior
   scenes and names survive. Save As writes a named JSON before removing that draft.
3. Tools > Lua console capacity. Open Resolve F6 Lua, copy test, execute, copy only
   SS_CAPACITY response to the dialog. Start 32 KiB, double on success, narrow on
   failure. Stop once useful; the largest success minus margin is saved per machine.
   Clear the console input on truncation or failure. Default 30 KiB, test cap 1 MiB.
4. Export one scene, several, all. Directory and root bin show SceneSlate name,
   actual scene selection, date/time and unique token. Leave Resolve destination
   empty for active project or enter exact name to bind. Re-export after calibration.
5. Import MAM once into disposable project. Paste TRANSFER, or INIT/DATA/RUN
   in order. Expect SS_PROJECT, SS_AUDIT_OK, SS_PROGRESS, SS_SCENE_DONE and final
   SS_TRANSFER_END. For 11 valid new rows expect OK|11|11|11|0.
6. Rerun same transfer without re-importing MAM: SS_ALREADY_VERIFIED and
   OK|11|11|0|0 for already complete rows. Inspect errors before retry.
7. Verify wrong named project, missing bin, duplicate bin block; active destination
   is not bound to a specific name. If identical package imported into two projects,
   either may be valid. Real Resolve verification required; no rollback.
