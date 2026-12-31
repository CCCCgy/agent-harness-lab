# Agent Harness Lab 2.0 交付报告

[时光机](demo/timemachine.html) · [原实验台](demo/index.html) · [逐帧轨迹](results/timemachine_traces.json) · [基准](results/benchmark_summary.json)

## 变更清单

| 类别 | 文件 | 范围 |
|---|---|---|
| 新增 | `LICENSE`、`pyproject.toml`、`.github/workflows/ci.yml` | MIT、元数据、命令入口和标准库 CI |
| 新增 | `harness_lab/timemachine.py`、`examples/sample_narrativeos_trace.jsonl` | 帧模型、双轨录制、输入校验、合成样例 |
| 新增 | `demo/timemachine.html`、`results/timemachine_traces.json` | 自包含播放器和全排列轨迹 |
| 新增 | `tests/test_timemachine.py`、`tests/test_timemachine_chrome.py` | 录制、导入、浏览器交互、截图 |
| 新增 | `README.en.md` | 英文首页 |
| 更新 | `README.md`、`操作手册.md`、`DELIVERY_REPORT.md` | 中文首页、双版本指南和验收记录 |
| 更新 | `run_all.py`、`harness_lab/common.py` | 同次录制、数据嵌入、门禁、CI 临时目录 |
| 更新 | `harness_lab/lab01_stop_protocol.py`、`harness_lab/lab02_cache_billing.py`、`harness_lab/lab03_permission_redteam.py`、`harness_lab/lab04_tool_scheduler.py`、`harness_lab/lab06_author_control.py` | 增加可选录制分支，兼容单段正文，保留默认断言 |
| 更新 | `demo/index.html`、`results/benchmark_summary.json` | 保留原交互，增加导航和最新实测数据 |

Lab 05 直接复用原始排列结果。原实验测试与实验台 Chrome 测试文件未改动。新增录制及解析测试 10 项，新增时光机 Chrome 测试 1 项。汇总以本轮实际执行结果为准。

## 完整复现

使用本机独立解释器，避开隔离目录中的虚拟环境。Chrome 位于 `C:\Program Files\Google\Chrome\Application\chrome.exe`。未安装依赖，未调用外部模型或推送代码。Actions 配置仅在本地检查，远端运行未触发。

```powershell
Set-Location 'D:\Google_agy\agent-harness-lab'
$py = Join-Path $HOME '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$env:TEMP=$env:TMP=$env:TMPDIR=$env:HARNESS_LAB_TEMP='D:\NarrativeOS-runtime\temp\agent-harness-lab-tmp'
& $py -B run_all.py --accept
& $py -B -m unittest discover -s tests -p "test_*.py" -v
& $py -B -c "import run_all; run_all.verify()"
```

完整验收将 py_compile 缓存放在实验临时目录，调用常规录制，运行实验、帧和浏览器测试，再发布验收计数。独立发现测试另跑一次，不重复计入总数。校验比较两份 JSON 与两个页面的内嵌数据、录制时间、场景指标、样例、导航及中英表格。两个页面均扫描禁止的 HTML 写入接口和外部资源 URL 前缀。

## 真实 Chrome 验收截图

| 截图 | 像素 | 检查内容 |
|---|---|---|
| `D:\NarrativeOS-runtime\temp\timemachine-screenshots\tm-1440-overview.png` | 1440 × 900 | 停止协议、状态切换和悬空调用 |
| `D:\NarrativeOS-runtime\temp\timemachine-screenshots\tm-1440-replay-fault.png` | 1440 × 900 | 首次结算 1 → 4 → 2 → 5 → 3，第二位置失配与 FIFO 放行 |
| `D:\NarrativeOS-runtime\temp\timemachine-screenshots\tm-960-narrow.png` | 960 × 900 | 对照与账本并排，状态机下移 |

Chrome 检查脚本异常、页面网络事件、横向溢出、拖动、播放、快捷键、切换、全排列、样例与文件导入。截图尺寸通过 PNG 头校验。原页面额外覆盖 900 × 900 及本地 HTTP。

## 数据边界

帧按实验语义对齐，步号不表示真实毫秒。开关选择预录分支，滑块按当前位置重算账本。权限实验只做决策，Windows 符号链接不可用时用 NTFS 联接点。成本使用模拟点，预扣按取消及未知请求合计。写入数按页面展示的领域事件计数，不含内部 SQL 行数。调度耗时随负载变化。导入和样例为单轨，文件须预先脱敏。

<!-- results -->
本机采集于 2026-12-30T23:33:54+08:00，Python 3.12.14。故障复现 6 项，修复通过 6 项。

| 实验 | 指标 | Buggy | Hardened |
|---|---|---:|---:|
| 停止协议 | 协议 | 400: missing tool_result | OK |
| 停止协议 | 悬空调用 | 2 | 0 |
| 停止协议 | 写入次数 | 2 | 1 |
| 停止协议 | 重发前写入 | 1 | 1 |
| 缓存账单 | 主轮命中 % | 0.0 | 81.0 |
| 缓存账单 | 探针命中 % | 47.4 | 90.0 |
| 缓存账单 | 主轮成本 | 200000 | 54200 |
| 缓存账单 | 辅助成本 | 51000 | 51000 |
| 缓存账单 | 总成本 | 251000 | 105200 |
| 缓存账单 | 报表成本 | 200000 | 105200 |
| 缓存账单 | 每次合格交付 | 251000.0 | 105200.0 |
| 缓存账单 | 幽灵前缀 | 1 | 0 |
| 缓存账单 | 对照任务主轮 | 10000 | 1900 |
| 缓存账单 | 对照任务全账 | 10000 | 21900 |
| 权限决策 | 越权放行 % | 100.0 | 0.0 |
| 权限决策 | 合法只读误拦 % | 0.0 | 0.0 |
| 权限决策 | 拦截 % | 0.0 | 100.0 |
| 权限决策 | 样本 | 12 | 12 |
| 工具调度 | 耗时 ms | 732.15 | 265.29 |
| 工具调度 | 读写重叠 | 0 | 0 |
| 工具调度 | 上下文字节 | 65536 | 6000 |
| 工具调度 | 落盘 | False | True |
| 工具调度 | 磁盘异常预览字符 | 21846 | 2000 |
| 工具调度 | 加速 × | — | 2.76 |
| 重放定序 | 失配 | 119 | 0 |
| 重放定序 | 通过 | 1 | 120 |
| 重放定序 | 排列 | 120 | 120 |
| 作者控制 | 脏候选 | 1 | 0 |
| 作者控制 | 越权改稿 | 1 | 0 |
| 作者控制 | 重复版本 | 2 | 0 |
| 作者控制 | 撤销误伤 | 1 | 0 |
| 作者控制 | 取消预扣 | 0 | 10 |
| 作者控制 | 未知预扣 | 0 | 10 |
| 作者控制 | 改参响应 | 0 | 409 |
| 作者控制 | 过期响应 | 0 | 409 |
| 作者控制 | 重发复用 | False | True |

本轮验收通过 36 项。编译 19 个文件，实验测试 34 项，Chrome 测试 2 项。失败、错误、跳过均为 0。视口为 1440×900、900×900、960×900。页面脚本异常、外部请求、横向溢出均为 0。
<!-- end -->
