"""Experimental Resolve MAM library. No Resolve process/API is used by Python."""
from __future__ import annotations
import hashlib
import json
import math
import os
import re
import subprocess
from collections import Counter
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as E
from urllib.parse import quote

import scene_core as core
import scene_sync as sync
from scene_resolve_lua import COMMON, AUDIT, APPLY

APP_VERSION='3.12.2'
CATEGORIES={1:('01 – Selezione','01 – Selection'),2:('02 – Alternative','02 – Alternatives'),
            3:('03 – Scarti','03 – Rejects'),4:('04 – Audio singoli','04 – Audio only'),
            5:('05 – Da verificare','05 – To review')}

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,
                      separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()

def select_rows(c, scenes=None):
    """Classify per direct shot or sub-shot, never by audio rating."""
    selected=None if scenes is None else set(scenes)
    rows=[]
    for scene,shot,sub,container in core.iter_containers(c):
        if selected is not None and scene['number'] not in selected:continue
        good=any(t.get('video') and t['video']['quality']=='B' for t in container['takes'])
        for t in sorted(container['takes'],key=lambda t:t['number']):
            v,a=t.get('video'),t.get('audio')
            if not (v or a):continue
            category=4 if not v else 1 if v['quality']=='B' or (v['quality']=='R' and not good) else 2 if v['quality']=='R' else 3
            ref=[scene['number'],shot['number'],sub['id'] if sub else '',t['number']]
            ident=digest(ref)[:20]
            status=sync.effective_status(t)
            raw=t.get('sync') or {}
            offset=raw.get('offset_seconds')
            usable=isinstance(offset,(float,int)) and not isinstance(offset,bool) and math.isfinite(offset)
            if v and a and (status!='OK' or not usable):
                status=status if status!='OK' else 'PENDING'
            rows.append(dict(id=ident,scene=scene['number'],shot=shot['number'],
                subshot=sub['name'] if sub else '',subshot_id=ref[2],take=t['number'],
                category=5 if v and a and status!='OK' else category,quality_category=category,
                promoted=bool(v and v['quality']=='R' and category==1),
                status=status,stored_status=raw.get('status'),offset=offset if usable else None,
                method=raw.get('method',''),manual_verified=bool(raw.get('manual_verified')),video=v and dict(v),audio=a and dict(a),
                descriptions=[scene.get('description',''),shot.get('description',''),
                              sub.get('description','') if sub else '',t.get('description',''),t.get('annotation',''),scene.get('notes',''),shot.get('notes',''),
                              sub.get('notes','') if sub else '',t.get('notes','')],
                only_reject=bool(v and all(not x.get('video') or x['video']['quality']=='S' for x in container['takes']))))
    return rows

def fraction(value):
    try:
        f=Fraction(str(value))
        return f if f>0 else None
    except (ValueError,TypeError,ZeroDivisionError):return None

def probe(path, exe):
    p=subprocess.run([exe,'-v','error','-show_streams','-show_format','-of','json',str(path)],
        capture_output=True,encoding='utf-8',errors='replace',timeout=40,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode:raise ValueError((p.stderr or 'FFprobe error')[:400])
    data=json.loads(p.stdout)
    streams=data.get('streams',[]);fmt=data.get('format',{})
    v=next((x for x in streams if x.get('codec_type')=='video' and not x.get('disposition',{}).get('attached_pic')),None)
    audio=[x for x in streams if x.get('codec_type')=='audio']
    dur=fraction((v or (audio[0] if audio else {})).get('duration')) or fraction(fmt.get('duration'))
    if not dur:raise ValueError('duration unavailable')
    fps=fraction(v.get('avg_frame_rate')) if v else None
    if v and not fps:raise ValueError('source FPS unavailable')
    tc_tags=[str(x.get('tags',{}).get('timecode','')) for x in ([v] if v else [])+streams+[fmt]]
    tc=next((x for x in tc_tags if x),'')
    return dict(path=str(Path(path).resolve()),duration=float(dur),fps=str(fps) if fps else None,
                timecode=tc,video=v,audio=audio,raw=data)

def tc_frames(tc, fps):
    """SMPTE source TC including 29.97/59.94 DF; return None if unknown."""
    if not tc:return None
    m=re.fullmatch(r'(\d{2}):(\d{2}):(\d{2})([:;])(\d{2})',tc)
    if not m:return None
    h,mi,s,f=int(m[1]),int(m[2]),int(m[3]),int(m[5]);nom=round(fps)
    if h>=24 or mi>=60 or s>=60 or f>=nom:return None
    frames=((h*60+mi)*60+s)*nom+f
    if m[4]==';':
        if fps not in (Fraction(30000,1001),Fraction(60000,1001)):return None
        drop=2 if nom==30 else 4
        if mi%10 and s==0 and f<drop:return None
        frames-=drop*(h*60+mi-(h*60+mi)//10)
    return frames

def x(parent,tag,value=None,**attrs):
    n=E.SubElement(parent,tag,attrs)
    if value is not None:n.text=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '\ufffd', str(value))
    return n

def rate(p,fps):
    rr=x(p,'rate');x(rr,'timebase',round(fps))
    x(rr,'ntsc','TRUE' if fps in (Fraction(24000,1001),Fraction(30000,1001),Fraction(60000,1001)) else 'FALSE')

def timecode(p,m,fps):
    frames=tc_frames(m['timecode'],fps)
    if frames is None:return
    t=x(p,'timecode');rate(t,fps);x(t,'string',m['timecode']);x(t,'frame',frames)
    x(t,'displayformat','DF' if ';' in m['timecode'] else 'NDF')

def file_node(p,m,ident,fps):
    f=x(p,'file',id=ident);x(f,'name',Path(m['path']).name)
    x(f,'pathurl',Path(m['path']).as_uri());rate(f,fps)
    x(f,'duration',max(1,round(m['duration']*fps)));timecode(f,m,fps)
    media=x(f,'media')
    if m['video']:
        v=x(x(media,'video'),'samplecharacteristics');rate(v,fps)
        x(v,'width',m['video']['width']);x(v,'height',m['video']['height'])
        x(v,'anamorphic','FALSE');x(v,'pixelaspectratio','square')
    if m['audio']:
        a=x(media,'audio');sc=x(a,'samplecharacteristics');first=m['audio'][0]
        if first.get('bits_per_raw_sample') or first.get('bits_per_sample'):
            depth=first.get('bits_per_raw_sample') or first.get('bits_per_sample')
            if str(depth).isdigit() and int(depth)>0:x(sc,'depth',depth)
        if first.get('sample_rate'):x(sc,'samplerate',first['sample_rate'])
        x(a,'channelcount',sum(int(i.get('channels',0)) for i in m['audio']))
    return f

def mam_clip(p,m,ident,name,comments):
    # Audio-only XML uses 25 as interchange timebase, not an assertion about
    # the marker coordinate system of an audio-only MediaPoolItem.
    fps=Fraction(m['fps']) if m['fps'] else Fraction(25)
    cl=x(p,'clip',id=ident);x(cl,'name',name);x(cl,'ismasterclip','TRUE')
    x(cl,'masterclipid',ident);rate(cl,fps);x(cl,'duration',max(1,round(m['duration']*fps)))
    timecode(cl,m,fps);logging=x(cl,'logginginfo');x(logging,'lognote',comments)
    media=x(cl,'media');first=True
    for kind,n in [('video',int(bool(m['video']))),('audio',sum(int(a.get('channels',0)) for a in m['audio']))]:
        if not n:continue
        parent=x(media,kind)
        for ch in range(1,n+1):
            ci=x(x(parent,'track'),'clipitem',id=f'{ident}-{kind}-{ch}')
            x(ci,'name',name);x(ci,'masterclipid',ident);rate(ci,fps)
            x(ci,'duration',max(1,round(m['duration']*fps)))
            if first:file_node(ci,m,ident+'-file',fps);first=False
            else:x(ci,'file',id=ident+'-file')
            if kind=='audio':
                st=x(ci,'sourcetrack');x(st,'mediatype','audio');x(st,'trackindex',ch)

MAX_COMMAND_BYTES=16000  # SIZE must succeed; not a claimed Resolve limit
MAX_ROWS_PER_BLOCK=6

def lua_literal(v):
    """Lua string literals: preserve UTF-8, quotes, backslashes and all line breaks."""
    if v is None:return 'nil'
    if v is True:return 'true'
    if v is False:return 'false'
    if isinstance(v,str):
        parts=[]
        for c in v:
            if ord(c)<32 or ord(c)==127 or c in '\u0085\u2028\u2029':
                parts.extend('\\%03d'%byte for byte in c.encode('utf-8'))
            elif c in '\\"':parts.append('\\'+c)
            else:parts.append(c)
        return '"'+''.join(parts)+'"'
    if isinstance(v,(int,float)):
        if not math.isfinite(v):raise ValueError('non-finite manifest number')
        return repr(v)
    if isinstance(v,list):return '{'+','.join(lua_literal(i) for i in v)+'}'
    if isinstance(v,dict):return '{'+','.join('['+lua_literal(k)+']='+lua_literal(i) for k,i in v.items())+'}'
    raise TypeError(type(v).__name__)

def shot_code(row):
    name=row['subshot']
    suffix=name if re.fullmatch(r'[A-Za-z]',name or '') else '['+quote(name,safe='+._~')+']' if name else ''
    return f'{row["shot"]:02d}'+suffix

def compact_name(row):
    v,a=row['video'],row['audio']
    return f'S{row["scene"]:02d}-R{shot_code(row)}-C{row["take"]:02d}-{v["quality"] if v else "-"}{a["quality"] if a else "-"}'

def console_row(row):
    names=['Scene','Shot','Sub-shot','Take','Annotation','Scene notes','Shot notes','Sub-shot notes','Take notes']
    description=row['descriptions'][3] or row['descriptions'][2] or row['descriptions'][1] or row['descriptions'][0]
    details='\n'.join(f'{name}: {value}' for name,value in zip(names,row['descriptions']) if value)
    result=dict(id=row['id'],n=row['label'],b=row['bins'][1:],s=f'{row["scene"]:02d}',
        h=shot_code(row),t=f'{row["take"]:02d}',d=description,
        state=row['status'],o=row['offset'],manual=row['method']=='manual' or row.get('manual_verified',False))
    for key,kind in [('v','video'),('a','audio')]:
        m=row[kind]
        if not m:continue
        info=dict(k=kind.upper(),n=m['alias'] if m.get('available') else row['label'],
                  q=m['quality'],c='\n'.join(filter(None,[f'SceneSlate {row["id"]} | {row["label"]}',
                    'Original: '+m['path'],'Video quality: '+(row['video']['quality'] if row['video'] else '-'),
                    'Audio quality: '+(row['audio']['quality'] if row['audio'] else '-'),
                    'Sub-shot: '+row['subshot'] if row['subshot'] else '',
                    details,m.get('notes','')])))
        if m.get('available'):
            info.update(p=m['path'],f=m['original_name'],tc=m['timecode'],r=m['fps'],d=m['duration'],ch=m['channels'])
        result[key]=info
    return result

def one_line(code):
    # The source templates have no line comments. Lua string data are already
    # escaped before insertion; spaces preserve token boundaries.
    return ' '.join(line.strip() for line in code.split('\n') if line.strip())

def command_blocks(manifest, max_bytes=MAX_COMMAND_BYTES, max_rows=MAX_ROWS_PER_BLOCK):
    """Audit every group before applying any; every line is independently executable.
    A nonmutating size probe precedes the sequence. No arbitrary console limit is assumed.
    """
    if max_rows<1 or max_bytes<1:raise ValueError('invalid command limits')
    rows=[console_row(r) for r in manifest['rows']]
    project=manifest['project_name']
    prefix='do local project_name='+lua_literal(project)+';local root_name='+lua_literal(manifest['root'])+';local originals_name='+lua_literal('00 – Originali' if manifest['language']=='it' else '00 – Originals')+';'
    blocks=[];omissions=[]
    def render(group,index,phase):
        # Audits need only identity data, not long descriptions or ratings.
        if phase=='AUDIT':
            group=[dict(n=r['n'],b=r['b'],**{k:{j:m[j] for j in ('k','p','f','tc') if j in m} for k in ('v','a') if (m:=r.get(k))}) for r in group]
        return one_line(prefix+'local block='+str(index)+';local rows='+lua_literal(group)+';'+COMMON+(AUDIT if phase=='AUDIT' else APPLY)+'\nend')
    for phase in ('AUDIT','APPLY'):
        group=[]
        for row in rows:
            single=render([row],len(blocks)+2,phase)
            if len(single.encode('utf-8'))>max_bytes:
                omissions.append(f'{row["n"]}: {phase} exceeds command budget; retained in manifest and MAM, no truncated command')
                continue
            trial=render(group+[row],len(blocks)+2,phase)
            if group and (len(group)>=max_rows or len(trial.encode('utf-8'))>max_bytes):
                command=render(group,len(blocks)+2,phase)
                blocks.append(dict(phase=phase,rows=len(group),labels=[r['n'] for r in group],command=command))
                group=[]
            if len(render([row],len(blocks)+2,phase).encode('utf-8'))>max_bytes:
                omissions.append(f'{row["n"]}: {phase} exceeds command budget after partitioning')
                continue
            group.append(row)
        if group:blocks.append(dict(phase=phase,rows=len(group),labels=[r['n'] for r in group],command=render(group,len(blocks)+2,phase)))
    longest=max((len(b['command'].encode('utf-8')) for b in blocks),default=100)
    # Exercise the actual longest command length with no project changes.
    prefix='do local s="'
    suffix='";print("SS_END",1,"SIZE_OK",#s) end'
    probe=prefix+'x'*max(1,longest-len(prefix)-len(suffix))+suffix
    return [dict(phase='SIZE',rows=0,labels=[],command=probe)]+blocks,omissions

def write_commands(dest,manifest):
    blocks,omissions=command_blocks(manifest)
    index=[]
    for i,b in enumerate(blocks,1):
        name=f'Lua_{i:03d}_{b["phase"]}.txt'
        (dest/name).write_text(b['command']+'\n',encoding='utf-8')
        index.append(dict(file=name,phase=b['phase'],rows=b['rows'],labels=b['labels'],
                          bytes=len(b['command'].encode('utf-8')),
                          sha256=hashlib.sha256(b['command'].encode('utf-8')).hexdigest()))
    (dest/'lua_commands.json').write_text(json.dumps(index,indent=2),encoding='utf-8')
    (dest/'command_integrity.json').write_text(json.dumps({
        'manifest':digest(manifest),'index':digest(index),'omissions':omissions
    },ensure_ascii=False,indent=2),encoding='utf-8')
    return index,omissions

def scene_scope(numbers,all_selected=False):
    numbers=sorted(set(numbers))
    ranges=[]
    for n in numbers:
        if ranges and n==ranges[-1][1]+1:ranges[-1][1]=n
        else:ranges.append([n,n])
    text='S'+'+'.join(f'{a:03d}' if a==b else f'{a:03d}-{b:03d}' for a,b in ranges)
    if len(text)>55:text=f'S{numbers[0]:03d}-{numbers[-1]:03d}_{len(numbers)}sc_{digest(numbers)[:8]}'
    return ('ALL_' if all_selected else '')+text

def export_library(c,directory,scenes=None,language='en',ffprobe=None,project_name=None,transfer_budget=None,import_mode='native'):
    """Create one new package, even when exporting the same catalog again."""
    from scene_resolve_capacity import valid_budget,DEFAULT_BUDGET
    transfer_budget=valid_budget(DEFAULT_BUDGET if transfer_budget is None else transfer_budget)
    if import_mode not in ('native','xml'):raise ValueError('Unknown import mode')
    project_name=(project_name or '').strip()
    catalog_name=core.catalog_name(c)
    all_numbers=sorted(s['number'] for s in c['scenes'])
    selected=all_numbers if scenes is None else sorted(set(scenes)&set(all_numbers))
    rows=select_rows(c,selected)
    if not rows:raise core.CatalogError('No takes in selected scenes.')
    exe=ffprobe or sync.executables()[1]
    if not exe:raise core.CatalogError('FFprobe is required for Resolve library export.')
    issues=[];omissions=[];cache={}
    for row in rows:
        for kind in ('video','audio'):
            med=row[kind]
            if not med:continue
            key=core.identity(med['path'])
            if key not in cache:
                try:cache[key]=probe(med['path'],exe)
                except (OSError,ValueError,subprocess.SubprocessError) as err:
                    cache[key]=None;issues.append(f'{med["path"]}: {err}')
            m=cache[key]
            if not m or (kind=='video' and not m['video']) or (kind=='audio' and not m['audio']):
                med['available']=False
                row['category']=5;row['status']='PENDING'
                issues.append(f'{row["id"]}: unavailable {kind} source {med["path"]}')
                continue
            med.update(available=True,path=m['path'],fps=m['fps'],duration=m['duration'],
                       timecode=m['timecode'],channels=sum(int(a.get('channels',0)) for a in m['audio']))
            if m['video'] and tc_frames(m['timecode'],Fraction(m['fps'])) is None:
                omissions.append(f'{m["path"]}: no usable source timecode; Resolve reads original media.')
        if row['video'] and row['audio'] and row['status']=='OK':
            v,a=row['video'],row['audio'];lag=row['offset']
            if min(v.get('duration',0),a.get('duration',0)-lag)<=max(0.,-lag):
                row['status']='PENDING';row['category']=5;issues.append(f'{row["id"]}: no valid overlap')
    lang=0 if language=='it' else 1
    repetitions=Counter((row['scene'],row['shot'],row['subshot_id'],row['category'],kind,core.identity(row[kind]['path']))
        for row in rows for kind in ('video','audio') if row[kind] and row[kind].get('available'))
    # Stable ID includes source fingerprints and placement. Distinct packages never
    # overwrite an existing project bin; repeated execution of one package is audited.
    from uuid import uuid4
    stamp=datetime.now().strftime('%Y-%m-%d_%H%M%S')
    scope=scene_scope(selected,selected==all_numbers and len(selected)>1)
    package_id=uuid4().hex
    root_name=f'{core.safe_component(catalog_name,48)}_Resolve_{scope}_{stamp}_{package_id[:10]}'
    dest=Path(directory)/root_name
    dest.mkdir(parents=True,exist_ok=False)
    root=E.Element('xmeml',version='5');project=x(root,'project');x(project,'name',root_name)
    top=x(project,'children');bins={};originals=set()
    def bin_for(names):
        parent=top;key=()
        for name in names:
            key+=(name,)
            if key not in bins:
                b=x(parent,'bin');x(b,'name',name);bins[key]=x(b,'children')
            parent=bins[key]
        return parent
    labels=set()
    for row in rows:
        label=compact_name(row)
        if label.casefold() in labels:raise core.CatalogError('Duplicate take code: '+label)
        labels.add(label.casefold())
        v,a=row['video'],row['audio']
        row['label']=label
        shot=f'Shot {row["shot"]:03d}'
        if row['subshot']:shot+=' – '+row['subshot']
        # A shot/sub-shot pair with a similar display name remains identifiable by token.
        names=[root_name,f'Scena {row["scene"]:03d}' if lang==0 else f'Scene {row["scene"]:03d}',CATEGORIES[row['category']][lang],shot]
        if any(repetitions[(row['scene'],row['shot'],row['subshot_id'],row['category'],kind,core.identity(row[kind]['path']))]>1
               for kind in ('video','audio') if row[kind] and row[kind].get('available')):
            names.append(f'Take {row["take"]:03d} – {row["id"][:8]}')
        row['bins']=names
        for kind in ('video','audio'):
            med=row[kind]
            if not med or not med.get('available'):continue
            m=cache[core.identity(med['path'])]
            ident='ss-'+row['id']+'-'+kind
            med['alias']=label+('-A' if kind=='audio' and v else '')
            med['original_name']=Path(med['path']).name
            comments=' | '.join([ident,med['path'],*filter(None,row['descriptions']),med.get('notes','')])
            mam_clip(bin_for(names),m,ident,med['alias'],comments)
            okey=(kind,core.identity(med['path']))
            if okey not in originals:
                originals.add(okey)
                mam_clip(bin_for([root_name,'00 – Originali' if lang==0 else '00 – Originals',kind.upper()]),
                    m,'orig-'+digest(okey)[:20],med['original_name'],med['path'])
    if import_mode=='xml':
        E.indent(root,space='  ');E.ElementTree(root).write(dest/'library_mam.xml',encoding='utf-8',xml_declaration=True)
    manifest={'version':APP_VERSION,'root':root_name,'rows':rows,'language':language,'project_name':project_name,
              'catalog_name':catalog_name,'selected_scenes':selected,'package_id':package_id,'transfer_budget':transfer_budget,'import_mode':import_mode,
              'timeline_fps':25,'timeline_resolution':[1920,1080]}
    (dest/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    legacy_index,legacy_omissions=write_commands(dest,manifest) if import_mode=='xml' else ([],[])
    from scene_resolve_autonomous import write_transfer
    command_index=write_transfer(dest,manifest)
    omissions.extend('Legacy fallback only: '+s for s in legacy_omissions)
    (dest/'ffprobe.json').write_text(json.dumps({k:v['raw'] if v else None for k,v in cache.items()},ensure_ascii=False,indent=2),encoding='utf-8')
    counts=Counter(r['category'] for r in rows)
    report=[f'SceneSlate {APP_VERSION} — Resolve library',f'Takes: {len(rows)}',
        *[f'{CATEGORIES[k][lang]}: {n}' for k,n in sorted(counts.items())],
        '', 'Rejected-only angles: '+', '.join(sorted(set(f'S{r["scene"]:02d}-R{shot_code(r)}' for r in rows if r['only_reject']))),
        f'SceneSlate project: {catalog_name}',f'Resolve project: {project_name or "ACTIVE"}',f'Scenes: {selected}',f'Command budget: {transfer_budget} bytes',f'Commands: {len(command_index)}; longest: {max(i["bytes"] for i in command_index)} UTF-8 bytes',
        '', 'EXPORT ERRORS:',*issues,'','METADATA OMISSIONS (not export failures):',*dict.fromkeys(omissions),
        f'Import mode: {import_mode}',
        '', 'Native import creates a new package bin, then verifies all instances before sync. XML mode requires manual MAM import.',
        'Originals read back in native mode; no automatic rollback.',
        'Resolve Free 21.2: real native pilot imported 44 instances and synchronized 11 takes in 23 seconds; all metadata and original readbacks passed. Synthetic Lua input probes through 16 MiB passed on that installation. Full-catalog native performance is not yet measured.',
        'No physical media copied; catalog unchanged.']
    (dest/'export_report.txt').write_text('\n'.join(report)+'\n',encoding='utf-8')
    (dest/'LEGGIMI_README.txt').write_text(NATIVE_INSTRUCTIONS if import_mode=='native' else INSTRUCTIONS,encoding='utf-8')
    return dest,len(rows),issues+omissions

INSTRUCTIONS="""SceneSlate 3.12.2
IT — Usa una copia del progetto attivo; nome Resolve facoltativo, se indicato deve corrispondere.
1. In SceneSlate usa Esporta in DaVinci Resolve. Consigliato: una scena per volta.
   Nel progetto Resolve desiderato importa library_mam.xml dal Media Pool, Import Media from XML.
   Una sola volta; attendi che il bin corrispondente sia visibile prima dei comandi Lua.
2. In Resolve premi F6 e seleziona Lua. In SceneSlate copia il comando di trasferimento.
3. Incolla e premi Invio. Se ci sono più comandi, esegui INIT e DATA in ordine, attendendo SS_INIT_OK / SS_DATA_OK.
   RUN (oppure TRANSFER unico) autorizza scritture soltanto dopo controllo integrità e AUDIT globale.
4. Attendi SS_TRANSFER_END: OK = completato; REVIEW = ciak da verificare; BLOCKED = nessun APPLY iniziato;
   PARTIAL = possibili modifiche parziali. Non rilanciare automaticamente dopo errori o output assente.
5. Salva il rapporto finale una sola volta in SceneSlate; verifica Source Viewer, audio e timeline.
Nessun SIZE separato o copia degli AUDIT. File Transfer_NNN_*.txt autonomi; Lua_NNN_*.txt sono il fallback
experimental.3, da usare solo seguendo il protocollo precedente (SIZE/AUDIT globale prima di APPLY).
Originali e media fisici invariati; sync esistente preservata, nessun rollback automatico.
SS_PROGRESS / SS_SCENE_DONE indicano avanzamento; dopo un errore verifica il progetto,
poi riesegui lo stesso pacchetto: i ciak già completi vengono verificati in sola lettura
e saltati (SS_ALREADY_VERIFIED). Non ripetere l'importazione MAM.
EN — Use a disposable active project; if a destination name is specified it must match. Import library_mam.xml once.
Open Lua Terminal (F6), copy the transfer command, paste and press Enter.
For staged transfers run INIT and each DATA in order; wait for SS_INIT_OK / SS_DATA_OK.
RUN or single TRANSFER checks payload and global audit before writes.
Wait for SS_TRANSFER_END: OK, REVIEW, BLOCKED or PARTIAL. Missing result means unknown outcome.
Save final output once and verify audio/timeline. No separate SIZE or audit copy-back.
Legacy Lua files retained for manual fallback; original media and catalog unchanged.
"""

NATIVE_INSTRUCTIONS="""SceneSlate 3.12.2 — Native Resolve transfer
IT: salva il progetto Resolve desiderato. Apri F6, seleziona Lua, copia il comando dalla guida SceneSlate, incolla ed esegui.
Non importare XML: Lua crea bin e importa media in blocco, poi audit globale, metadati e sincronizzazione.
Se più comandi, attendi SS_INIT_OK / SS_DATA_OK prima del successivo. Attendi SS_TRANSFER_END.
OK: verifica clip/audio. REVIEW: controlla i ciak segnalati. BLOCKED/PARTIAL: fermati e controlla il rapporto.
PARTIAL può indicare importazione incompleta anche con zero ciak sincronizzati. Nessun rollback.
Riapri lo stesso pacchetto per verificare/continuare una libreria completa; se importazione incompleta, non forzare il riuso.
Nuove esportazioni creano nuovi bin; non sostituiscono quelli precedenti.
EN: Save the intended Resolve project, open F6 Lua, copy and run the guided command. No XML import.
Native batch import, global audit, metadata and sync, original readback. Wait for SS_TRANSFER_END.
On BLOCKED/PARTIAL or missing result inspect before retry. Incomplete native bins are not automatically repaired.
No rollback or deletion; a new export creates a new library.
"""
