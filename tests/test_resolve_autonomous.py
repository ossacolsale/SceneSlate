"""Tests for autonomous console transfer; Lua mock, not real Resolve."""
import copy
import json
import shutil
import subprocess
from unittest.mock import patch
import unittest
import scene_resolve_library as lib
from scene_resolve_autonomous import transfer_blocks,load_transfer,wire,checksum
from test_resolve_library import LibraryTests,MOCK_LUA

class AutonomousTests(LibraryTests):
    def make_package(self):
        t=self.add(1,offset=-6.939585)
        self.add(2,'R','S',offset=.138,method='manual',video=__import__('pathlib').Path(t['video']['path']))
        self.add(3,'S','B',offset=0.,method='manual')
        self.add(1,scene=4,offset=-1.3)
        with patch.object(lib,'probe',side_effect=self.probe):
            dest,_,_=lib.export_library(self.c,self.base,import_mode='xml',ffprobe='mock',project_name='Test Resolve')
        return dest

    def test_autonomous_package(self):
        dest=self.make_package()
        m,cmd=load_transfer(dest)
        self.assertEqual(len(cmd),1)
        self.assertEqual(cmd[0][0]['phase'],'TRANSFER')
        self.assertLessEqual(cmd[0][0]['bytes'],30*1024)
        self.assertNotIn('\n',cmd[0][1])
        (dest/cmd[0][0]['file']).write_text('tampered',encoding='utf-8')
        with self.assertRaises(ValueError):load_transfer(dest)

    @unittest.skipUnless(shutil.which('lua5.4') or shutil.which('lua'),'Lua mock')
    def test_autonomous_lua(self):
        dest=self.make_package()
        m=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        from pathlib import Path
        for row in m['rows']:
            for kind in ('video','audio'):
                if row[kind]:row[kind]['path']='C:/mock/'+Path(row[kind]['path']).name
        for budget in (30*1024,18000):
            # Force staged mode with long UTF-8 data, including one row larger than budget.
            data=copy.deepcopy(m)
            if budget==18000:data['rows'][0]['descriptions'][3]='à漢"\\\n'*4200
            blocks=transfer_blocks(data,budget)
            self.assertEqual(blocks[0]['phase'],'TRANSFER' if budget>18000 else 'INIT')
            cmds=[b['command'] for b in blocks]
            driver='local manifest='+lib.lua_literal(data)+'\nlocal commands='+lib.lua_literal(cmds)+'\n'
            harness=MOCK_LUA.split('local compiled={}',1)[0]+r'''
local compiled={}
for i,line in ipairs(commands) do compiled[i]=assert(load(line)) end
io=nil;debug=nil;package=nil;os=nil;dofile=nil;loadfile=nil;load=nil
local function execute() for _,fn in ipairs(compiled) do fn() end end
execute()
assert(pool.calls==0,"wrong project wrote")
project.name=manifest.project_name
local last=occurrences[#occurrences]
local previous=last.i.uid
last.i.uid=originals[last.i.props["File Path"]].uid
execute()
assert(pool.calls==0,"late shared ID wrote before full audit")
last.i.uid=previous
if #compiled>1 then
 compiled[1]()
 local ok=pcall(compiled[#compiled]);assert(not ok and pool.calls==0,"incomplete transfer wrote")
 compiled[1]()
 if #compiled>3 then
  local ok=pcall(compiled[3]);assert(not ok and pool.calls==0,"wrong sequence wrote")
 end
end
execute()
assert(pool.calls==5,"expected four pairs plus fallback")
for _,o in pairs(originals) do
 assert(o.props["Clip Name"]==o.props["File Name"] and o.props["Synced Audio"]=="" and next(o.metadata)==nil)
end
execute()
assert(pool.calls==5,"rerun attached again")
print("AUTONOMOUS_MOCK_OK")
'''
            script=dest/'autonomous_mock.lua';script.write_text(driver+harness,encoding='utf-8')
            p=subprocess.run([shutil.which('lua5.4') or shutil.which('lua'),str(script)],capture_output=True,text=True,timeout=60)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertIn('AUTONOMOUS_MOCK_OK',p.stdout)
            self.assertIn('|OK|4|4|4|0',p.stdout)
            self.assertIn('|BLOCKED|0|4|0|0',p.stdout)
            self.assertIn('|OK|4|4|0|0',p.stdout)
            self.assertIn('SS_SCENE_DONE|',p.stdout)
            self.assertIn('SS_ALREADY_VERIFIED|',p.stdout)

    @unittest.skipUnless(shutil.which('lua5.4') or shutil.which('lua'),'Lua mock')
    def test_active_project_and_duplicate_package(self):
        dest=self.make_package()
        m=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        m['project_name']=''
        m['transfer_budget']=65536
        from pathlib import Path
        for row in m['rows']:
            for kind in ('video','audio'):
                if row[kind]:row[kind]['path']='C:/mock/'+Path(row[kind]['path']).name
        cmds=[b['command'] for b in transfer_blocks(m)]
        driver='local manifest='+lib.lua_literal(m)+'\nlocal commands='+lib.lua_literal(cmds)+'\n'
        harness=MOCK_LUA.split('local compiled={}',1)[0]+r'''
local run=assert(load(commands[1]))
local duplicate=addFolder(root,manifest.root)
addFolder(duplicate,"Scene 003")
run()
assert(pool.calls==0,"duplicate package wrote")
table.remove(root.folders)
project.name="Different active project"
run()
assert(pool.calls==5,"active project transfer failed")
run()
assert(pool.calls==5,"rerun attached again")
'''
        script=dest/'active.lua';script.write_text(driver+harness,encoding='utf-8')
        p=subprocess.run([shutil.which('lua5.4') or shutil.which('lua'),str(script)],capture_output=True,text=True,timeout=60)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertIn('|BLOCKED|0|4|0|0',p.stdout)
        self.assertIn('|OK|4|4|4|0',p.stdout)
        self.assertIn('|OK|4|4|0|0',p.stdout)

