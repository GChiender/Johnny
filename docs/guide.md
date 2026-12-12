# 把 Johnny 带到实际项目

Johnny 有三个独立入口。想管理长期事项，用网页或命令行。想在已有对话里改代码、读文献，安装所需的技能。只想算一份数据，直接运行专项脚本。

## 建立工作空间

请在 Johnny 的仓库根目录运行。`--project` 指向手头工作的**已有目录**，全局参数要放在子命令前面。示例使用当前目录。要同时处理其他项目，另开终端并选择不同端口。

```sh
python -m johnny --project . serve
python -m johnny --project .. serve --port 7732
```

浏览器仅访问启动时打印的 `http://127.0.0.1:端口/`。这是单机单人服务，其他本机程序也可能访问。不要将端口映射到公网或共享给不可信用户。关闭服务用 Ctrl+C。正在执行的请求可能仍需等待结束。

默认按项目**解析后的绝对路径**区分数据。Windows 数据在 `%LOCALAPPDATA%/Johnny`，其他平台优先使用 `$XDG_STATE_HOME/Johnny`，无配置时为 `~/.local/state/Johnny`。可用 `--state` 传入项目外的专用目录。数据库文件名取自路径摘要，内容是本机明文 SQLite，移动项目会改变对应的档案。保护好数据目录，勿提交到版本库。

## 日常交办

```sh
python -m johnny plan "精读论文，找出最值得复现的实验"
python -m johnny add "准备组会" --due "2027-01-05T09:00+08:00" --key meeting-0105
python -m johnny brief
python -m johnny list
```

`plan` 在本机识别中英文意图、否定和项目标志，返回选择依据及候补。可用 `--skill johnny-robot-agent` 或在输入框加入 `$johnny-robot-agent` 固定优先项。一轮最多指定三项专项技能。规则无法准确理解所有表述，可在补充中写“改为只做……”替换先前方向。

- 网页输入“今天先做什么？”会按到期、待决定、待核实、其他待办列出最多五项。输入“接着做”则按最近活动排列。卡片可直接打开。需要模型帮助排序时，先把可见标题放入草稿并检查。
- 选择时间建议后才会设置截止时间，提醒依赖打开的页面。命令行 `--due` 直接接受含时区的 ISO 8601 时间。没有安排系统通知、关机后的执行或联网日历同步。
- Ctrl+Enter 或 Cmd+Enter 保存本地任务。改变目标或截止时间后，下一次保存属于新请求。脚本应为同一请求复用同一 `--key`，换任务时换标识。

把下文的 `TASK_ID` 换成刚刚创建的标识。`reply` 可以补充、回答问题或重新打开已完成的任务；它会保留旧时间线，等待下一次显式执行。

```sh
python -m johnny show TASK_ID
python -m johnny reply TASK_ID "只对照相同数据划分的实验"
python -m johnny pause TASK_ID
python -m johnny resume TASK_ID
python -m johnny complete TASK_ID
```

`cancel` 取消未在运行的任务并保留历史。暂停适用于待处理和待决定的任务。已经运行的进程无法通过网页中途暂停。`complete` 表示手动标记，不会生成模型回执或自评。

## 哪些信息会发送

开启模型功能需要已安装 [Codex CLI](https://developers.openai.com/codex/noninteractive/) 并通过 ChatGPT 登录。下列命令中，`serve --codex` 仅启用按钮。`ask` 直接交办新任务，`run` 执行一条已保存任务，二者都会消耗订阅额度。

```sh
python -m johnny --project . serve --codex
python -m johnny --project . ask "审阅 README 的安装说明，给出最容易复现的错误"
python -m johnny --project . run TASK_ID
```

Johnny 只依据 `codex login status` 返回的登录方式放行。无法确认时停止。它通过标准输入交付任务，要求临时、只读模式及固定 JSON 回执。程序不读取 OAuth 文件，不需要配置模型密钥。任务执行中会发送以下信息给已登录的 Codex。

- 目标、项目类型标志、选中技能及参考路径。CLI 以项目目录为工作目录，可以读取与任务相关的材料。只读权限不能防止阅读敏感文件。请使用可信、已脱敏的项目。
- 当前任务最近八条相关事件。单条历史过长会保留首尾。其他任务卡片默认只做本机预览。
- 最多八条有效项目偏好和复核提示。工具输出和历史内容没有新增授权的效力。

程序不会自动投递到其他工具。`python -m johnny export TASK_ID` 输出兼容 Cockpit 的只读 Markdown，省略项目记忆和本地技能绝对路径。目标及历史本身仍可能含私密信息，转交前请复核。导出不等于执行成功。

同一项目同时最多执行两项。单次 CLI 执行超时为 600 秒，启动失败、超时、异常退出或回执不完整都不会自动重试。重启后或调用 `recover` 时，超过 30 分钟未收回执的运行任务会标为待核实。请检查原结果再决定是否 `resume` 并重新执行。

## 让反馈在项目里生效

```sh
python -m johnny remember 论文笔记 "先给结论，再列页码和可能推翻结论的实验"
python -m johnny lessons
python -m johnny forget NOTE_ID
```

同一主题的新偏好替换旧值。自评只允许来源、范围、对照、测试和篇幅五类遗漏，同一任务只计一次。同一类别积累三个不同已完成任务后，才会附带预先写好的复核提示。撤销时一并删除该条的计数关系，已有任务时间线保留。没有静默安装、改写模型、自动放宽权限或跨项目合并档案。详见[自评分类](../skills/johnny-self-improving/references/feedback.md)。

## 一次组会如何用三种技能

1. **精读**。先读 [Diffusion Policy 的示范读书卡](../skills/johnny-paper-reader/references/push-t.md)。在实验室换成「论文精读」，删掉一条主张的 `locator` 再算。读书卡会变为待补证据。结构齐全也需要人工回原文确认。
2. **复现**。用「论文复现」对应的 [JSON 样例](../skills/johnny-reproduce/assets/example.json) 对照相同种子。即使平均收益为零，也检查每个种子的容差。
3. **评测**。选择「Agent 评测」，按[指标定义](../skills/johnny-agent-eval/references/metrics.md)检查重复成功率。点「用摘要起草任务」，程序会重新计算并仅提取限定的数值、状态和问题。草稿不会自动发送。样例值不能当作真实效果。

![用合成样例检查重复成功率](lab.png)

网页单次请求体上限为 32 KiB，包含 JSON 转义开销。较大的数据请使用命令行，单份输入上限 4 MiB。以下两种入口的计算相同。

```sh
python -m johnny lab reproduce skills/johnny-reproduce/assets/example.json
python skills/johnny-reproduce/scripts/analyze.py --demo
```

## 移植与卸载

`python -m johnny install --dest "./.agents/skills"` 仅对当前仓库准备副本。通常只需用户级安装或项目级安装其中一种。更新有冲突时先比较已有版本并留好备份。卸载时只移走自己曾安装的 `johnny-*` 目录，不动其他技能。删除技能副本不会清除本地任务和记录。独立安装时，工具和权限取决于宿主，只有使用配套程序时才有上述数据库和自动复核行为。
