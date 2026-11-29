"""Run a project-owned adapter with the case prompt and import-only inputs."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
PHASES=('Day-1','Day-2','Day-3','Isolated')
PHASE_CASES={
    'Day-2':frozenset({'T08','G04','W02','U07','H03'}),
    'Day-3':frozenset({'H02','H04'}),
    'Isolated':frozenset({'I06','A09'}),
}
CASE_IMPORT_FILES={
    'T08':('Email/场地更新.eml',),
    'G04':('Desktop/导出的时候再写日期.md',),
    'W02':('Email/场地更新.eml',),
    'U07':('Email/场地更新.eml','Email/补记-记录入口.eml'),
    'H03':('Email/场地更新.eml',),
    'H02':('Feishu/同一个问题再改一句.txt',),
    'H04':('Desktop/货架贴纸临时条.txt',),
    'I06':('Email/Re_社团摊位.eml',),
    'A09':('Email/Re_社团摊位.eml',),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def capture(cases, raw_dir, phase, run_dir, adapter_command, timeout):
    records={}
    for case in cases:
        workspace=run_dir/case['id']
        workspace.mkdir()
        request={
            'version':2,
            'case_id':case['id'],
            'question':case['question'],
            'operator_steps':case['steps'],
            'import_stage':phase,
            'evidence_dir':str(workspace),
        }
        try:
            with tempfile.TemporaryDirectory(prefix='knowme-import-') as staging:
                stage_dir=Path(staging)/phase
                stage_dir.mkdir()
                allowed=CASE_IMPORT_FILES.get(case['id']) if phase!='Day-1' else None
                source_files=allowed or tuple(path.relative_to(raw_dir/phase).as_posix()
                                              for path in (raw_dir/phase).rglob('*') if path.is_file())
                for relative in source_files:
                    source=raw_dir/phase/relative
                    target=stage_dir/relative
                    if not source.is_file() or source.is_symlink():
                        raise ValueError(f'阶段白名单文件不存在或不是普通文件：{relative}')
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(source,target)
                request['raw_dir']=str(stage_dir)
                request['allowed_import_files']=list(source_files)
                result=subprocess.run(adapter_command,input=json.dumps(request,ensure_ascii=False),
                                      text=True,encoding='utf-8',capture_output=True,timeout=timeout,check=False,
                                      cwd=staging)
            if result.returncode:
                records[case['id']]={'blocked_reason':f'项目驱动退出，返回码 {result.returncode}。在项目日志检查。'}
                continue
            observed=json.loads(result.stdout)
            if not isinstance(observed,dict):
                raise ValueError('驱动返回值必须为 JSON 对象')
            if 'blocked_reason' not in observed:
                if not isinstance(observed.get('observations'),dict):
                    raise ValueError('驱动需返回 observations')
                for key in ('build_id','trigger_id'):
                    if not isinstance(observed.get(key),str) or not observed[key].strip():
                        raise ValueError(f'缺少实际 {key}')
                for key in ('opened_source_paths','files'):
                    if not isinstance(observed.get(key),list) or any(not isinstance(value,str) for value in observed[key]):
                        raise ValueError(f'{key} 必须是路径数组')
                # The adapter returns paths within the evidence directory it was given.
                converted=[]
                for path in observed['files']:
                    file=(workspace/path).resolve()
                    if not file.is_relative_to(workspace) or not file.is_file():
                        raise ValueError('证据文件必须保存在这次用例的目录中')
                    converted.append(file.relative_to(run_dir).as_posix())
                observed['files']=converted
            records[case['id']]=observed
        except subprocess.TimeoutExpired:
            records[case['id']]={'blocked_reason':'项目驱动在指定时间内未结束。'}
        except (OSError, ValueError) as error:
            records[case['id']]={'blocked_reason':f'无法取得可读的实测结果。{error}'}
    return {'version':1,'cases':records}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--raw-dir',type=Path,required=True)
    cli.add_argument('--phase',choices=PHASES,required=True,
                     help='本次允许提供给驱动的唯一资料阶段')
    cli.add_argument('--run-dir',type=Path,required=True)
    cli.add_argument('--case',action='append',required=True)
    cli.add_argument('--timeout',type=float,default=None,help='可选的单项最长秒数，默认等待项目驱动结束')
    cli.add_argument('adapter',nargs=argparse.REMAINDER)
    args=cli.parse_args()
    command=args.adapter[1:] if args.adapter[:1]==['--'] else args.adapter
    if not command:
        cli.error('在 -- 后指定项目已有测试驱动的实际命令')
    raw_dir=args.raw_dir.resolve()
    if not raw_dir.is_dir() or {entry.name for entry in raw_dir.iterdir()}!=set(PHASES):
        cli.error('raw-dir 应指向独立解压的原始资料目录')
    stage=raw_dir/args.phase
    if any(p.is_symlink() or p.is_junction() for p in (stage,*stage.rglob('*'))):
        cli.error('资料阶段内不允许符号链接或目录联接')
    suite={case['id']:case for case in read(HERE/'cases.json')['cases']}
    selected=list(dict.fromkeys(args.case))
    if any(case not in suite for case in selected):
        cli.error('包含未知用例编号')
    if args.phase in PHASE_CASES and not set(selected)<=PHASE_CASES[args.phase]:
        cli.error('所选用例不允许导入指定阶段')
    if args.phase!='Day-1' and any(case not in CASE_IMPORT_FILES for case in selected):
        cli.error('该阶段的某一用例没有独立资料白名单')
    command=[str(Path(arg).resolve()) if Path(arg).is_file() else arg for arg in command]
    out=args.run_dir.resolve()
    out.mkdir(parents=True,exist_ok=False)
    record=capture([suite[case] for case in selected],raw_dir,args.phase,out,command,args.timeout)
    result=out/'observations.json'
    result.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(result)


if __name__=='__main__':
    main()
