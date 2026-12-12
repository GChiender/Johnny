# 验证与复现

在仓库根目录执行。除网页脚本语法检查使用 Node.js 外，前四条命令只需 Python 3.11+，不需要宿主账号。

```sh
python -B -X utf8 -m johnny check
python -B -X utf8 -m unittest discover -s unit_tests -t .
python -B -X utf8 -m unit_tests.task_20261212_johnny_desk.check_local
python -B -X utf8 -m unit_tests.task_20261213_johnny_lab.check_install
node --check johnny/web/app.js
```

## 首次发布前的单元测试记录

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
