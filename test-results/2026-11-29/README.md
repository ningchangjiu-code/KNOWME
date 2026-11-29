# KNOWME 桌面真实场景测试结果

实测时间为 2026-11-29 至 2026-11-30（北京时间）。被测安装包版本为 0.27.0，Build ID 为 `e2c4562d28a389403497897dfa76b1d3bcc0abeda3daa4de9e52c1aa7dd94ffc`。

## 基准结果

| 状态 | 用例数 |
| --- | ---: |
| 通过 | 0 |
| 失败 | 18 |
| 阻塞 | 9 |
| 未运行 | 8 |
| 证据不全 | 39 |
| 待人工复核 | 1 |

75 项基准中保存了 54 项真实 AI 回答。已判定样本通过率为 0%。另有 13 项独立扩展用例，全部未运行。

## 完成的核验

- 回归测试 12/12 通过。
- Import-Only 包含 74 份原始资料。主工作空间核对 73 份，独立工作空间核对 1 份。
- 75 行基准台账、63 行回答证据、74 行来源核对和 13 行扩展用例已写入 XLSX。
- HTML 报告内 158 个相对链接均能解析到本目录中的证据或扩展集文件。
- 原始资料 SHA-256、证据文件存在性、评分范围和 XLSX 结构校验通过。

## 测试边界

应用只导入了 `KNOWME-Import-Only.zip` 中的原始资料。`source-review` 保存测试题、参考答案和独立评审材料，没有导入被测应用。

阶段白名单驱动自检通过。安装版导入流程实际按阶段文件夹一次导入，所以本轮不能据此证明产品具备逐用例文件级隔离。其他阻塞和证据缺口详见 HTML 报告。

## 文件

- [完整 HTML 报告](KNOWME-实测报告.html)
- [XLSX 证据表](KNOWME-实测证据.xlsx)
- [75 项台账 CSV](case-ledger.csv) 和 [JSON](case-ledger.json)
- [扩展测试集](扩展测试集/扩展用例.json) 和 [标准答案](扩展测试集/标准答案.json)
- [全量校验结果](validation.json) 与 [校验脚本](validation.py)
- `evidence/` 保存回答、索引快照和截图。
- `source-review/` 保存测试工程及独立评审材料。

## 复核命令

```powershell
python -X utf8 -m unittest discover -s "source-review/06_回归测试" -v
python -X utf8 validation.py
```
