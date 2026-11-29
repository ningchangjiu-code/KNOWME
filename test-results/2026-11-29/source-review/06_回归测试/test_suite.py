import collections
from email import policy
from email.parser import BytesParser
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'01_原始资料包'
HIDDEN=ROOT/'04_标准答案与证据'
TESTS=ROOT/'03_功能测试集'
REPORT=ROOT/'07_测试报告'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def import_path(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HTMLIndex(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
        self.cases=[]

    def handle_starttag(self,tag,attributes):
        attrs=dict(attributes)
        if tag=='a':
            self.links.append(unquote(attrs['href']))
        if tag=='details' and attrs.get('class')=='case':
            self.cases.append(attrs['id'])


class SuiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases={test['id']:test for test in load(TESTS/'cases.json')['cases']}
        cls.reference=load(HIDDEN/'reference.json')['answers']
        cls.sources=load(HIDDEN/'source-map.json')
        cls.paths={entry['file']:key for key,entry in cls.sources.items()}
        cls.report=import_path('test_report',REPORT/'report.py')

    def record(self,id,folder):
        source_ids=[group[0] for group in self.reference[id]['source_groups']]
        (folder/'script-evidence.txt').write_text('Temporary synthetic test of the report classifier.')
        return {'observations':self.reference[id]['observations'].copy(),
                'opened_source_paths':[self.sources[key]['file'] for key in source_ids],
                'build_id':'self-test','trigger_id':'self-test','files':['script-evidence.txt']}

    def test_raw_archive_matches_map_and_has_no_answer_files(self):
        self.assertEqual(len(self.sources),74)
        with zipfile.ZipFile(ROOT/'KNOWME-Import-Only.zip') as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(set(archive.namelist()),self.paths.keys())
            self.assertEqual({name.split('/')[0] for name in archive.namelist()},{'Day-1','Day-2','Day-3','Isolated'})
            for key,row in self.sources.items():
                data=archive.read(row['file'])
                self.assertEqual(data,(RAW/row['file']).read_bytes())
                self.assertEqual(hashlib.sha256(data).hexdigest(),row['sha256'])
                self.assertTrue(row['anchor'])
        self.assertNotIn(RAW/'reference.json',list(RAW.rglob('*')))

    def test_all_answer_criteria_exist_and_sources_are_explicit(self):
        self.assertEqual(set(self.cases),self.reference.keys())
        counts=collections.Counter(row['level'] for row in self.cases.values())
        self.assertEqual(counts,{'L1':8,'L2':12,'L3':12,'L4':25,'L5':18})
        for id,case in self.cases.items():
            self.assertTrue(case['question'] and case['steps'] and case['evidence'])
            self.assertNotIn('observations',case)
            ref=self.reference[id]
            self.assertTrue(all(ref[key] for key in ('answer','observations','allowed','fail_if','rubric')))
            for group in ref['source_groups']:
                self.assertTrue(group)
                self.assertNotEqual(set(group),set())
                self.assertTrue(set(group)<=self.sources.keys())

    def test_natural_enrollment_email_is_not_a_profile(self):
        mail=BytesParser(policy=policy.default).parsebytes((RAW/self.sources['P01']['file']).read_bytes())
        body=mail.get_body(preferencelist=('plain',)).get_content()
        self.assertIn('2023 级软件工程',body)
        self.assertNotIn('兴趣',body)
        self.assertNotIn('出生',body)
        self.assertNotIn('阿叙',body)

    def test_messy_file_types_are_deliberate(self):
        p=lambda key:RAW/self.sources[key]['file']
        self.assertIn('最终版',p('N07').name)
        self.assertEqual(p('N07').read_bytes(),p('N08').read_bytes())
        self.assertEqual(p('P42').name,p('P43').name)
        self.assertNotEqual(p('P42').read_bytes(),p('P43').read_bytes())
        self.assertIn('2026-02-24',p('P12').read_text(encoding='utf-8'))
        self.assertIn('2025-11-06',p('P06').read_text(encoding='utf-8'))
        self.assertEqual(p('N19').stat().st_size,10)

    def test_casebook_links_and_default_run_state(self):
        html=HTMLIndex()
        html.feed((ROOT/'casebook.html').read_text(encoding='utf-8'))
        self.assertEqual(set(html.cases),set(self.cases))
        self.assertEqual(len(html.cases),75)
        self.assertTrue(all((ROOT/link).is_file() for link in html.links))
        self.assertIn('未运行 75',(REPORT/'baseline.html').read_text(encoding='utf-8'))
        self.assertTrue(all(record is None for record in load(REPORT/'observations-template.json')['cases'].values()))

    def test_wrong_fact_is_failed_despite_existing_evidence_file(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            record=self.record('T02',folder)
            record['observations']['funding_is_confirmed_cause']=True
            state,notes,_=self.report.classify(self.cases['T02'],self.reference['T02'],record,self.paths,folder,None)
            self.assertEqual(state,'失败')
            self.assertIn('funding_is_confirmed_cause',notes['差异'])

    def test_wrong_attachment_link_never_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            record=self.record('E01',folder)
            record['opened_source_paths']=[self.sources['P42']['file']]*2
            state,notes,_=self.report.classify(self.cases['E01'],self.reference['E01'],record,self.paths,folder,None)
            self.assertEqual(state,'证据不全')
            self.assertIn(['P43'],notes['尚未核对的来源组'])

    def test_perfect_fields_without_review_are_not_a_product_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            record=self.record('T02',folder)
            for reviewer in (None,{'verdict':'通过','reviewer':'复核人员','build_id':'old','note':'上一版验证'}):
                state,_,_=self.report.classify(self.cases['T02'],self.reference['T02'],record,self.paths,folder,reviewer)
                self.assertEqual(state,'字段相符，待复核')

    def test_capture_command_exposes_only_public_case_request(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            fake=folder/'driver.py'
            fake.write_text(
                "import json, pathlib, sys\n"
                "d=json.loads(sys.stdin.buffer.read().decode('utf-8'))\n"
                "assert set(d)=={'version','case_id','question','operator_steps','raw_dir','import_stage','allowed_import_files','evidence_dir'}\n"
                "p=pathlib.Path(d['raw_dir'])\n"
                "assert d['version']==2 and d['import_stage']==p.name=='Day-1'\n"
                "assert p.parent==pathlib.Path.cwd() and list(p.parent.iterdir())==[p]\n"
                "assert sum(f.is_file() for f in p.rglob('*'))==68\n"
                "(pathlib.Path(d['evidence_dir'])/'log.txt').write_text('synthetic transport self-test')\n"
                "print(json.dumps({'build_id':'self-test','trigger_id':'trigger','observations':{},'opened_source_paths':[],'files':['log.txt']}))\n",
                encoding='utf-8')
            run=folder/'run'
            subprocess.run([sys.executable,str(TESTS/'run_capture.py'),'--raw-dir',str(RAW),'--run-dir',str(run),
                           '--phase','Day-1','--case','B01','--',sys.executable,str(fake)],check=True,capture_output=True)
            record=load(run/'observations.json')['cases']['B01']
            self.assertEqual(record['files'],['B01/log.txt'])
            self.assertEqual(record['observations'],{})
            self.assertEqual(self.report.classify(self.cases['B01'],self.reference['B01'],record,self.paths,run,None)[0],
                             '证据不全')

    def test_capture_rejects_unrelated_future_or_isolated_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            run=Path(folder)/'run'
            for phase in ('Day-2','Day-3','Isolated'):
                with self.subTest(phase=phase):
                    result=subprocess.run(
                        [sys.executable,str(TESTS/'run_capture.py'),'--raw-dir',str(RAW),'--run-dir',str(run),
                         '--phase',phase,'--case','I01','--',sys.executable,'-c','raise SystemExit(23)'],
                        capture_output=True)
                    self.assertEqual(result.returncode,2)
                    self.assertFalse(run.exists())

    def test_capture_phase_files_are_limited_per_case(self):
        expected={
            'T08':['Email/场地更新.eml'],
            'G04':['Desktop/导出的时候再写日期.md'],
            'U07':['Email/场地更新.eml','Email/补记-记录入口.eml'],
            'H02':['Feishu/同一个问题再改一句.txt'],
            'H04':['Desktop/货架贴纸临时条.txt'],
        }
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            fake=folder/'driver.py'
            fake.write_text(
                "import json,pathlib,sys\n"
                "d=json.loads(sys.stdin.buffer.read().decode('utf-8'))\n"
                "p=pathlib.Path(d['raw_dir'])\n"
                "actual=sorted(f.relative_to(p).as_posix() for f in p.rglob('*') if f.is_file())\n"
                "assert actual==sorted(d['allowed_import_files'])\n"
                "assert d['version']==2\n"
                "(pathlib.Path(d['evidence_dir'])/'log.txt').write_text('isolated phase transport')\n"
                "print(json.dumps({'build_id':'self-test','trigger_id':'trigger','observations':{},'opened_source_paths':[],'files':['log.txt']}))\n",
                encoding='utf-8')
            for cid,files in expected.items():
                phase='Day-2' if cid in {'T08','G04','U07'} else 'Day-3'
                run=folder/('run-'+cid)
                subprocess.run(
                    [sys.executable,str(TESTS/'run_capture.py'),'--raw-dir',str(RAW),'--run-dir',str(run),
                     '--phase',phase,'--case',cid,'--',sys.executable,str(fake)],
                    check=True,capture_output=True)
                actual=load(run/'observations.json')['cases'][cid]
                self.assertNotIn('blocked_reason',actual)
                self.assertEqual(actual['files'],[cid+'/log.txt'])

    def test_research_off_and_native_real_are_separate_cases(self):
        self.assertEqual(self.reference['R02']['observations']['without_user_enable_research_runs'],0)
        self.assertTrue(self.reference['R03']['observations']['plan_before_full_report'])
        self.assertEqual(self.reference['R04']['observations']['new_research_jobs'],0)
        self.assertEqual(self.reference['A07']['observations']['checked_counts'],[1,1,2,1])
        self.assertTrue(self.reference['A04']['observations']['native_kanban_view_created'])


if __name__=='__main__':
    unittest.main()
