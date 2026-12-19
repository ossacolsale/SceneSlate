"""Autonomous internal Lua transfer: verified payload, global preflight, one-shot or staged."""
from pathlib import Path
import hashlib
import json
import math
from scene_resolve_lua import COMMON, APPLY
from scene_resolve_native import PREPARE, VERIFY

from scene_resolve_capacity import DEFAULT_BUDGET as MAX_TRANSFER_BYTES, valid_budget

def wire(value):
    """Length-prefixed UTF-8 data, never evaluated as Lua code."""
    if value is None: return 'N'
    if value is True: return 'T'
    if value is False: return 'F'
    if isinstance(value,(int,float)):
        if not math.isfinite(value): raise ValueError('Nonfinite transfer value')
        s=repr(value)
        return 'D'+str(len(s))+':'+s
    if isinstance(value,str):
        return 'S'+str(len(value.encode('utf-8')))+':'+value
    if isinstance(value,list):
        return 'A'+str(len(value))+':'+''.join(wire(v) for v in value)
    if isinstance(value,dict):
        return 'M'+str(len(value))+':'+''.join(wire(k)+wire(v) for k,v in value.items())
    raise TypeError(type(value).__name__)

def checksum(s):
    h=0
    for b in s.encode('utf-8'):
        h=(h*131+b)%2147483647
    return h

DECODER=r'''
local function decode(s)
 local pos=1
 local function count()
  local stop=assert(s:find(":",pos,true),"missing length")
  local raw=s:sub(pos,stop-1)
  assert(raw:match("^%d+$"),"bad length")
  local n=assert(tonumber(raw))
  assert(n<=#s,"length outside payload")
  pos=stop+1
  return n
 end
 local function read(depth)
  assert(depth<20 and pos<=#s,"invalid payload")
  local k=s:sub(pos,pos);pos=pos+1
  if k=="N" then return nil end
  if k=="T" then return true end
  if k=="F" then return false end
  local n=count()
  if k=="S" or k=="D" then
   assert(pos+n-1<=#s,"truncated value")
   local v=s:sub(pos,pos+n-1);pos=pos+n
   if k=="D" then return assert(tonumber(v),"bad number") end
   return v
  end
  local out={}
  if k=="A" then
   for i=1,n do out[i]=read(depth+1) end
  elseif k=="M" then
   for i=1,n do local key=read(depth+1);assert(type(key)=="string","bad key");out[key]=read(depth+1) end
  else error("bad data type") end
  return out
 end
 local result=read(0)
 assert(pos==#s+1,"trailing data")
 return result
end
local function hash(s)
 local h=0
 for i=1,#s do h=(h*131+s:byte(i))%2147483647 end
 return h
end
'''

# Retain the proven synchronization algorithms. Replace only the old batch
# orchestration after run(), which previously preflighted a subset of rows.
ENGINE=COMMON+APPLY.split('local ready,fail={},0',1)[0]
ORCHESTRATION=r'''
local function already_complete(z)
 local row,v,a=z.row,z.v,z.a
 if row.v and row.v.p and not v then return false end
 if row.a and row.a.p and not a then return false end
 if v and not meta_ok(v,row.v,row) then return false end
 if a and not meta_ok(a,row.a,row) then return false end
 if row.state~="OK" or not v or not a then return true end
 local vf=assert(fps(v),"source FPS missing")
 assert(math.abs(vf-num(row.v.r))<.005,"source FPS mismatch")
 local raw=num(prop(v,"Audio Offset"))
 return attached(v,row.a) and raw and math.abs((raw/vf-row.o)*1000)<=500/vf+1e-7
    and num(prop(v,"Audio Ch"))==row.v.ch+row.a.ch
end
local ready,targets,labels={}, {}, {}
local function target_key(row,m)
 local parts={}
 for _,n in ipairs(row.b) do parts[#parts+1]=#n..":"..n end
 local path=norm(m.p)
 return table.concat(parts)..":"..#path..":"..path
end
for _,row in ipairs(rows) do
 assert(not labels[row.n],"duplicate take")
 labels[row.n]=true
 for _,m in pairs({v=row.v,a=row.a}) do
  if m.p then
   local key=target_key(row,m)
   assert(not targets[key],"duplicate target occurrence "..row.n)
   targets[key]=true
  end
 end
 local z=preflight(row)
 ready[#ready+1]=z
 print("SS|"..token.."|AUDIT|"..row.n.."|"..z.vs.."|"..z.as.."|"..uid(z.v).."|"..uid(z.a))
end
assert(#ready==expected_rows,"incomplete audit")
print("SS_AUDIT_OK|"..token.."|"..#ready)
local root_id=uid(root)
assert(root_id~="","project root identity unavailable")
print("SS_PROJECT|"..token.."|"..project_name.."|"..root_id)
local function same_project()
 local current=call(call(resolve,"GetProjectManager"),"GetCurrentProject")
 return current and call(current,"GetName")==project_name and uid(call(call(current,"GetMediaPool"),"GetRootFolder"))==root_id
end
local previous=call(mp,"GetCurrentFolder")
for index,z in ipairs(ready) do
 local identity_ok,same=pcall(same_project)
 if not identity_ok or not same then failure="project changed";break end
 print("SS_PROGRESS|"..token.."|"..index.."|"..expected_rows.."|"..z.row.n)
 local read_ok,done=pcall(already_complete,z)
 if not read_ok then
  failure=tostring(done)
  print("SS_ERROR|"..token.."|"..z.row.n.."|"..failure)
  break
 end
 if done then
  print("SS_ALREADY_VERIFIED|"..token.."|"..z.row.n)
 else
  attempted=attempted+1
  local ok,good=pcall(run,z)
  if not ok or not good then
   failure=tostring(ok and "readback failed" or good)
   print("SS_ERROR|"..token.."|"..z.row.n.."|"..failure)
   break
  end
 end
 completed=completed+1
 if z.row.state~="OK" and z.row.state~="SINGLE" then reviews=reviews+1 end
 if not ready[index+1] or ready[index+1].row.s~=z.row.s then
  print("SS_SCENE_DONE|"..token.."|"..z.row.s.."|"..completed)
 end
end
local identity_ok,same=pcall(same_project)
if not identity_ok or not same then failure=failure or "project changed" end
if previous and identity_ok and same then
 local restored,ok=pcall(call,mp,"SetCurrentFolder",previous)
 if not restored or ok~=true then failure="current folder restore failed" end
end
assert(not failure,failure)
'''

def transfer_blocks(manifest,max_bytes=None):
    from scene_resolve_library import console_row,lua_literal,one_line,digest
    if max_bytes is None:max_bytes=valid_budget(manifest.get('transfer_budget',MAX_TRANSFER_BYTES))
    if max_bytes<1: raise ValueError('Invalid transfer budget')
    rows=[console_row(r) for r in manifest['rows']]
    if not rows: raise ValueError('Empty transfer')
    payload=wire(dict(project=manifest['project_name'],root=manifest['root'],
        originals='00 – Originali' if manifest['language']=='it' else '00 – Originals',rows=rows))
    token=digest(manifest)[:24]
    meta=('local token='+lua_literal(token)+';local expected_rows='+str(len(rows))+
          ';local expected_bytes='+str(len(payload.encode('utf-8')))+';local expected_hash='+str(checksum(payload))+';')
    mode=manifest.get('import_mode','xml')
    if mode not in ('native','xml'):raise ValueError('Unknown import mode')
    engine=ENGINE
    orchestration=ORCHESTRATION
    if mode=='native':
        engine=engine.replace('local lib,ids,paths=nil,{},{}',PREPARE+'\nlocal lib,ids,paths=nil,{},{ }',1)
        orchestration=orchestration.replace('assert(not failure,failure)',VERIFY+'\nassert(not failure,failure)',1)
    runner=one_line(meta+DECODER+r'''
local function execute(payload)
 local attempted,completed,reviews,failure=0,0,0,nil
'''+(' local native_changed=false\n' if mode=='native' else '')+r'''
 local ok,err=pcall(function()
  assert(#payload==expected_bytes and hash(payload)==expected_hash,"payload integrity failed")
  local data=decode(payload)
  local project_name,root_name,originals_name,rows=data.project,data.root,data.originals,data.rows
  assert(type(rows)=="table" and #rows==expected_rows,"row count mismatch")
  local block=1
'''+engine+orchestration+r'''
 end)
 if not ok then print("SS_TRANSFER_ERROR|"..token.."|"..tostring(err)) end
 local status=not ok and (attempted>0 and "PARTIAL" or "BLOCKED") or (reviews>0 and "REVIEW" or "OK")
'''+(' if not ok and native_changed then status="PARTIAL" end\n' if mode=='native' else '')+r'''
 print("SS_TRANSFER_END|"..token.."|"..status.."|"..completed.."|"..expected_rows.."|"..attempted.."|"..reviews)
end
''')
    def length(s): return len(s.encode('utf-8'))
    def block(phase,cmd,n=0):
        assert length(cmd)<=max_bytes
        return dict(phase=phase,rows=n,command=cmd)
    single='do SceneSlateTransfer=nil;'+runner+';execute('+lua_literal(payload)+') end'
    if length(single)<=max_bytes:
        return [block('TRANSFER',single,len(rows))]
    # A new bootstrap clears any previous incomplete transfer. Data commands are
    # strictly ordered; the final command consumes the session before execution.
    # Split by Python characters, not bytes, so no UTF-8 character is broken.
    literal=lua_literal(token)
    def data_cmd(seq,chunk):
        return ('do local s=SceneSlateTransfer;assert(s and s.token=='+literal+
                ',"wrong or missing transfer");if s.next~='+str(seq)+
                ' then SceneSlateTransfer=nil;error("wrong data sequence") end;local part='+lua_literal(chunk)+
                ';s.parts[#s.parts+1]=part;s.next=s.next+1;print("SS_DATA_OK|"..s.token.."|'+str(seq)+'") end')
    chunks=[];start=0
    while start<len(payload):
        lo,hi=start+1,min(len(payload),start+max_bytes);best=start
        while lo<=hi:
            mid=(lo+hi)//2
            if length(data_cmd(len(chunks)+1,payload[start:mid]))<=max_bytes:
                best=mid;lo=mid+1
            else: hi=mid-1
        if best==start: raise ValueError('Transfer budget too small for data')
        chunks.append(payload[start:best]);start=best
    boot=('do SceneSlateTransfer=nil;'+runner+';SceneSlateTransfer={token=token,next=1,parts={},execute=execute};print("SS_INIT_OK|"..token) end')
    final=('do local s=SceneSlateTransfer;assert(s and s.token=='+literal+
           ',"wrong or missing transfer");SceneSlateTransfer=nil;assert(s.next=='+str(len(chunks)+1)+
           ',"incomplete transfer");s.execute(table.concat(s.parts)) end')
    if length(boot)>max_bytes or length(final)>max_bytes:
        raise ValueError('Transfer budget too small for engine; increase the Lua budget or use XML compatibility')
    return [block('INIT',boot)]+[block('DATA',data_cmd(i,c)) for i,c in enumerate(chunks,1)]+[block('RUN',final,len(rows))]

def write_transfer(path,manifest):
    from scene_resolve_library import digest
    path=Path(path)
    blocks=transfer_blocks(manifest)
    index=[]
    for i,b in enumerate(blocks,1):
        name=f'Transfer_{i:03d}_{b["phase"]}.txt'
        data=b['command'].encode('utf-8')
        (path/name).write_bytes(data+b'\n')
        index.append(dict(file=name,phase=b['phase'],rows=b['rows'],bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    (path/'transfer_index.json').write_text(json.dumps(dict(manifest=digest(manifest),commands=index),indent=2),encoding='utf-8')
    return index

def load_transfer(path):
    from scene_resolve_library import APP_VERSION,digest
    path=Path(path)
    manifest=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('version') not in (APP_VERSION,'3.12.2','3.12.1','3.12.1-experimental.5'): raise ValueError('Re-export with the current SceneSlate version.')
    index=json.loads((path/'transfer_index.json').read_text(encoding='utf-8'))
    expected=transfer_blocks(manifest)
    if index['manifest']!=digest(manifest) or len(index['commands'])!=len(expected):
        raise ValueError('Incomplete or changed transfer package')
    out=[]
    for i,(item,b) in enumerate(zip(index['commands'],expected),1):
        name=f'Transfer_{i:03d}_{b["phase"]}.txt'
        data=b['command'].encode('utf-8')
        if item!=dict(file=name,phase=b['phase'],rows=b['rows'],bytes=len(data),sha256=hashlib.sha256(data).hexdigest()):
            raise ValueError('Transfer index mismatch')
        if (path/name).read_bytes()!=data+b'\n': raise ValueError('Transfer command changed')
        out.append((item,b['command']))
    return manifest,out
