"""Resolve library exporter and mocked internal Lua API (not a Resolve integration test)."""
import copy
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E
import scene_core as core
import scene_sync as sync
import scene_resolve_library as lib

class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.c=core.new_catalog()
        core.add_scene(self.c,3)
        core.add_shot(self.c,3,1)
        core.add_shot(self.c,3,2)
        core.add_shot(self.c,3,3)
        core.add_scene(self.c,4)
        core.add_shot(self.c,4,1)

    def media(self,name):
        p=self.base/name;p.touch();return p

    def add(self,shot,vq='B',aq='B',state='OK',offset=-6.939585,method='waveform',video=None,scene=3,sub=None):
        v=video or self.media(f'v{scene}-{shot}-{len(list(core.iter_media_context(self.c)))}.mp4')
        a=self.media(f'a{scene}-{shot}-{len(list(core.iter_media_context(self.c)))}.wav')
        t,_=core.add_media(self.c,scene,shot,v,'video',vq,subshot_id=sub)
        core.add_media(self.c,scene,shot,a,'audio',aq,take_number=t['number'],subshot_id=sub)
        t['sync']=sync.sync_record(state,offset_seconds=offset,method=method,signature=sync.fingerprint(v,a))
        return t

    def probe(self,path,exe):
        v=Path(path).suffix.lower()=='.mp4'
        return dict(path=str(Path(path).resolve()),duration=38.4,fps='25' if v else None,
            timecode='05:25:20:12' if v else '',
            video=dict(width=3840,height=2160,color_primaries='bt2020') if v else None,
            audio=[dict(channels=2 if v else 1,sample_rate='48000',bits_per_sample=24)],
            raw={'streams':[]})

    def test_quality_independent_per_angle_and_selection(self):
        self.add(1,'B','S');self.add(1,'R','B');self.add(1,'S','B')
        self.add(2,'R','R');self.add(2,'R','B')
        u=core.add_subshot(self.c,3,3,'A');w=core.add_subshot(self.c,3,3,'B')
        self.add(3,'S','B',sub=u)
        self.add(3,'R','S',sub=w)
        core.add_media(self.c,3,2,self.media('single.wav'),'audio')
        self.add(1,scene=4)
        before=copy.deepcopy(self.c)
        rows=lib.select_rows(self.c,[3])
        self.assertEqual([r['category'] for r in rows],[1,2,3,1,1,4,3,1])
        self.assertTrue(rows[3]['promoted'])
        self.assertTrue(rows[6]['only_reject'])
        self.assertEqual(rows[0]['audio']['quality'],'S')
        self.assertEqual(self.c,before)

    def test_review_and_stale(self):
        self.add(1,state='REVIEW')
        t=self.add(2)
        t['sync']['signature']=None
        self.add(3,state='KO')
        rows=lib.select_rows(self.c,[3])
        self.assertEqual([r['category'] for r in rows],[5,5,5])
        self.assertEqual([r['status'] for r in rows],['REVIEW','PENDING','KO'])

    def test_package_identity_originals_and_report(self):
        t=self.add(1,offset=-6.939585)
        self.add(2,video=Path(t['video']['path']),offset=.138,method='manual')
        self.add(3,state='REVIEW')
        before=copy.deepcopy(self.c)
        with patch.object(lib,'probe',side_effect=self.probe):
            dest,n,_=lib.export_library(self.c,self.base,[3],'it',import_mode='xml',ffprobe='mock')
        self.assertEqual(n,3)
        m=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(len(set(r['id'] for r in m['rows'])),3)
        self.assertEqual(m['rows'][0]['video']['path'],m['rows'][1]['video']['path'])
        self.assertNotEqual(m['rows'][0]['video']['alias'],m['rows'][1]['video']['alias'])
        self.assertEqual(m['rows'][0]['offset'],-6.939585)
        self.assertEqual(m['rows'][1]['method'],'manual')
        root=E.parse(dest/'library_mam.xml')
        clips=root.findall('.//clip')
        self.assertEqual(len(clips),11) # 6 occurrences + 5 unique originals
        self.assertEqual(len({n.attrib['id'] for n in clips}),len(clips))
        self.assertEqual(len(root.findall('.//bin[not(children/*)]')) if False else
                         sum(not len(n.find('children')) for n in root.findall('.//bin')),0)
        self.assertTrue(all(x.text.startswith('file:') for x in root.findall('.//pathurl')))
        self.assertEqual(root.find('.//file/timecode/string').text,'05:25:20:12')
        self.assertTrue((dest/'lua_commands.json').is_file())
        self.assertFalse((dest/'sync_library.lua').exists())
        self.assertEqual(self.c,before)

    def test_missing_source_and_timecode(self):
        self.add(1)
        with patch.object(lib,'probe',side_effect=ValueError('bad source')):
            dest,n,w=lib.export_library(self.c,self.base,[3],import_mode='xml',ffprobe='mock')
        self.assertTrue(w)
        m=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(m['rows'][0]['category'],5)
        self.assertEqual(m['rows'][0]['status'],'PENDING')
        self.assertEqual(lib.tc_frames('05:25:20:12',Fraction(25)),488012)
        self.assertEqual(lib.tc_frames('00:01:00;02',Fraction(30000,1001)),1800)
        self.assertIsNone(lib.tc_frames('00:01:00;00',Fraction(30000,1001)))

    def test_names_and_single_sides(self):
        row=dict(scene=3,shot=2,subshot='A',take=4,video={'quality':'B'},audio={'quality':'R'})
        self.assertEqual(lib.compact_name(row),'S03-R02A-C04-BR')
        row.update(subshot='+',audio=None,scene=103,take=101)
        self.assertEqual(lib.compact_name(row),'S103-R02[+]-C101-B-')
        row.update(subshot='01',video=None,audio={'quality':'S'})
        self.assertEqual(lib.compact_name(row),'S103-R02[01]-C101--S')
        row.update(subshot='é [A]')
        self.assertIn('%C3%A9',lib.compact_name(row))

    def test_blocks_escape_and_partition(self):
        for h in (1,2,3):
            t=self.add(h)
            t['description']='line 1\nline 2 "quotes" \\\\ à \u2028 -- text'
        with patch.object(lib,'probe',side_effect=self.probe):
            dest,_,_=lib.export_library(self.c,self.base,[3],import_mode='xml',ffprobe='mock',project_name='Test "name"')
        m=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        index=json.loads((dest/'lua_commands.json').read_text(encoding='utf-8'))
        phases=[i['phase'] for i in index]
        self.assertEqual(phases[0],'SIZE')
        self.assertLess(max(i for i,p in enumerate(phases) if p=='AUDIT'),min(i for i,p in enumerate(phases) if p=='APPLY'))
        self.assertEqual(sum(i['rows'] for i in index if i['phase']=='APPLY'),3)
        for i in index:
            cmd=(dest/i['file']).read_text(encoding='utf-8').rstrip('\n')
            self.assertNotIn('\n',cmd);self.assertNotIn('\r',cmd);self.assertNotIn('\u2028',cmd)
            self.assertEqual(len(cmd.encode('utf-8')),i['bytes'])
            self.assertLessEqual(i['bytes'],lib.MAX_COMMAND_BYTES)
            for forbidden in ('dofile(', 'loadfile(', 'io.open(', 'debug.getinfo(', 'os.date('):
                self.assertNotIn(forbidden,cmd)
        blocks,omissions=lib.command_blocks(m,max_rows=1)
        self.assertFalse(omissions)
        self.assertEqual(len(blocks),7)
        self.assertTrue(all(b['rows']==1 for b in blocks[1:]))
        self.assertIn(r'\010',lib.lua_literal('a\nb'))
        self.assertIn(r'\000',lib.lua_literal('\x00'))
        self.assertIn(r'\"',lib.lua_literal('"'))
        m['rows'][0]['descriptions'][3]='x'*13000
        blocks,omissions=lib.command_blocks(m)
        self.assertTrue(any('APPLY exceeds' in o for o in omissions))
        self.assertEqual(sum(b['rows'] for b in blocks if b['phase']=='APPLY'),2)

    @unittest.skipUnless(shutil.which('lua5.4') or shutil.which('lua'),'Lua interpreter for mock API test')
    def test_internal_lua_simulation_and_repeat(self):
        t=self.add(1,offset=-6.939585)
        self.add(2,'R','S',offset=.138,method='manual',video=Path(t['video']['path']))
        self.add(3,'S','B',offset=0.,method='manual')
        self.add(1,scene=4,offset=-1.3)
        core.add_media(self.c,3,2,self.media('single.wav'),'audio')
        with patch.object(lib,'probe',side_effect=self.probe):
            dest,_,_=lib.export_library(self.c,self.base,import_mode='xml',ffprobe='mock',project_name='Test Resolve')
        m=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        # Windows paths exercise the real case-insensitive basename regression.
        for row in m['rows']:
            for kind in ('video','audio'):
                if row[kind]:
                    row[kind]['path']='C:/mock/'+Path(row[kind]['path']).name
        blocks,omissions=lib.command_blocks(m,max_rows=1)
        self.assertFalse(omissions)
        driver='local manifest = '+lib.lua_literal(m)+'\nlocal commands='+lib.lua_literal([b['command'] for b in blocks])+'\n'+MOCK_LUA
        script=dest/'driver.lua';script.write_text(driver,encoding='utf-8')
        p=subprocess.run([shutil.which('lua5.4') or shutil.which('lua'),str(script)],
            capture_output=True,text=True,timeout=30)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertIn('WAVEFORM\tSYNC_OK',p.stdout)
        self.assertEqual(p.stdout.count('\tMARKER\tSYNC_OK'),3)
        self.assertEqual(p.stdout.count('\tEXISTING_PRESERVED\tSYNC_OK'),4)
        self.assertIn('WRONG_PROJECT_TEST_OK',p.stdout)
        self.assertIn('SHARED_ID_TEST_OK',p.stdout)
        self.assertIn('FALLBACK_OK',p.stdout)
        self.assertNotIn('META_REVIEW',p.stdout)

MOCK_LUA=r'''
local counter=0
local folder_counter=0
local function newFolder(name)
    folder_counter=folder_counter+1
    local f={name=name,uid="folder-"..folder_counter,folders={__flags=4194304},clips={__flags=4194304}}
    function f:GetUniqueId() return self.uid end
    function f:GetName() return self.name end
    function f:GetClipList() return self.clips end
    function f:GetSubFolderList() return self.folders end
    return f
end
local function addFolder(parent,name)
    local f=newFolder(name);table.insert(parent.folders,f);return f
end
local function find(parent,name)
    for _,f in ipairs(parent.folders) do if f.name==name then return f end end
    return addFolder(parent,name)
end
local root=newFolder("Master")
local pkg=addFolder(root,manifest.root)
local orig=addFolder(pkg,"00 – Originals")
local sources,originals,occurrences={},{},{}
local function item(m)
    counter=counter+1
    local i={uid=tostring(counter),marks={},metadata={},flags={},color="",props={
        ["File Path"]=m.path,["File Name"]=m.original_name,["Clip Name"]=m.original_name,["FPS"]="25",["Frames"]="960",
        ["Audio Ch"]=tostring(m.channels),["Synced Audio"]="",["Audio Offset"]="0",
        ["Start TC"]=m.timecode or ""}}
    function i:GetUniqueId() return self.uid end
    function i:GetName() return self.props["Clip Name"] end
    function i:GetClipProperty(k) return self.props[k] or "" end
    function i:SetName(v) self.props["Clip Name"]=v;return true end
    function i:SetMetadata(k,v) self.metadata[k]=v;return true end
    function i:GetMetadata(k) return self.metadata[k] or "" end
    function i:SetClipColor(c) assert(c~="Red");self.color=c;return true end
    function i:GetClipColor() return self.color end
    function i:AddFlag(c) table.insert(self.flags,c);return true end
    function i:GetFlagList() return self.flags end
    function i:GetMarkers()
        local result={__flags=4194304}
        for k,v in pairs(self.marks) do result[k]=v end
        return result
    end
    function i:AddMarker(f,c,n,nt,d,cd) assert(not self.marks[f]);self.marks[f]={customData=cd};return true end
    function i:DeleteMarkerAtFrame(f) self.marks[f]=nil;return true end
    return i
end
for _,row in ipairs(manifest.rows) do
    local f=pkg
    for j=2,#row.bins do f=find(f,row.bins[j]) end
    for _,kind in ipairs({"video","audio"}) do
        local m=row[kind]
        if m then
            sources[m.path]=m
            if not originals[m.path] then
                local o=item(m)
                originals[m.path]=o
                table.insert(find(orig,kind:upper()).clips,o)
            end
            local i=item(m);i.row=row
            table.insert(f.clips,i)
            occurrences[#occurrences+1]={i=i,f=f,row=row,kind=kind}
        end
    end
end
local pool={calls=0,current=root}
function pool:GetRootFolder() return root end
function pool:GetCurrentFolder() return self.current end
function pool:SetCurrentFolder(f) self.current=f;return true end
function pool:AddSubFolder(f,n) return addFolder(f,n) end
function pool:ImportMedia(paths)
    local i=item(assert(sources[paths[1]]));table.insert(self.current.clips,i);return {[2]=i,__flags=4194304}
end
function pool:MoveClips(items,dest)
    local i=items[1]
    local function remove(f)
        for k,x in ipairs(f.clips) do if x==i then table.remove(f.clips,k);return true end end
        for _,b in ipairs(f.folders) do if remove(b) then return true end end
        return false
    end
    assert(remove(root));table.insert(dest.clips,i);return true
end
function pool:AutoSyncAudio(items,st)
    self.calls=self.calls+1
    assert(st[3]==true and st[4]==true and st[2]==1,"settings")
    local v,a=items[1],items[2]
    assert(v.props["Synced Audio"]=="","duplicate attachment")
    local lag
    if st[1]==10 then
        assert(v.row and v.row.method~="manual","manual must not waveform")
        lag=-173.75
    else
        local vi,ai=next(v.marks),next(a.marks)
        assert(vi and ai,"marker missing")
        lag=ai-vi
    end
    v.props["Synced Audio"]=a.props["File Name"]:upper()
    v.props["Audio Offset"]=tostring(lag)
    v.props["Audio Ch"]="3"
    return true
end
local project={name="Wrong project"}
function project:GetMediaPool() return pool end
function project:GetName() return self.name end
local manager={}
function manager:GetCurrentProject() return project end
resolve={AUDIO_SYNC_MODE=1,AUDIO_SYNC_CHANNEL_NUMBER=2,AUDIO_SYNC_RETAIN_EMBEDDED_AUDIO=3,
         AUDIO_SYNC_RETAIN_VIDEO_METADATA=4,AUDIO_SYNC_WAVEFORM=10,AUDIO_SYNC_MARKER=11}
function resolve:GetProjectManager() return manager end
local compiled={}
for i,line in ipairs(commands) do compiled[i]=assert(load(line)) end
-- The harness compiles console lines; the lines themselves run without host APIs.
io=nil;debug=nil;package=nil;os=nil;dofile=nil;loadfile=nil;load=nil
local ok=pcall(compiled[#compiled]);assert(not ok and pool.calls==0)
print("WRONG_PROJECT_TEST_OK")
project.name=manifest.project_name
-- Simulate aliasing an original ID in a target bin; the write block must refuse it.
local first=occurrences[1]
local previous=first.i.uid
first.i.uid=originals[first.i.props["File Path"]].uid
for i,line in ipairs(commands) do
    if line:find('SS_END",block,"APPLY',1,true) then compiled[i]();break end
end
assert(pool.calls==0 and first.i.props["Clip Name"]==first.i.props["File Name"])
first.i.uid=previous
print("SHARED_ID_TEST_OK")
for _,fn in ipairs(compiled) do fn() end
assert(pool.calls==5,"four pairs plus one fallback marker")
local diag=find(pkg,"99 – Sync diagnostics")
assert(#diag.folders==1 and #diag.folders[1].clips==1,"fallback quarantined")
print("FALLBACK_OK")
for _,o in pairs(originals) do
    assert(o.props["Clip Name"]==o.props["File Name"] and o.props["Synced Audio"]=="" and next(o.metadata)==nil)
end
for _,fn in ipairs(compiled) do fn() end
assert(pool.calls==5,"rerun must not add audio")
'''
