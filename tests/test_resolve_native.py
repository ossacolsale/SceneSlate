"""Native mode integration tests with a mocked Resolve Lua API."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch
import scene_resolve_library as lib
from scene_resolve_autonomous import transfer_blocks,load_transfer
from scene_resolve_ux import parse_transfer_result
from test_resolve_library import LibraryTests,MOCK_LUA

class NativeTests(LibraryTests):
    def make_native(self):
        first=self.add(1,offset=-6.939585)
        self.add(2,'R','S',offset=.138,method='manual',video=Path(first['video']['path']))
        self.add(3,'S','B',offset=0.,method='manual')
        self.add(1,scene=4,offset=-1.3)
        with patch.object(lib,'probe',side_effect=self.probe):
            dest,_,_=lib.export_library(self.c,self.base,ffprobe='mock',project_name='Test Resolve')
        return dest

    def test_native_package(self):
        path=self.make_native()
        m,cmd=load_transfer(path)
        self.assertEqual(m['import_mode'],'native')
        self.assertFalse((path/'library_mam.xml').exists())
        self.assertFalse((path/'lua_commands.json').exists())
        self.assertEqual(len(cmd),1)
        self.assertIn('SS_NATIVE_BATCH',cmd[0][1])
        self.assertIn('SS_NATIVE_ORIGINALS_OK',cmd[0][1])
        self.assertEqual(parse_transfer_result('SS_TRANSFER_END|'+'a'*24+'|PARTIAL|0|4|0|0','a'*24,4,native=True)['status'],'PARTIAL')
        with self.assertRaises(ValueError):parse_transfer_result('SS_TRANSFER_END|'+'a'*24+'|PARTIAL|0|4|0|0','a'*24,4)

    @unittest.skipUnless(shutil.which('lua5.4') or shutil.which('lua'),'Lua mock')
    def test_native_lua(self):
        dest=self.make_native()
        m=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        for row in m['rows']:
            for kind in ('video','audio'):
                if row[kind]:row[kind]['path']='C:/mock/'+Path(row[kind]['path']).name
        for budget in (8*1024*1024,30*1024):
            data=copy.deepcopy(m)
            if budget==30*1024:data['rows'][0]['descriptions'][3]='à漢"\\\n'*4200
            commands=[b['command'] for b in transfer_blocks(data,budget)]
            driver='local manifest='+lib.lua_literal(data)+'\nlocal commands='+lib.lua_literal(commands)+'\n'
            harness=MOCK_LUA.split('local compiled={}',1)[0]+r'''
local unrelated=addFolder(root,"Unrelated")
local other=item(manifest.rows[1].video)
table.insert(unrelated.clips,other)
root.folders={unrelated,__flags=4194304}
pool.current=unrelated
local batches=0
local fail_import=false
function pool:ImportMedia(paths)
 batches=batches+1
 local out={__flags=4194304}
 for k,path in ipairs(paths) do
  local m=assert(sources[path])
  local i=item(m)
  for _,row in ipairs(manifest.rows) do
   if row.video and row.video.path==path and self.current.name==row.bins[#row.bins] then i.row=row;break end
  end
  table.insert(self.current.clips,i)
  if not fail_import then out[k*2]=i end
 end
 return out
end
local compiled={}
for i,line in ipairs(commands) do compiled[i]=assert(load(line)) end
io=nil;debug=nil;package=nil;os=nil;dofile=nil;loadfile=nil;load=nil
local function run_all() for _,fn in ipairs(compiled) do fn() end end
run_all()
assert(batches==0 and #root.folders==1 and pool.calls==0,"wrong project wrote")
project.name=manifest.project_name
fail_import=true
run_all()
assert(batches==1 and #root.folders==2 and pool.calls==0,"failed import synced")
assert(pool.current==unrelated,"folder not restored")
fail_import=false
run_all()
assert(batches==1 and pool.calls==0,"incomplete import reused")
-- Simulate user removing the incomplete test package before retry.
table.remove(root.folders,2)
run_all()
assert(pool.calls==5,"expected four pairs plus fallback")
assert(#root.folders==2 and pool.current==unrelated)
local imported=batches
run_all()
assert(batches==imported and pool.calls==5,"rerun duplicated or resynced")
assert(other.props["Clip Name"]==other.props["File Name"] and next(other.metadata)==nil and other.props["Synced Audio"]=="","unrelated clip changed")
local pkg=root.folders[2]
local original=find(find(pkg,"00 – Originals"),"VIDEO")
local saved=original.clips[1].uid
original.clips[1].uid=other.uid
run_all()
assert(batches==imported and pool.calls==5,"shared identity accepted")
original.clips[1].uid=saved
print("NATIVE_MOCK_OK")
'''
            script=dest/'native_mock.lua';script.write_text(driver+harness,encoding='utf-8')
            p=subprocess.run([shutil.which('lua5.4') or shutil.which('lua'),str(script)],capture_output=True,text=True,timeout=60)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            for needle in ('NATIVE_MOCK_OK','SS_NATIVE_IMPORT_OK|7|8','SS_NATIVE_REUSE_OK|7|8','SS_NATIVE_ORIGINALS_OK|7','|PARTIAL|0|4|0|0','|OK|4|4|4|0','|OK|4|4|0|0'):
                self.assertIn(needle,p.stdout)
