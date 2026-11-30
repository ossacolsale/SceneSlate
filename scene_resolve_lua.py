"""Self-contained console commands. No host filesystem, debug, package or OS API."""
COMMON=r'''
local function call(o,k,...)
 if not o then return nil end
 local ok,v=pcall(function(...) return o[k](o,...) end,...)
 if ok then return v end
end
local function prop(o,k) return tostring(call(o,"GetClipProperty",k) or "") end
local function uid(o) return tostring(call(o,"GetUniqueId") or "") end
local function norm(s)
 s=tostring(s or ""):gsub("\\","/"):gsub("/+","/")
 if s:match("^%a:/") then s=s:lower() end
 return s
end
local function clips(f) return call(f,"GetClipList") or {} end
local function kids(f) return call(f,"GetSubFolderList") or {} end
local function child(f,n)
 local hit
 for _,b in pairs(kids(f)) do if call(b,"GetName")==n then assert(not hit,"ambiguous bin "..n);hit=b end end
 return hit
end
local p=call(call(resolve,"GetProjectManager"),"GetCurrentProject")
assert(p and call(p,"GetName")==project_name,"WRONG PROJECT: expected "..project_name)
local mp=call(p,"GetMediaPool")
local root=assert(call(mp,"GetRootFolder"),"Media Pool unavailable")
local lib,ids,paths=nil,{},{}
local function walk(f)
 if call(f,"GetName")==root_name then
  for _,b in pairs(kids(f)) do if tostring(call(b,"GetName")):match("^Scen[ae] %d+") then assert(not lib or lib==f,"duplicate library");lib=f end end
 end
 for _,i in pairs(clips(f)) do
  local k=uid(i)
  if k~="" then ids[k]=(ids[k] or 0)+1 end
  local path=norm(prop(i,"File Path"))
  local name=path:match("([^/]+)$")
  if name then paths[name]=paths[name] or {};paths[name][path]=true end
 end
 for _,b in pairs(kids(f)) do walk(b) end
end
walk(root)
assert(lib,"library not found; import MAM once")
local function folder(row,create)
 local f=lib
 for _,n in ipairs(row.b) do
  local g=child(f,n)
  if not g and create then g=call(mp,"AddSubFolder",f,n) end
  if not g then return nil end
  f=g
 end
 return f
end
local function lookup(f,m)
 if not m then return nil,"SINGLE" end
 if not m.p then return nil,"UNAVAILABLE" end
 local found
 for _,i in pairs(clips(f)) do
  if norm(prop(i,"File Path"))==norm(m.p) then
   assert(not found,"ambiguous path "..m.p);found=i
  end
 end
 if not found then return nil,"MISSING" end
 assert(uid(found)~="" and ids[uid(found)]==1,"shared or missing ID "..m.p)
 return found,"FOUND"
end
local function original(m)
 if not m or not m.p then return nil end
 local f=child(lib,originals_name)
 f=f and child(f,m.k)
 local i=lookup(f,m)
 return i
end
local function verify_source(i,m)
 assert(norm(prop(i,"File Path"))==norm(m.p),"path changed")
 assert(prop(i,"File Name")==m.f,"file name mismatch")
 if m.tc and m.tc~="" then assert(prop(i,"Start TC")==m.tc,"timecode mismatch") end
end
local claimed={}
local function preflight(row)
 local f=folder(row,false)
 local v,vs=lookup(f,row.v)
 local a,as=lookup(f,row.a)
 for _,z in ipairs({{v,row.v},{a,row.a}}) do
  local i,m=z[1],z[2]
  if m and m.p then
   local o=assert(original(m),"original missing "..m.p)
   verify_source(o,m)
   if i then
    verify_source(i,m)
    local k=uid(i)
    assert(k~=uid(o) and not claimed[k],"reused occurrence ID "..k)
    claimed[k]=true
   end
  end
 end
 return {row=row,f=f,v=v,a=a,vs=vs,as=as}
end
'''
AUDIT=r'''
local failures=0
for _,row in ipairs(rows) do
 local ok,z=pcall(preflight,row)
 if ok then print("SS",block,row.n,"AUDIT",z.vs,z.as,uid(z.v),uid(z.a))
 else failures=failures+1;print("SS",block,row.n,"BLOCKED",z) end
end
print("SS_END",block,"AUDIT",#rows,failures)
'''
APPLY=r'''
local function num(s)
 local a,b=tostring(s):match("^(%d+)/(%d+)$")
 if a and tonumber(b)>0 then return tonumber(a)/tonumber(b) end
 return tonumber((tostring(s):gsub(",",".")))
end
local function fps(i)
 local f=num(prop(i,"FPS"))
 if f==23.976 or f==23.98 then return 24000/1001 end
 if f==29.97 then return 30000/1001 end
 if f==59.94 then return 60000/1001 end
 return f and f>0 and f or nil
end
local function nonempty(s) return s~="" and s~="None" and s~="N/A" and s~="-" end
local function nearest(n) return n>=0 and math.floor(n+.5) or math.ceil(n-.5) end
local function import(f,m)
 assert(not lookup(f,m),"not a missing occurrence")
 assert(call(mp,"SetCurrentFolder",f)==true,"cannot select target bin")
 local result=call(mp,"ImportMedia",{m.p}) or {}
 local fresh
 for _,i in pairs(result) do
  local k=uid(i)
  if k~="" and not ids[k] and norm(prop(i,"File Path"))==norm(m.p) then assert(not fresh,"multiple imported IDs");fresh=i end
 end
 assert(fresh,"no independent reimport")
 local k=uid(fresh)
 ids[k]=1
 local i=lookup(f,m)
 assert(i and uid(i)==k,"reimport not in target bin")
 verify_source(i,m)
 return i
end
local function metadata(i,m,row)
 local name=m.n
 local values={Scene=row.s,Shot=row.h,Take=row.t,Description=row.d,Comments=m.c}
 if prop(i,"Clip Name")~=name then call(i,"SetName",name) end
 for k,v in pairs(values) do if tostring(call(i,"GetMetadata",k) or "")~=v then call(i,"SetMetadata",k,v) end end
 if m.q=="B" or m.q=="R" then
  local c=m.q=="B" and "Green" or "Yellow"
  if call(i,"GetClipColor")~=c then call(i,"SetClipColor",c) end
 elseif m.q=="S" then
  local flags=call(i,"GetFlagList")
  if type(flags)=="table" then
   local found=false
   for _,v in pairs(flags) do if v=="Red" then found=true end end
   if not found then call(i,"AddFlag","Red") end
  else
   print("SS",block,row.n,"FLAG_READBACK_UNAVAILABLE")
  end
 end
end
local function meta_ok(i,m,row)
 verify_source(i,m)
 if prop(i,"Clip Name")~=m.n then return false end
 for k,v in pairs({Scene=row.s,Shot=row.h,Take=row.t,Description=row.d,Comments=m.c}) do
  if tostring(call(i,"GetMetadata",k) or "")~=v then return false end
 end
 if m.q=="B" then return call(i,"GetClipColor")=="Green" end
 if m.q=="R" then return call(i,"GetClipColor")=="Yellow" end
 if m.q=="S" then for _,v in pairs(call(i,"GetFlagList") or {}) do if v=="Red" then return true end end;return false end
 return true
end
local function attached(v,m)
 local raw=prop(v,"Synced Audio")
 if not nonempty(raw) then return false end
 if norm(raw)==norm(m.p) then return true end
 local name=norm(m.p):match("([^/]+)$")
 if norm(raw)~=name and raw~=m.n then return false end
 local seen=paths[name] or {}
 local count=0
 for _ in pairs(seen) do count=count+1 end
 return count==1 and seen[norm(m.p)]==true
end
local function opts(mode)
 assert(mode and resolve.AUDIO_SYNC_MODE and resolve.AUDIO_SYNC_CHANNEL_NUMBER and resolve.AUDIO_SYNC_RETAIN_EMBEDDED_AUDIO and resolve.AUDIO_SYNC_RETAIN_VIDEO_METADATA,"sync constants unavailable")
 return {[resolve.AUDIO_SYNC_MODE]=mode,[resolve.AUDIO_SYNC_CHANNEL_NUMBER]=1,[resolve.AUDIO_SYNC_RETAIN_EMBEDDED_AUDIO]=true,[resolve.AUDIO_SYNC_RETAIN_VIDEO_METADATA]=true}
end
local function marker(row,v,a,vf)
 local vm,am=call(v,"GetMarkers"),call(a,"GetMarkers")
 assert(type(vm)=="table" and type(am)=="table" and not next(vm) and not next(am),"existing markers or API unavailable")
 local af=fps(a) or 25
 local rounded=nearest(row.o*vf)/vf
 local vi,ai,best
 local first=math.ceil(math.max(0,-rounded)*vf-1e-8)
 for i=first,first+100 do
  local j=nearest((i/vf+rounded)*af)
  local error=math.abs(j/af-i/vf-rounded)
  if j>=0 and i/vf<row.v.d and j/af<row.a.d and i<(num(prop(v,"Frames")) or math.huge) and j<(num(prop(a,"Frames")) or math.huge) and (not best or error<best) then vi,ai,best=i,j,error end
 end
 assert(best and best<1e-7,"no valid exact rounded marker pair")
 local token="SS-"..row.id
 local function remove(i,f)
  local m=call(i,"GetMarkers") or {}
  if m[f] and m[f].customData==token then call(i,"DeleteMarkerAtFrame",f) end
  m=call(i,"GetMarkers") or {}
  return not m[f]
 end
 local settings=opts(resolve.AUDIO_SYNC_MARKER)
 local ok=call(v,"AddMarker",vi,"Blue",token,"SceneSlate",1,token)==true
 if ok then ok=call(a,"AddMarker",ai,"Blue",token,"SceneSlate",1,token)==true end
 local result=false
 if ok then result=call(mp,"AutoSyncAudio",{v,a},settings)==true end
 local rv,ra=remove(v,vi),remove(a,ai)
 assert(rv and ra,"temporary marker cleanup not confirmed")
 print("SS",block,row.n,"MARKER_TARGET",rounded,"RESIDUAL_MS",(rounded-row.o)*1000,"API",result)
end
local function run(z)
 local row,v,a,f=z.row,z.v,z.a,z.f
 if (row.v and row.v.p) or (row.a and row.a.p) then f=f or assert(folder(row,true),"cannot create bin") end
 if row.v and row.v.p and not v then v=import(f,row.v) end
 if row.a and row.a.p and not a then a=import(f,row.a) end
 if v then metadata(v,row.v,row) end
 if a then metadata(a,row.a,row) end
 if row.state~="OK" or not v or not a then
  local ok=(not v or meta_ok(v,row.v,row)) and (not a or meta_ok(a,row.a,row))
  print("SS",block,row.n,row.state=="SINGLE" and "SINGLE" or "REVIEW",ok and "META_OK" or "META_REVIEW",uid(v),uid(a));return ok and row.state=="SINGLE"
 end
 local vf=assert(fps(v),"source FPS missing")
 assert(math.abs(vf-num(row.v.r))<.005,"source FPS mismatch")
 local function result()
  local raw=num(prop(v,"Audio Offset"))
  local err=raw and (raw/vf-row.o)*1000
  local good=attached(v,row.a) and err and math.abs(err)<=500/vf+1e-7 and num(prop(v,"Audio Ch"))==row.v.ch+row.a.ch
  return good,err
 end
 local function emit(status)
  local good,err=result()
  local meta=meta_ok(v,row.v,row) and meta_ok(a,row.a,row)
  print("SS",block,row.n,status,good and "SYNC_OK" or "SYNC_REVIEW",meta and "META_OK" or "META_REVIEW",uid(v),uid(a),prop(v,"Synced Audio"),prop(v,"Audio Ch"),err or "UNKNOWN",prop(v,"Start TC"))
  return good and meta
 end
 if nonempty(prop(v,"Synced Audio")) then return emit("EXISTING_PRESERVED") end
 assert(num(prop(v,"Audio Ch"))==row.v.ch,"unexpected initial channel count")
 local diag=child(lib,"99 – Sync diagnostics")
 local q=diag and child(diag,row.id)
 if not row.manual and not q then
  local ok=call(mp,"AutoSyncAudio",{v,a},opts(resolve.AUDIO_SYNC_WAVEFORM))
  if result() then return emit("WAVEFORM") end
  print("SS",block,row.n,"WAVEFORM_OUTSIDE",ok,prop(v,"Audio Offset"))
  if nonempty(prop(v,"Synced Audio")) or num(prop(v,"Audio Ch"))~=row.v.ch then
   diag=diag or assert(call(mp,"AddSubFolder",lib,"99 – Sync diagnostics"))
   q=assert(call(mp,"AddSubFolder",diag,row.id))
   local old=uid(v)
   assert(call(mp,"MoveClips",{v},q)==true,"cannot quarantine waveform")
   local moved=lookup(q,row.v)
   assert(moved and uid(moved)==old and not lookup(f,row.v),"quarantine not confirmed")
   v=import(f,row.v)
   assert(uid(v)~=old and not nonempty(prop(v,"Synced Audio")) and num(prop(v,"Audio Ch"))==row.v.ch,"fresh clip not independent")
   assert(math.abs((fps(v) or 0)-vf)<.005,"fresh FPS mismatch")
   metadata(v,row.v,row)
  end
 end
 marker(row,v,a,vf)
 return emit("MARKER")
end
local ready,fail={},0
for _,row in ipairs(rows) do
 local ok,z=pcall(preflight,row)
 if ok then ready[#ready+1]=z else fail=fail+1;print("SS",block,row.n,"BLOCKED",z) end
end
if fail>0 then print("SS_END",block,"BLOCKED",#rows,fail);return end
local previous=call(mp,"GetCurrentFolder")
for _,z in ipairs(ready) do
 local ok,err=pcall(run,z)
 if not ok then fail=fail+1;print("SS",block,z.row.n,"ERROR",err) elseif not err then fail=fail+1 end
end
if previous then call(mp,"SetCurrentFolder",previous) end
print("SS_END",block,"APPLY",#rows,fail)
'''
