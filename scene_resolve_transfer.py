"""Fail-closed validation of manually captured Resolve console output."""
from pathlib import Path
import hashlib
import json
import re
from scene_resolve_library import APP_VERSION, digest, command_blocks

def load_package(path):
    path=Path(path)
    manifest=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    index=json.loads((path/'lua_commands.json').read_text(encoding='utf-8'))
    if manifest.get('version') not in (APP_VERSION, '3.12.2'):
        raise ValueError('Re-export with the current experimental version; old Lua is unsafe.')
    integrity=json.loads((path/'command_integrity.json').read_text(encoding='utf-8'))
    if integrity['manifest']!=digest(manifest) or integrity['index']!=digest(index):
        raise ValueError('Manifest or command index changed.')
    expected,omissions=command_blocks(manifest)
    if omissions or integrity['omissions']:
        raise ValueError('Incomplete command export: review export_report.txt.')
    if len(expected)!=len(index):
        raise ValueError('Incomplete command sequence.')
    commands=[]
    for n,(item,block) in enumerate(zip(index,expected),1):
        name=f'Lua_{n:03d}_{block["phase"]}.txt'
        if item['file']!=name or item['phase']!=block['phase'] or item['rows']!=block['rows'] or item['labels']!=block['labels']:
            raise ValueError('Command index mismatch.')
        cmd=(path/name).read_text(encoding='utf-8').rstrip('\r\n')
        data=cmd.encode('utf-8')
        if cmd!=block['command'] or len(data)!=item['bytes'] or hashlib.sha256(data).hexdigest()!=item['sha256']:
            raise ValueError('Command content mismatch.')
        commands.append((item,cmd))
    return manifest,commands

def records(output):
    # Resolve can concatenate the first two printed fields, e.g. SS4 or SS_END4.
    for line in output.splitlines():
        line=line.strip()
        m=re.match(r'^(SS_END|SS)\s*(\d+)\s+(.*)$',line)
        if m:
            yield m[1],int(m[2]),m[3].split()

def validate_audit(output,commands):
    """Require one complete run, all expected labels, and globally distinct IDs."""
    expected={i:item for i,(item,_) in enumerate(commands,1) if item['phase'] in ('SIZE','AUDIT')}
    endings=set()
    seen=set()
    ids=set()
    current=1
    for kind,n,fields in records(output):
        if n not in expected or n!=current:
            raise ValueError('Unexpected, duplicate or out-of-order audit record.')
        item=expected[n]
        if kind=='SS_END':
            if item['phase']=='SIZE':
                cmd=commands[n-1][1]
                length=cmd.count('x') # probe payload is all x
                # count only the literal payload (the fixed suffix has no x).
                if fields!=['SIZE_OK',str(length)]:
                    raise ValueError('SIZE probe failed.')
            elif fields!=['AUDIT',str(item['rows']),'0'] or {label for block,label in seen if block==n}!=set(item['labels']):
                raise ValueError('Audit incomplete or blocked.')
            endings.add(n)
            current+=1
            continue
        if item['phase']!='AUDIT' or len(fields)<4 or fields[1]!='AUDIT':
            raise ValueError('Unexpected audit row.')
        label,_,vs,as_=fields[:4]
        if label not in item['labels'] or (n,label) in seen:
            raise ValueError('Unexpected or duplicate take.')
        seen.add((n,label))
        statuses=(vs,as_)
        if any(s not in ('FOUND','MISSING','SINGLE','UNAVAILABLE') for s in statuses):
            raise ValueError('Unexpected occurrence status.')
        # Empty IDs are suppressed by whitespace splitting.
        found=fields[4:]
        if len(found)!=statuses.count('FOUND'):
            raise ValueError('Missing or unexpected ID.')
        for ident in found:
            if ident in ids: raise ValueError('Shared occurrence ID across audit blocks.')
            ids.add(ident)
    if endings!=set(expected):
        raise ValueError('Missing SIZE/AUDIT completion.')
    return len(seen),len(ids)
