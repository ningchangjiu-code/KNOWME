"""Render diagnostic and independently reviewed results for an actual product run."""

import argparse
from collections import Counter
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
HIDDEN=ROOT/'04_标准答案与证据'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def exact(actual,want):
    if type(actual) is not type(want):
        return False
    if isinstance(want,dict):
        return actual.keys()==want.keys() and all(exact(actual[key],value) for key,value in want.items())
    if isinstance(want,list):
        return len(actual)==len(want) and all(exact(a,b) for a,b in zip(actual,want))
    return actual==want


def classify(case, ref, record, paths, run_dir, verification):
    if record is None:
        return '未运行',{},[]
    if not isinstance(record,dict):
        raise ValueError(f'{case["id"]} 需要对象格式的实测记录')
    if record.get('blocked_reason'):
        return '阻塞',{'原因':record['blocked_reason']},[]

    observed=record.get('observations',{})
    if not isinstance(observed,dict):
        raise ValueError(f'{case["id"]} 的 observations 必须是对象')
    expected=ref['observations']
    missing=sorted(expected.keys()-observed.keys())
    different={k:{'预期':expected[k],'实测':observed[k]} for k in sorted(expected.keys()&observed.keys())
               if not exact(observed[k],expected[k])}
    opened=record.get('opened_source_paths',[])
    matched={paths[path.replace(chr(92),'/')] for path in opened if path.replace(chr(92),'/') in paths}
    gaps=[group for group in ref['source_groups'] if not matched.intersection(group)]
    files=[]
    for name in record.get('files',[]):
        candidate=(run_dir/name).resolve()
        if candidate.is_relative_to(run_dir) and candidate.is_file() and candidate.stat().st_size>0:
            files.append(name)
    notes={}
    if missing:
        notes['缺少观测']=missing
    if different:
        notes['差异']=different
    if gaps:
        notes['尚未核对的来源组']=gaps
    if not files:
        notes['实测证据']='未登记可读取的本次证据'
    review_ok=(isinstance(verification,dict) and verification.get('build_id')==record.get('build_id')
               and bool(record.get('build_id')) and bool(verification.get('reviewer')) and bool(verification.get('note')))
    if review_ok:
        notes['复核']=verification['note']
        if verification.get('stage'):
            notes['失败阶段']=verification['stage']
    if different or (review_ok and verification.get('verdict')=='失败'):
        return '失败',notes,files
    if missing or gaps or not files or not record.get('build_id') or not record.get('trigger_id'):
        return '证据不全',notes,files
    if review_ok and verification.get('verdict')=='通过':
        return '复核通过',notes,files
    return '字段相符，待复核',notes,files


def render(cases, outcomes, run_dir, report_dir):
    counts=Counter(outcome[0] for outcome in outcomes.values())
    reviewed=counts['复核通过']+counts['失败']
    rate=f'{counts["复核通过"]/reviewed:.1%}' if reviewed else '待实测'
    coverage=f'{reviewed}/{len(cases)}'
    stages=Counter(outcome[1].get('失败阶段','待定位') for outcome in outcomes.values() if outcome[0]=='失败')
    stage_summary=' · '.join(f'{escape(stage)} {total}' for stage,total in stages.items()) or '无已判定失败'
    rows=[]
    def h(value):
        return escape(str(value),quote=True)
    for case in cases:
        cid=case['id']
        state,notes,files=outcomes[cid]
        facts=h(json.dumps(notes,ensure_ascii=False,indent=2)) if notes else ''
        links=[]
        for file in files:
            try:
                relative=Path(os.path.relpath(run_dir/file,report_dir)).as_posix()
                links.append(f'<a href="{h(quote(relative))}">{h(file)}</a>')
            except ValueError:
                links.append(h(file))
        evidence='、'.join(links)
        rows.append(f'<tr><th scope="row">{h(cid)}</th><td>{h(case["level"])}</td><td>{h(case["title"])}</td>'
                    f'<td>{h(state)}</td><td><pre>{facts}</pre><span>{evidence}</span></td></tr>')
    summary=' · '.join(f'{h(state)} {n}' for state,n in counts.items())
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>知我实测报告</title>
    <style>body{{font:15px/1.6 system-ui,sans-serif;margin:36px auto;padding:0 20px;max-width:1040px;color:#262724}}
    table{{border-collapse:collapse;width:100%}} th,td{{padding:7px 9px;text-align:left;border-bottom:1px solid #d9ded8;vertical-align:top}}
    pre{{white-space:pre-wrap;overflow-wrap:anywhere;margin:0}} h1{{margin-bottom:9px}}</style>
    <main><h1>知我实测报告</h1><p>{summary}</p><p>已判定 {coverage} · 通过率 {rate}</p>
    <p>失败分类 {stage_summary} · 证据不全 {counts['证据不全']}</p>
    <p>通过率按已判定的通过和失败计算。字段相符的结果仍需复核。</p>
    <table><thead><tr><th>用例</th><th>级别</th><th>测试</th><th>结果</th><th>差异及证据</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table></main></html>'''


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('observed',type=Path,nargs='?')
    cli.add_argument('--verdicts',type=Path)
    cli.add_argument('--output',type=Path,required=True)
    args=cli.parse_args()
    cases=read(ROOT/'03_功能测试集/cases.json')['cases']
    answers=read(HIDDEN/'reference.json')['answers']
    paths={source['file']:key for key,source in read(HIDDEN/'source-map.json').items()}
    results=read(args.observed).get('cases',{}) if args.observed else {}
    reviews=read(args.verdicts).get('cases',{}) if args.verdicts else {}
    run_dir=args.observed.resolve().parent if args.observed else ROOT
    if (set(results)|set(reviews))-answers.keys():
        cli.error('记录或复核中包含未知编号')
    outcomes={case['id']:classify(case,answers[case['id']],results.get(case['id']),paths,run_dir,reviews.get(case['id']))
              for case in cases}
    args.output.write_text(render(cases,outcomes,run_dir,args.output.resolve().parent),encoding='utf-8')


if __name__=='__main__':
    main()
