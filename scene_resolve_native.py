"""Native Media Pool preparation, executed before the existing global audit.
No filesystem access, deletion, or modification of pre-existing unrelated clips.
"""
PREPARE=r'''
local native_originals={}
local native_rootid=uid(root)
local function native_same()
 local p2=call(call(resolve,"GetProjectManager"),"GetCurrentProject")
 return p2 and call(p2,"GetName")==actual_project and uid(call(call(p2,"GetMediaPool"),"GetRootFolder"))==native_rootid
end
local function native_snapshot(i)
 local t={}
 for _,k in ipairs({"File Path","File Name","Clip Name","Start TC","Audio Ch","Synced Audio","Audio Offset"}) do t[#t+1]=prop(i,k) end
 for _,k in ipairs({"Scene","Shot","Take","Description","Comments"}) do t[#t+1]=tostring(call(i,"GetMetadata",k) or "") end
 t[#t+1]=tostring(call(i,"GetClipColor") or "")
 local flags=list(call(i,"GetFlagList"),"GetFlagList","string");table.sort(flags);t[#t+1]=table.concat(flags,"|")
 return t
end
local function native_verify(i,m,pristine)
 assert(norm(prop(i,"File Path"))==norm(m.p),"native source path mismatch")
 assert(source_name(prop(i,"File Name"),m.p)==source_name(m.f,m.p),"native filename mismatch")
 if m.tc and m.tc~="" then assert(prop(i,"Start TC")==m.tc,"native timecode mismatch") end
 if pristine then
  local ch=prop(i,"Audio Ch")
  assert(tonumber(ch)==m.ch or (m.ch==0 and ch==""),"native initial channels mismatch")
  local a=prop(i,"Synced Audio");assert(a=="" or a=="None" or a=="N/A" or a=="-","native source already synced")
 end
end
local function native_prepare()
 assert(native_rootid~="" and native_same(),"project identity unavailable")
 local package,global_ids=nil,{}
 local function scan(f,depth)
  if call(f,"GetName")==root_name then
   assert(not package and depth==1,"duplicate or misplaced package")
   package=f
  end
  for _,i in ipairs(clips(f)) do local k=uid(i);if k~="" then global_ids[k]=(global_ids[k] or 0)+1 end end
  for _,b in ipairs(kids(f)) do scan(b,depth+1) end
 end
 scan(root,0)
 local batches,counts,labels={},{orig=0,occ=0},{}
 local function add(parts,m,kind)
  assert(#parts>0 and (m.k=="VIDEO" or m.k=="AUDIO"),"invalid native target")
  local key=kind
  for _,n in ipairs(parts) do assert(type(n)=="string" and n~="","invalid bin name");key=key..":"..#n..":"..n end
  local batch=batches[key]
  if not batch then batch={parts=parts,kind=kind,paths={},wanted={}};batches[key]=batch end
  local p=norm(m.p)
  assert(p~="","empty source path")
  if batch.wanted[p] then assert(kind=="orig","duplicate target path");return end
  batch.wanted[p]=m;batch.paths[#batch.paths+1]=m.p;counts[kind]=counts[kind]+1
 end
 for _,row in ipairs(rows) do
  assert(not labels[row.n],"duplicate take");labels[row.n]=true
  for _,m in pairs({v=row.v,a=row.a}) do
   if m.p then
    assert(row.b[1] and row.b[1]:match("^Scen[ae] %d+$"),"invalid scene bin")
    add({originals_name,m.k},m,"orig");add(row.b,m,"occ")
   end
  end
 end
 assert(counts.orig>0 and counts.occ>0,"no available media for native import")
 local previous=assert(call(mp,"GetCurrentFolder"),"current folder missing")
 local fresh=not package
 local seen_ids={}
 local function verify_batch(f,b,returned)
  local actual=clips(f)
  assert(#actual==#b.paths,"native bin count mismatch: "..table.concat(b.parts,"/"))
  local seen,returned_ids={},{}
  if returned then
   assert(#returned==#b.paths,"native import count mismatch")
   for _,i in ipairs(returned) do local id=uid(i);assert(id~="" and not returned_ids[id] and not global_ids[id] and not seen_ids[id],"native duplicate returned ID");returned_ids[id]=norm(prop(i,"File Path")) end
  end
  for _,i in ipairs(actual) do
   local id=uid(i);local p=norm(prop(i,"File Path"));local m=assert(b.wanted[p],"unexpected native path")
   assert(id~="" and not seen_ids[id] and not seen[p],"native ID/path collision")
   if returned then assert(not global_ids[id] and returned_ids[id]==p,"native returned ID/path mismatch")
   else assert(global_ids[id]==1,"native shared ID") end
   native_verify(i,m,fresh or b.kind=="orig")
   seen[p]=true;seen_ids[id]=true
   if b.kind=="orig" then native_originals[#native_originals+1]={m=m,f=f,id=id,before=native_snapshot(i)} end
  end
 end
 local ok,err=pcall(function()
  assert(native_same(),"project changed before import")
  if fresh then
   native_changed=true
   package=assert(call(mp,"AddSubFolder",root,root_name),"cannot create package bin")
   assert(uid(package)~="" and uid(child(root,root_name))==uid(package),"package creation not confirmed")
  end
  local keys={};for k in pairs(batches) do keys[#keys+1]=k end
  table.sort(keys,function(a,b) if batches[a].kind~=batches[b].kind then return batches[a].kind=="orig" end return a<b end)
  for _,key in ipairs(keys) do
   assert(native_same(),"project changed during native import")
   local b=batches[key];local f=package
   for _,n in ipairs(b.parts) do
    local g=child(f,n)
    if not g and fresh then g=call(mp,"AddSubFolder",f,n) end
    assert(g and uid(g)~="","native bin missing: "..n);f=g
   end
   if fresh then
    assert(#clips(f)==0,"unexpected clip in new bin")
    assert(call(mp,"SetCurrentFolder",f)==true,"cannot select import bin")
    assert(native_same(),"project changed before ImportMedia")
    print("SS_NATIVE_BATCH|"..b.kind.."|"..table.concat(b.parts,"/").."|"..#b.paths)
    verify_batch(f,b,list(call(mp,"ImportMedia",b.paths),"ImportMedia","object"))
   else
    verify_batch(f,b,nil)
   end
  end
 end)
 if fresh then
  local restored,result=pcall(function() assert(native_same(),"project changed before restore");return call(mp,"SetCurrentFolder",previous) end)
  assert(restored and result==true,"native folder restore failed")
 end
 assert(ok,"native preparation failed; inspect package before retry: "..tostring(err))
 print((fresh and "SS_NATIVE_IMPORT_OK|" or "SS_NATIVE_REUSE_OK|")..counts.orig.."|"..counts.occ)
end
native_prepare()
'''
VERIFY=r'''
assert(native_same(),"project changed before original readback")
for _,z in ipairs(native_originals) do
 local current=assert(lookup(z.f,z.m),"original missing after sync")
 assert(uid(current)==z.id,"original ID changed")
 local after=native_snapshot(current)
 assert(#after==#z.before,"original snapshot length changed")
 for i,v in ipairs(z.before) do assert(after[i]==v,"original property changed: "..z.m.p.." field "..i) end
end
print("SS_NATIVE_ORIGINALS_OK|"..#native_originals)
'''
