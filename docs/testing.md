# 验证与复现

在仓库根目录执行。Python 部分使用 3.11 或更高版本，网页脚本检查和本地日历测试使用 Node.js 20 或更高版本。无需宿主账号。

```sh
python -B -X utf8 -m johnny check
python -B -X utf8 -m unittest discover -s unit_tests -t .
python -B -X utf8 -m unit_tests.task_20261212_johnny_desk.check_local
python -B -X utf8 -m unit_tests.task_20261213_johnny_lab.check_install
python -B -X utf8 -m unit_tests.task_20261226_johnny_reading.check_reading
python -B -X utf8 -m unit_tests.task_20261226_johnny_continuity.check_continuity
python -B -X utf8 -m unit_tests.task_20261226_johnny_feedback.check_feedback
node --check johnny/web/app.js
node --check johnny/web/reading.js
node --check johnny/web/clock.js
node --test unit_tests/task_20261226_johnny_schedule/check_calendar.cjs
```

## v0.2.0 本机验证

本次新增 **224 / 224** 项 Python 单测，通过率 **100%**。含首次发布的 215 项，完整回归 **439 / 439**，通过率 **100%**。两者均为失败 0、错误 0、跳过 0。浏览器日历逻辑由 Node 独立运行 **8 / 8** 项，通过率 **100%**，失败 0、错误 0、跳过 0。未测量代码行覆盖率。不同解释器的重复运行不累加。

| 工作流 | 行为计划 | 首轮 RED 通过 / 执行 | 末轮 GREEN 通过 / 执行 | 失败 / 错误 / 跳过 | 所有轮次 |
| --- | --- | --- | --- | --- | --- |
| 论文研读和布局 | [计划](../unit_tests/task_20261226_johnny_reading/test_plan.json) | 1 / 22 | 82 / 82 | 0 / 0 / 0 | [记录](../unit_tests/task_20261226_johnny_reading/RESULTS.json) |
| 任务接续与证据 | [计划](../unit_tests/task_20261226_johnny_continuity/test_plan.json) | 3 / 21 | 50 / 50 | 0 / 0 / 0 | [记录](../unit_tests/task_20261226_johnny_continuity/RESULTS.json) |
| 日程提示 | [计划](../unit_tests/task_20261226_johnny_schedule/test_plan.json) | 2 / 34 | 36 / 36 | 0 / 0 / 0 | [记录](../unit_tests/task_20261226_johnny_schedule/RESULTS.json) |
| 人工反馈 | [计划](../unit_tests/task_20261226_johnny_feedback/test_plan.json) | 0 / 24 | 32 / 32 | 0 / 0 / 0 | [记录](../unit_tests/task_20261226_johnny_feedback/RESULTS.json) |
| 技能与升级 | [计划](../unit_tests/task_20261226_johnny_skills/test_plan.json) | 3 / 24 | 24 / 24 | 0 / 0 / 0 | [记录](../unit_tests/task_20261226_johnny_skills/RESULTS.json) |

先用最小场景证明原行为不足，新增场景再做下一轮。历史包括未通过的 GREEN。接续曾从引用区取错标题，日程曾将星期名称和小时连读。日程首轮测试也把仍小于七天的 10001 分钟误列为非法，修为 10081 并增加 10080 的边界断言。每个目录的 `RESULTS.json` 保留运行标识、时间、计数和非通过用例。含本机路径的日志留在本地。

### 跨平台回归

首次[跨平台运行](https://github.com/GChiender/Johnny/actions/runs/51883632202)在日历步骤失败。网页复用了启动时区的时间格式，切换到上海后，标签仍可能显示前一天。现在标签与输入框使用同一套本地日期和时间。以 UTC 启动 Node，覆盖切换时区、跨年、非整点时区和夏令时，修正前通过 5 / 8，修正后通过 8 / 8。

Windows 的临时目录可能以 8.3 短路径表示。用真实短路径重放升级与回退时，13 个测试中有 3 个未识别安装器使用的长路径。保留短路径输入，按实际目录核对备份和注入文件系统错误后，13 / 13 通过。以上记录分别在日程和技能目录的 `RESULTS.json` 内。

### 两篇论文抽查

使用已获准的 [Diffusion Policy v5](https://arxiv.org/abs/2303.04137v5) 和 [Learning Fine-Grained Bimanual Manipulation with Low-Cost Hardware v1](https://arxiv.org/abs/2304.13705v1)。先按[手册](guide.md#启用文本型-pdf)准备环境，将末尾两个参数替换为本机文件。脚本不下载论文，也不输出正文。

```sh
python -B -X utf8 -m unit_tests.task_20261226_johnny_reading.check_papers 2303.04137v5.pdf 2304.13705v1.pdf
```

| 文件 | 抽查问题与指定 PDF 页 |
| --- | --- |
| 2303.04137v5，19 页 | Push-T 成功率 9，推理延迟 4，随机种子 7，局限性 13 |
| 2304.13705v1，18 页 | ACT 成功率 9，动作序列 5，随机种子 9，局限性 10 |

Windows 本机使用 pypdf 7.4.2。8 个问题的候选均包含指定页。41 个候选片段的页码、起始行和原文可回查到解析后的文本。检查了两篇各勾选一条后的草稿。版面规则曾依据这两篇材料调整，属于开发回归。未测无关文献的召回率、正文与印刷版逐字一致性、回答正确率或通用推理能力。

### 工作台和恢复

- `check_reading` 在本机回环端口检查请求大小、来源、候选失效与起草不落库。不安装可选依赖时检查降级提示。安装后再次执行，启动真实解析进程，覆盖三页合成 PDF、空页、无文本、密码保护、超限和错误后的再次读取。
- `check_continuity` 从去掉新增证据表和请求表的临时库接续旧任务。六进程同时改期，1 项提交，5 项因版本过期被拒。核对重开后的两轮依据、重复请求与数据库完整性。
- `check_feedback` 让两个 HTTP 客户端同时评价同一答复。1 项生效，1 项因冲突被拒。第三份独立证据触发来源检查，撤回后回到待观察，下一次的任务上下文同步变化。这里的答复均为合成回执。
- 本机 Chrome 检查桌面和 320 像素视口。验证两篇导入、选择、笔记下载、起草、改期、旧版本冲突、目标与回答联合搜索、逐轮记录下载、专项偏好、评价来源和撤回。真实论文只生成未提交草稿，测试项目的任务和偏好计数均为零。
- 用上一版原始技能副本演练升级。5 项旧版已备份并逐字节核对，15 项无变化，再次安装写入 0 项。另用 Codex `skills/list` 分别检查临时安装和本机安装，均发现并启用 20 项。订阅登录状态单独检查，未发起模型生成。

## v0.1.0 首次发布前的单元测试记录

| 任务 | 行为计划 | 首轮 RED 通过 / 执行 | 末轮 GREEN 通过 / 执行 | 失败 / 错误 / 跳过 | 完整轮次 |
| --- | --- | --- | --- | --- | --- |
| 通用技能、任务和执行 | [计划](../unit_tests/task_20261212_johnny_core/test_plan.json) | 0 / 2 | 61 / 61 | 0 / 0 / 0 | [记录](../unit_tests/task_20261212_johnny_core/RESULTS.json) |
| 个人工作台 | [计划](../unit_tests/task_20261212_johnny_desk/test_plan.json) | 2 / 7 | 41 / 41 | 0 / 0 / 0 | [记录](../unit_tests/task_20261212_johnny_desk/RESULTS.json) |
| 科研技能和实验室 | [计划](../unit_tests/task_20261213_johnny_lab/test_plan.json) | 1 / 14 | 113 / 113 | 0 / 0 / 0 | [记录](../unit_tests/task_20261213_johnny_lab/RESULTS.json) |

最后一轮合计 **215 / 215，通过率 100%**。分母为实际执行的测试方法，不累加历史轮次、子断言和后面的独立验证。未测量代码行覆盖率。

[第一轮远程检查](https://github.com/GChiender/Johnny/actions/runs/49002847637)的 Ubuntu 任务通过，Windows 为 213 / 214。Windows 临时目录同时存在长、短两种路径写法。测试原来直接比较字符串形式，现要求执行目录与原始目录指向同一位置，且使用规范路径。新增测试同时验证别名共享任务和偏好、同名不同目录保持隔离。

三个首次 RED 分别复现了通用技能无法发现、时间建议缺失和科研意图选错技能。后续针对异常回执、并发提交、项目接续及样例转草稿增加反例。`RESULTS.json` 从各轮执行报告提取时间、计数、失败用例和退出状态。`expected_red` 仅在满足目标失败条件时为真。曾有两轮含测试错误，不计为合格 RED，修正后重新运行，历史均保留。包含本机路径的原始日志不公开。

## 独立验证

- `check_local` 在临时目录中启动六个原生进程竞争同一任务，期望只有一个成功领取。它另起回环 HTTP 服务，验证中文输入、拒绝跨来源提交、错误处理和关闭执行时的约束。
- 后台流程使用真实线程池与 SQLite，以固定的模拟 JSONL 替代模型传输，检查重复提交、等待决定、接续、三次遗漏的启用条件与撤销。它不能判断模型内容质量。
- `check_install` 在干净目录安装两次，在仓库外运行十个独立脚本的内置样例与指定文件，并验证黑白文字对比度。页面实际操作见[界面验收](../unit_tests/task_20261212_johnny_desk/界面验收.md)。
- 已安装 Codex CLI 的机器可在 `check_local` 后附加 `--codex`，用临时主目录和项目副本检查技能发现。附加 `--codex --installed` 则检查现有用户目录。该检查只调用 `skills/list` 协议，不创建模型对话。首次发布前在本机检查到 20 项 Johnny 技能启用。
- GitHub Actions 在 Ubuntu 和 Windows 上运行仓库内检查，结果见[工作流](https://github.com/GChiender/Johnny/actions/workflows/ci.yml)。

## 暂未验证

未进行真实模型生成质量评估、长时间负载和断电测试、完整安全审计、所有操作系统和浏览器组合、真实 ROS 2 中间件或机器人实测。论文定位示例经过人工抽查，脚本无法保证引文正确或算法可复现。
