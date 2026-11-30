# Experimental.3 — Resolve Free validation / Collaudo

IT: usare una copia pulita del progetto, non reimportare MAM due volte. Esportare con experimental.3.
Aprire Terminale F6, Lua. Eseguire Diagnostica console Windows e conservare console_diagnostic_*.txt.
È una rilevazione di accessibilità, non una connessione convalidata. Nessuna scrittura automatica.
Eseguire SIZE e tutti gli AUDIT, incollare il solo output di questa sessione in Convalida audit globale.
Verificare 11 ciak e 22 ID distinti nel caso ATTESA. Confermare APPLY manuale soltanto su copia.
Primo APPLY: S03-R01-C01-BB waveform -173,75 frame, residuo -10,415 ms a 25 fps,
SYNC_OK e META_OK attesi, nessuna quarantena. Originali 2+1 canali invariati.
Fermarsi su ogni errore, SS_END assente o nonzero; non rilanciare automaticamente dopo scritture parziali.
Salvare output e controllare Source Viewer, audio, marker, metadata, ID, timeline.
EN: clean disposable project, import MAM once; run read-only Windows console inventory.
Run SIZE/all AUDIT, validate entire fresh output in SceneSlate; authorize manual APPLY.
Check first waveform pilot and original properties; stop on any incomplete or failed block.
Full catalog, UI Automation transport and real Windows tests remain pending.
