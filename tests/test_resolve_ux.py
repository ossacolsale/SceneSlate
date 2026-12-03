import unittest
import scene_core as core
from scene_resolve_ux import scene_counts, select_scope, expected_ack, parse_transfer_result
from scene_resolve_capacity import DEFAULT_BUDGET,SAFE_BUDGET,MAX_BUDGET,MAX_PROBE,valid_budget,CapacitySearch

class ExportUxTests(unittest.TestCase):
    def test_scope_is_explicit_and_excludes_empty(self):
        counts={1:(5,4,1),2:(0,0,0),3:(2,1,0)}
        self.assertEqual(select_scope(counts,'one',1,[1,3]),[1])
        self.assertEqual(select_scope(counts,'one',2,[1,3]),[])
        self.assertEqual(select_scope(counts,'some',1,[2,3]),[3])
        self.assertEqual(select_scope(counts,'all',1,[]),[1,3])
        c=core.new_catalog();core.add_scene(c,2)
        self.assertEqual(scene_counts(c),{2:(0,0,0)})

    def test_results_are_bound_and_strict(self):
        token='a'*24
        prefix='SS_TRANSFER_END|'+token+'|'
        self.assertEqual(parse_transfer_result(prefix+'OK|11|11|11|0',token,11)['completed'],11)
        self.assertEqual(parse_transfer_result(prefix+'OK|11|11|0|0',token,11)['attempted'],0)
        self.assertEqual(parse_transfer_result(prefix+'REVIEW|11|11|10|2',token,11)['reviews'],2)
        self.assertEqual(parse_transfer_result(prefix+'PARTIAL|4|11|5|0',token,11)['status'],'PARTIAL')
        for bad in ('OK|10|11|10|0','OK|11|11|11|1','REVIEW|11|11|11|0','OK|12|11|12|0','BLOCKED|1|11|1|0'):
            with self.assertRaises(ValueError):parse_transfer_result(prefix+bad,token,11)
        with self.assertRaises(ValueError):parse_transfer_result(prefix+'OK|11|11|11|0','b'*24,11)
        self.assertEqual(expected_ack('DATA',token,2),'SS_DATA_OK|'+token+'|2')
        self.assertIsNone(expected_ack('RUN',token,3))

    def test_budget_bounds(self):
        self.assertEqual(DEFAULT_BUDGET,8*1024*1024)
        self.assertEqual(valid_budget(SAFE_BUDGET),SAFE_BUDGET)
        self.assertEqual(valid_budget(MAX_PROBE),DEFAULT_BUDGET)
        search=CapacitySearch()
        while search.next_size is not None:search.record(True)
        self.assertEqual(search.low,MAX_PROBE)
        self.assertEqual(search.budget,MAX_BUDGET)


import os
import tempfile
from pathlib import Path
from unittest.mock import patch

@unittest.skipUnless(bool(os.environ.get('DISPLAY')) or os.name=='nt','Display required')
class ExportGuideGuiTests(unittest.TestCase):
    def test_primary_action_and_import_gate(self):
        import tkinter as tk
        from tkinter import ttk
        from scene_slate import SceneSlateApp
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'SCENESLATE_CONFIG_DIR':t}):
            root=tk.Tk();app=SceneSlateApp(root)
            try:
                app.startup()
                def widgets(w):
                    yield w
                    for child in w.winfo_children():yield from widgets(child)
                def button(label):
                    return next(w for w in widgets(root) if isinstance(w,ttk.Button) and w.cget('text')==label)
                button('Export…').invoke()
                self.assertIsNotNone(button('DaVinci Resolve — direct Lua'))
                self.assertIsNotNone(button('SceneSlate reports and review timelines'))
                self.assertIsNotNone(button('Resume Resolve export…'))
                self.assertIsNotNone(button('DaVinci Resolve — XML compatibility'))
                button('Cancel').invoke()
                m={'catalog_name':'Film','selected_scenes':[3],'project_name':'','rows':[{}]}
                (Path(t)/'library_mam.xml').write_text('<xmeml/>',encoding='utf-8')
                cmd=[({'phase':'TRANSFER','bytes':123},'print("test")')]
                with patch('scene_resolve_autonomous.load_transfer',return_value=(m,cmd)):
                    app.open_resolve_commands(t)
                copy=button('Copy transfer command')
                self.assertEqual(str(copy.cget('state')),'disabled')
                check=next(w for w in widgets(root) if isinstance(w,ttk.Checkbutton) and 'XML imported and matching bin visible' in w.cget('text'))
                check.invoke()
                self.assertEqual(str(copy.cget('state')),'normal')
                with patch('scene_slate.messagebox.askyesno',return_value=False):
                    copy.invoke()
                self.assertEqual(str(button('Response received — next').cget('state')),'disabled')
            finally:
                app._sync_worker.close()
                if app._sync_timer:root.after_cancel(app._sync_timer)
                if app._session_after_id:root.after_cancel(app._session_after_id)
                root.destroy()
