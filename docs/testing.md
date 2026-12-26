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
python -B -X utf8 -m unit_tests.task_20261226_johnny_adapt.check_adapt
python -B -X utf8 -m unit_tests.task_20261226_johnny_pulse.check_service
python -B -X utf8 -m johnny tour
node --check johnny/web/app.js
node --check johnny/web/reading.js
node --check johnny/web/clock.js
node --test unit_tests/task_20261226_johnny_schedule/check_calendar.cjs
node --test unit_tests/task_20261226_johnny_studio/check_studio.cjs unit_tests/task_20261226_johnny_judgment/check_judgment.cjs
```

## v0.3.0 本机验证

Python 本轮新增 **317 / 317**，完整回归 **756 / 756**。Node.js 新增 **15 / 15**，含日历的完整回归 **23 / 23**。四组通过率均为 **100%**，失败 0、错误 0、跳过 0。跳过项不计入执行数。Windows 上使用未装 PDF 依赖和装有依赖的 Python 环境分别复查，不重复累计。未测行覆盖率。浏览器、真实数据和集成检查另列。

| 范围 | 场景 | 首轮 RED 通过 / 执行 | 末轮 GREEN 通过 / 执行 | 所有轮次 |
| --- | --- | --- | --- | --- |
| 项目事实与历史 | [计划](../unit_tests/task_20261226_johnny_recall/test_plan.json) | 0/20 | 48/48 | [记录](../unit_tests/task_20261226_johnny_recall/RESULTS.json) |
| 简称学习 | [计划](../unit_tests/task_20261226_johnny_adapt/test_plan.json) | 0/27 | 31/31 | [记录](../unit_tests/task_20261226_johnny_adapt/RESULTS.json) |
| 配对实验 | [计划](../unit_tests/task_20261226_johnny_discovery/test_plan.json) | 0/33 | 50/50 | [记录](../unit_tests/task_20261226_johnny_discovery/RESULTS.json) |
| 资料查证 | [计划](../unit_tests/task_20261226_johnny_inquiry/test_plan.json) | 0/36 | 36/36 | [记录](../unit_tests/task_20261226_johnny_inquiry/RESULTS.json) |
| 持续检查 | [计划](../unit_tests/task_20261226_johnny_pulse/test_plan.json) | 0/18 | 48/48 | [记录](../unit_tests/task_20261226_johnny_pulse/RESULTS.json) |
| 研究工作台 | [计划](../unit_tests/task_20261226_johnny_studio/test_plan.json) | 0/10 | 10/10 | [记录](../unit_tests/task_20261226_johnny_studio/RESULTS.json) |
| 跨任务复盘 | [计划](../unit_tests/task_20261226_johnny_reflection/test_plan.json) | 10/26 | 34/34 | [记录](../unit_tests/task_20261226_johnny_reflection/RESULTS.json) |
| 判据和批量检索 | [计划](../unit_tests/task_20261226_johnny_judgment/test_plan.json) | 7/24 | 24/24 | [记录](../unit_tests/task_20261226_johnny_judgment/RESULTS.json) |
| 技能与后续任务 | [计划](../unit_tests/task_20261226_johnny_transfer/test_plan.json) | 3/25 | 25/25 | [记录](../unit_tests/task_20261226_johnny_transfer/RESULTS.json) |
| 隔离演示 | [计划](../unit_tests/task_20261226_johnny_showcase/test_plan.json) | 1/11 | 11/11 | [记录](../unit_tests/task_20261226_johnny_showcase/RESULTS.json) |

各组先让目标断言在旧行为上失败，再实现和复查。上表按 Python 用例计，扩展用例后的红绿轮次、失败用例名及原始报告摘要见各组记录。复盘组首轮实现少算了超出上限的任务数。演示测试的模拟服务一度返回不可序列化对象，改成与真实服务一致的空返回值后重跑。Node 的两组新测试首轮分别通过 1/11、2/4，末轮 11/11、4/4。原始运行日志、临时数据库和机器绝对路径不发布。

### 学习和查证是否有效

- **简称的合成对照。** 在 6 个主题上，用已确认的选择建立候选并检验，再用 12 个不同问法、6 个原名查询和 6 个无关查询复查。前 18 项的首选命中从 6/18 提升至 18/18，无关项两轮均为 6/6 不推荐。新增冲突会暂停，撤回冲突后可恢复。见[固定样本与检查](../unit_tests/task_20261226_johnny_adapt/check_adapt.py)。这是受控样本，不能推出真实用户命中率或模型能力变化。
- **批量检索。** `python -m unit_tests.task_20261226_johnny_judgment.check_batch` 用 180 份合成完成回执和 28 个问题，交错运行逐项和批量方法各 5 次，比较排序、片段与出处。本次 Windows 本机中位耗时分别为 5084.86 ms 和 475.16 ms，结果相同。当时同机还在运行回归测试，耗时会随环境变化，未设置速度验收线。
- **无预设问题读两篇公开论文。** 用[上轮论文版本](#两篇论文抽查)运行 `python -m unit_tests.task_20261226_johnny_inquiry.check_library 2303.04137v5.pdf 2304.13705v1.pdf`，需[可选依赖](guide.md#启用文本型-pdf)。首版在两篇论文中都选择了第 1 页，容易把背景和普通转折当作研究发现。改进后 Diffusion Policy 取第 6 页 90 行和第 13 页 54 行，ACT 取第 9 页 31 行和 42 行。另查“成功率”，全部六段引文在抽取文字的对应页行核对通过，移除资料后消失。页行依赖 PDF 版本和提取器。这里只验证原文位置，没有认定两个段落必然属于同一实验。

### 公开机器人观测

从 UCI 下载 [Wall-Following Robot Navigation Data](https://archive.ics.uci.edu/dataset/194/wall%2Bfollowing%2Brobot%2Bnavigation%2Bdata) 的原始 ZIP，在本地运行下面的命令。数据作者、改动与许可见[来源](sources.md#v03-的持续研究)。[预设协议](../unit_tests/task_20261226_johnny_discovery/test_plan.json)和[独立复算脚本](../unit_tests/task_20261226_johnny_discovery/check_sonar.py)均在仓库内。

```sh
python -B -X utf8 -m unit_tests.task_20261226_johnny_discovery.check_sonar uci194.zip
```

使用 5456 条测量中的 24 列传感器读数，不读取导航类别。目标是用其他读数离线估计 US1。原顺序前 3328 条探索，留空 128 条，后 2000 条复核。按连续 64 条分组，组内按样本数加权，组间等权，最后不满 64 条的组也计一组。单组单条件允许的最大退化为 0.25，最小组均改善为 0.005。

在 57 个探索假设中，3 个达到筛选要求。选出一个候选。当 US2 与 US24 的差的绝对值不超过 0.5 时用两者的平均值，否则沿用 US2。加入留出观测后，假设、候选和探索统计未改变。32 个留出组有 31 组命中，组均绝对误差由 **0.888527 降到 0.876298**，相对下降约 **1.38%**。最差单组单条件退化 0.188188。直接对原始测量逐行复算的改善量与程序一致。

连续测量可能高度相关。这个结果只说明该段记录中的离线估计表现。未评估实际传感器失灵、闭环导航、统计显著性或真实设备安全。

### 服务、界面和兼容性

- `check_service` 用四个进程竞争一份观测，仅提交一次。没有网页请求时，在另一客户端补充事实，真实回环服务仍会查证和回访。复核跨重启暂停、跨来源提交拒绝、移除后草稿失效、有序关闭和 SQLite 完整性。首轮在 Windows 退出时暴露数据库连接未及时关闭，修订后正常回收。
- Chrome 通过真实网页完成录入资料、暂停恢复、修订、查看历史、简称学习、试算、复演、追加反例、撤回、生成草稿。用 320、375、390、520、820、920、1110、1360 像素宽度复查导航和页面。首轮在窄屏发现菜单横向截断，复查未超宽。另在演示项目导入与移除 ACT 全文，退出后确认临时目录已回收。没有发送模型请求。
- 把两个原版技能 ZIP 和 v0.2.0 工作台 ZIP 放到本地，执行 `python -m unit_tests.task_20261226_johnny_transfer.check_upgrade Johnny-skills-v0.1.0.zip Johnny-skills-v0.2.0.zip Johnny-v0.2.0.zip`。脚本检查官方文件摘要后在临时目录运行旧版。预览不改文件，正式升级分别更换 9/8 项，逐项核对备份，重复安装均跳过 20 项。通过旧工作台写入合成项目来验证任务、偏好、依据和新记忆的接续。旧版已丢弃的材料无法补回。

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
