"""Pure helpers for the Resolve handoff UI; independent of Tk and Resolve."""
import re
import scene_core as core
import scene_sync as sync

def scene_counts(catalog):
    counts={s['number']:[0,0,0] for s in catalog['scenes']}
    for scene,shot,sub,container in core.iter_containers(catalog):
        for take in container['takes']:
            v,a=take.get('video'),take.get('audio')
            if not (v or a):continue
            row=counts[scene['number']]
            row[0]+=1
            if v and a:
                row[1]+=1
                if sync.effective_status(take)!='OK':row[2]+=1
    return {n:tuple(v) for n,v in counts.items()}

def select_scope(counts,scope,single,selected):
    eligible={n for n,v in counts.items() if v[0]}
    if scope=='one':return [single] if single in eligible else []
    if scope=='some':return sorted(eligible.intersection(selected))
    if scope=='all':return sorted(eligible)
    raise ValueError('Unknown export scope')

def budget_text(size):
    return f'{size/1048576:.2f} MiB' if size>=1048576 else f'{size/1024:.1f} KiB'

def expected_ack(phase,token,index):
    if phase=='INIT':return f'SS_INIT_OK|{token}'
    if phase=='DATA':return f'SS_DATA_OK|{token}|{index}'
    return None

def parse_transfer_result(text,token,expected,native=False):
    pattern=r'SS_TRANSFER_END\|([a-f0-9]{24})\|(OK|REVIEW|BLOCKED|PARTIAL)\|(\d+)\|(\d+)\|(\d+)\|(\d+)'
    m=re.fullmatch(pattern,text.strip())
    if not m or m[1]!=token:raise ValueError('Final response does not match this package.')
    status=m[2];completed,total,attempted,reviews=map(int,m.groups()[2:])
    if total!=expected or not (0<=reviews<=completed<=total and 0<=attempted<=total and attempted<=completed+1):
        raise ValueError('Invalid transfer counts.')
    if status in ('OK','REVIEW') and completed!=total:raise ValueError('Invalid transfer counts.')
    if status=='OK' and reviews or status=='REVIEW' and not reviews or status=='BLOCKED' and attempted or status=='PARTIAL' and not attempted and not native:
        raise ValueError('Invalid transfer counts.')
    return dict(status=status,completed=completed,expected=total,attempted=attempted,reviews=reviews)
