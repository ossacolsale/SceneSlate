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

APP_VERSION='3.12.0-experimental.3'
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
    if not project.strip():raise ValueError('Resolve project name is required.')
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

def export_library(c,directory,scenes=None,language='en',ffprobe=None,project_name=None):
    """Create one new package, even when exporting the same catalog again."""
    project_name=(project_name if project_name is not None else c.get('name','')).strip()
    if not project_name:raise core.CatalogError('Resolve project name is required.')
    rows=select_rows(c,scenes)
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
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    root_name='SceneSlate 3.12 – '+stamp
    dest=Path(directory)/('Resolve_Library_'+stamp)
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
    E.indent(root,space='  ');E.ElementTree(root).write(dest/'library_mam.xml',encoding='utf-8',xml_declaration=True)
    manifest={'version':APP_VERSION,'root':root_name,'rows':rows,'language':language,'project_name':project_name,
              'timeline_fps':25,'timeline_resolution':[1920,1080]}
    (dest/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    command_index,command_omissions=write_commands(dest,manifest)
    issues.extend(command_omissions)
    (dest/'ffprobe.json').write_text(json.dumps({k:v['raw'] if v else None for k,v in cache.items()},ensure_ascii=False,indent=2),encoding='utf-8')
    counts=Counter(r['category'] for r in rows)
    report=[f'SceneSlate {APP_VERSION} — Resolve library',f'Takes: {len(rows)}',
        *[f'{CATEGORIES[k][lang]}: {n}' for k,n in sorted(counts.items())],
        '', 'Rejected-only angles: '+', '.join(sorted(set(f'S{r["scene"]:02d}-R{shot_code(r)}' for r in rows if r['only_reject']))),
        f'Resolve project: {project_name}',f'Commands: {len(command_index)}; longest: {max(i["bytes"] for i in command_index)} UTF-8 bytes',
        '', 'EXPORT ERRORS:',*issues,'','METADATA OMISSIONS (not export failures):',*dict.fromkeys(omissions),
        '', 'Reports 08–10: MAM, native waveform/marker, sign/units at 25 fps, distinct IDs, SetName, metadata and colors verified on samples. Terminal size/write scaling and full-catalog automation pending.',
        'No physical media copied; catalog unchanged.']
    (dest/'export_report.txt').write_text('\n'.join(report)+'\n',encoding='utf-8')
    (dest/'LEGGIMI_README.txt').write_text(INSTRUCTIONS,encoding='utf-8')
    return dest,len(rows),issues+omissions

INSTRUCTIONS="""SceneSlate 3.12.0 experimental.3
IT — Usa una copia del progetto temporaneo con il nome esatto indicato nel manifest.
1. Importa library_mam.xml dal menu contestuale del Media Pool, Import Media from XML.
   Non importare lo stesso pacchetto due volte.
2. In SceneSlate apri i comandi Lua dell'esportazione; in Resolve premi F6, seleziona Lua.
3. Copia il comando SIZE, incollalo nel Terminale e premi Invio. Deve comparire SS_END SIZE_OK.
   La prova di sola lettura verifica la lunghezza, non certifica la scrittura in serie.
4. Copia i blocchi AUDIT in ordine. Incolla il rapporto completo in SceneSlate e convalida
   gli AUDIT globalmente prima di sbloccare APPLY; se BLOCKED fermati.
   MISSING indica una possibile reimportazione indipendente (solo con originale verificato).
5. Copia i blocchi APPLY in ordine; attendi SS_END APPLY prima del successivo.
   SYNC_REVIEW, META_REVIEW o ERROR richiedono controllo. Nessun comando modifica il progetto sbagliato.
6. Copia l'output del Terminale nel riquadro di SceneSlate e salvalo come sync_report_*.txt.
   I comandi sono anche disponibili nei file Lua_NNN_*.txt, una sola riga ciascuno.
7. Salva il progetto Resolve; verifica Source Viewer, In/Out, F9/F10, audio camera e WAV.
   Gli inserti precedenti alla sincronizzazione non acquisiscono automaticamente l'audio aggiunto.
Una sincronizzazione esistente non viene ripetuta; eventuali differenze vengono segnalate.
Il fallback su una waveform appena fallita conserva il tentativo in Sync diagnostics e reimporta
un item indipendente per i marker. Non cancellare i marker utente. Verifica il fallback nel progetto di prova.
EN — Use a copy of the test project with the exact project name in the manifest.
Import library_mam.xml via Media Pool > Import Media from XML. Import once.
Open the Lua commands in SceneSlate, F6 Terminal in Resolve, select Lua.
Paste SIZE first, press Enter, check SS_END SIZE_OK. This probes length, not write scaling.
Paste AUDIT blocks, check SS_END AUDIT and IDs, stop on BLOCKED. MISSING may be recovered
by an independent import only if the original is verified. Paste APPLY blocks in order;
wait for SS_END APPLY, stop on any nonzero failures, SYNC_REVIEW/META_REVIEW/ERROR.
Validate the complete SIZE/AUDIT output in SceneSlate before unlocking APPLY.
Windows UI Automation diagnostic is read-only; automatic writes are not enabled.
Commands are also stored in Lua_NNN_*.txt, one physical line each.
Save Resolve and verify Source Viewer, In/Out, F9/F10 and both audio sources.
Existing sync is preserved. Wrong new waveform attachments are quarantined; fresh items use markers.
Full-catalog execution and fallback still need real validation. Original files and catalog unchanged.
"""
