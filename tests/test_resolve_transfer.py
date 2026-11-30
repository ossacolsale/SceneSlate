import unittest
from scene_resolve_transfer import validate_audit

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.commands=[({'phase':'SIZE'},'do local s="xxx";print("SS_END",1,"SIZE_OK",#s) end'),
            ({'phase':'AUDIT','rows':1,'labels':['A']},''),
            ({'phase':'AUDIT','rows':1,'labels':['B']},'')]
        self.output='SS_END1 SIZE_OK 3\nSS2 A AUDIT FOUND FOUND id1 id2\nSS_END2 AUDIT 1 0\nSS3 B AUDIT FOUND SINGLE id3\nSS_END3 AUDIT 1 0'
    def test_complete(self):
        self.assertEqual(validate_audit(self.output,self.commands),(2,3))
    def test_shared_id(self):
        with self.assertRaises(ValueError):
            validate_audit(self.output.replace('id3','id1'),self.commands)
    def test_incomplete(self):
        with self.assertRaises(ValueError):
            validate_audit(self.output.rsplit('\n',1)[0],self.commands)
    def test_wrong_size(self):
        with self.assertRaises(ValueError):
            validate_audit(self.output.replace('SIZE_OK 3','SIZE_OK 2'),self.commands)
