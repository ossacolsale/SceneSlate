# Experimental.4 — Resolve Free / Collaudo
IT: esporta gli stessi 11 ciak in una copia pulita del progetto. Importa MAM una volta.
Apri F6 Lua, premi Copia comando di trasferimento, autorizza, incolla e Invio.
Se più comandi, attendi SS_INIT_OK, poi SS_DATA_OK per ogni DATA; RUN solo alla fine.
Attesi SS_AUDIT_OK e SS_TRANSFER_END con OK, 11 completati / 11, 11 tentati, 0 review.
Verifica tre canali audio, metadati, waveform/fallback, timeline e originali invariati.
Salva il rapporto finale. BLOCKED, PARTIAL o fine assente richiedono verifica; non rilanciare alla cieca.
Prova negativa su copia: progetto errato o MAM assente deve bloccare prima di scrivere.
EN: clean test project, one MAM import, F6 Lua, copy transfer command. For large packages
run INIT/DATA/RUN in order. Expect global audit then final counts; verify clips and originals.
Negative cases: wrong project, incomplete data, wrong sequence. No automatic retry.
