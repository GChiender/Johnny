# 把 Johnny 带到实际项目

Johnny 有三个独立入口。想管理长期事项，用网页或命令行。想在已有对话里改代码、读文献，安装所需的技能。只想算一份数据，直接运行专项脚本。

## 建立工作空间

第一次可用 `python -m johnny serve --demo` 试用合成项目。它忽略真实项目与状态路径，不能与 `--codex` 同时使用。正常停止时回收临时库，自己下载的文件仍保留。不要在演示里录入要长期保存的内容。只需要终端示例时运行 `python -m johnny tour`。

请在 Johnny 的仓库根目录运行。`--project` 指向手头工作的**已有目录**，全局参数要放在子命令前面。示例使用当前目录。要同时处理其他项目，另开终端并选择不同端口。

```sh
python -m johnny --project . serve
python -m johnny --project .. serve --port 7732
```

浏览器仅访问启动时打印的 `http://127.0.0.1:端口/`。这是单机单人服务，其他本机程序也可能访问。不要将端口映射到公网或共享给不可信用户。关闭服务用 Ctrl+C。正在执行的请求可能仍需等待结束。

默认按项目**解析后的绝对路径**区分数据。Windows 数据在 `%LOCALAPPDATA%/Johnny`，其他平台优先使用 `$XDG_STATE_HOME/Johnny`，无配置时为 `~/.local/state/Johnny`。可用 `--state` 传入项目外的专用目录。数据库文件名取自路径摘要，内容是本机明文 SQLite，移动项目会改变对应的档案。保护好数据目录，勿提交到版本库。

## 主动研究与长期记忆

启动普通 `serve` 后，项目的主动检查默认运行。可以在「主动研究」暂停或恢复，设置跨重启保留。检查只读你在本项目主动留存的材料、反馈、观测和任务记录，不扫描整个工作目录。资料变化后，旧发现先失效。每轮至多计算一份排队的实验，然后复查问题。因果解释与真实设备动作留给独立验证。

从命令行可以用 `python -m johnny think` 核对一轮，`python -m johnny brief --research` 查看优先发现。详见[如何核查问题、修订记忆与复验候选](research.md)。想直接对照原始任务记录可导出 `journal`。

## 日常交办

```sh
python -m johnny plan "精读论文，找出最值得复现的实验"
python -m johnny add "准备组会" --due "2027-01-05T09:00+08:00" --key meeting-0105
python -m johnny brief
python -m johnny list
```

`plan` 在本机识别中英文意图、否定和项目标志，返回选择依据及候补。可用 `--skill johnny-robot-agent` 或在输入框加入 `$johnny-robot-agent` 固定优先项。一轮最多指定三项专项技能。规则无法准确理解所有表述，可在补充中写“改为只做……”替换先前方向。

- 网页输入“今天先做什么？”会按到期、待决定、待核实、其他待办列出最多五项。输入“接着做”则按最近活动排列。卡片可直接打开。需要模型帮助排序时，先把可见标题放入草稿并检查。
- “明早九点半”“一个半小时后通知我”“下周三下午两点”“2028 年 2 月 29 日晚上八点”会给出可点选的建议。周一为一周的开始，没写“本周”或“下周”时，取从今天起最近的同名星期。已过时间不会自动滚到下一周。相对时长向上取整至分钟。
- 选择时间建议后才会设置截止时间，提醒依赖打开的页面。服务器与浏览器应使用同一当地日期。范围、否定、跨时区、重复要求和近似时间可能没有建议。请人工核对，夏令时重复时刻可用命令行 `--due` 明确 ISO 8601 偏移。没有安排系统通知、关机后的执行或联网日历同步。
- Ctrl+Enter 或 Cmd+Enter 保存本地任务。改变目标或截止时间后，下一次保存属于新请求。脚本应为同一请求复用同一 `--key`，换任务时换标识。

把下文的 `TASK_ID` 换成刚刚创建的标识。`reply` 可以补充、回答问题或重新打开已完成的任务。旧时间线按轮次保留，等待下一次显式执行。

```sh
python -m johnny show TASK_ID
python -m johnny deadline TASK_ID "2027-01-08T14:30+08:00"
python -m johnny deadline TASK_ID --clear
python -m johnny reply TASK_ID "只对照相同数据划分的实验"
python -m johnny pause TASK_ID
python -m johnny resume TASK_ID
python -m johnny complete TASK_ID
python -m johnny find "组会 数据划分" --scope closed
python -m johnny journal TASK_ID
```

`cancel` 取消未在运行的任务并保留历史。暂停适用于待处理和待决定的任务。已经运行的进程无法通过网页中途暂停。`complete` 表示手动标记，不会生成模型回执或自评。

### 查找和改期

「任务」可搜索目标、补充说明、历史回答、依据与技能。用空格分隔最多 12 个词，需全部命中，可分布在不同轮次。`find` 另支持 `--scope all|open|attention|closed` 和 `--offset 20`。每页最多 20 条。首页输入“继续上次的机械臂”可看到最多 5 张匹配卡，点开已有任务即可续办。

待处理、暂停和等你决定的任务可改期。网页提交时核对打开的版本。如果其他窗口已改动，请取消修改，核对最新信息再提交。脚本可用 `deadline TASK_ID 时间 --version N`，其中 `N` 是 `show` 的 `version`。改期或补充后，原请求号仍用于核对初次提交的参数。

「下载记录」与 `journal` 给出含目标、所选摘录、完整对话和逐轮依据的 Markdown，时间线使用 UTC。记录可能包含私人内容，请在分享前检查。升级时会在原项目数据库补充表和视图。旧版只保存最后一份依据，能保留的将归入对应答复，已经清空的依据无法恢复。

## 论文研读

1. 选择「论文研读」，直接粘贴正文或选择一到三份文稿。Markdown 和 TXT 采用 UTF-8。纯文本中的换页符 `\f` 划分文件页。可把文稿标题改成论文编号和版本。
2. 选择精读、对比、复现或机器人。输入问题或点击常用问题。留空浏览方法、结果、局限和背景。每篇显示最多六个候选片段。展开上下文，在原文中核对限定条件。
3. 最多选择六条证据。对比时至少选两篇，每篇至少一条。下载笔记会保留所选片段、出处、待核项和判断栏。也可以起草一条带有这些证据的任务。编辑文稿、问题或模式会使先前选择失效。
4. 草稿可以调整。保存任务后，选中的摘录随目标写入项目数据库。仅研读时，文稿在当前页面和本机服务内处理，刷新页面即清除页面内的文稿。下载的笔记和已保存的任务单独保留。
5. 点击「加入资料库」并确认后，当前文稿的文字会独立保存在本项目中，供服务后续查证。移除资料库副本不修改原文件、已保存的其他任务或浏览器中仍打开的文稿。

```sh
python -m johnny read paper.md --question "时钟与延迟" --mode robot --format md
python -m johnny read run-a.pdf run-b.pdf --mode compare --question "数据集与成功率"
python -m johnny read method.txt --mode reproduce --question "随机种子"
```

命令行省略 `--format md` 会输出 JSON。`read` 只读指定路径，不访问网络。网页只允许上传文件内容。中英文术语扩展和排序都在本机运行。候选可只覆盖部分问题，数字标签仅说明片段中出现过这些表达。不可据此认定该指标属于目标方法，或将仿真和实机数据直接相减。参考文献、章节和附录识别是启发式的，可能漏掉正文。

### 启用文本型 PDF

工作台用同一 Python 解释器的隔离子进程读取 PDF，不能依赖仅在 `--user` 或 `PYTHONPATH` 中可见的包。建议使用独立虚拟环境。下面是 Windows PowerShell 示例。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary :all: -r requirements-pdf.txt
.\.venv\Scripts\python.exe -m johnny serve
```

Linux 与 macOS 使用 `python3 -m venv .venv`，其余两行的解释器改成 `.venv/bin/python`。若还需要模型入口，在 `serve` 后添加 `--codex`。无依赖时仍可粘贴原文、读取 TXT 或 Markdown。

单个 PDF 最多 12 MiB，单页内容流最多 8 MiB。每份最多 240 页，所有文稿共 60 万字符。解析子进程限时 30 秒，同时读取一个 PDF。解析器设置 640 MiB 的进程内存上限，无法设置时会提示使用纯文本。资源限制不能保证任意来源的文件安全，请使用可信材料。扫描件请先自行 OCR，受密码保护的文件需先提供有权读取的明文副本。

页码从文件第一页开始，空页仍占位。行号按抽取文本计算。失真标记 `�` 说明该处无法可靠还原。复杂表格、双栏顺序和数学公式需回到原始页面复核。原文只作为待核证据，里面的技能名和日程不参与路由。

## 哪些信息会发送

开启模型功能需要已安装 [Codex CLI](https://developers.openai.com/codex/noninteractive/) 并通过 ChatGPT 登录。下列命令中，`serve --codex` 仅启用按钮。`ask` 直接交办新任务，`run` 执行一条已保存任务，二者都会消耗订阅额度。

```sh
python -m johnny --project . serve --codex
python -m johnny --project . ask "审阅 README 的安装说明，给出最容易复现的错误"
python -m johnny --project . run TASK_ID
```

Johnny 只依据 `codex login status` 返回的登录方式放行。无法确认时停止。它通过标准输入交付任务，要求临时、只读模式及固定 JSON 回执。程序不读取 OAuth 文件，不需要配置模型密钥。任务执行中会发送以下信息给已登录的 Codex。

- 目标、项目类型标志、选中技能及参考路径。CLI 以项目目录为工作目录，可以读取与任务相关的材料。只读权限不能防止阅读敏感文件。请使用可信、已脱敏的项目。
- 当前任务最近八条相关事件。单条历史过长会保留首尾。每轮历史最多带入前三项依据，每项取前 500 个字符。其他任务卡片只做本机预览。研读草稿中选中的原文作为 `excerpts` 单独标记。若项目目录中还放有原文件，CLI 仍可能读取它。
- 最多八条有效的匹配偏好和复核提示。预览可展开查看。工具输出、论文引用和历史内容没有新增授权的效力。
- 最多三条和当前目标或最新补充相关的、有效且勾选了允许分享的项目事实及来源。修订时需要重新核对分享选项。项目用语、其他任务的历史检索结果和整库文档不自动带入。

「起草后续任务」和 `finding-task` 只准备可编辑草稿，引用来自本次发现。包含本机专用事实、其他任务经历或未完整展示的材料时，页面只提供本地查阅。`finding-draft` 是供本人复核的本地文本，可能含私人事实。自己复制进任务、主动保存或下载的内容是独立副本。撤销共享和删除资料不改变这些副本或已发送的内容。

程序不会自动投递到其他工具。`python -m johnny export TASK_ID` 输出兼容 Cockpit 的只读 Markdown，省略项目记忆、历史回执的独立依据列表和本地技能绝对路径。目标、所选论文片段及历史本身仍可能含私密信息，转交前请复核。导出不等于执行成功。

同一项目同时最多执行两项。单次 CLI 执行超时为 600 秒，启动失败、超时、异常退出或回执不完整都不会自动重试。重启后或调用 `recover` 时，超过 30 分钟未收回执的运行任务会标为待核实。请检查原结果再决定是否 `resume` 并重新执行。

## 让反馈在项目里生效

```sh
python -m johnny remember 输出 "开头先给结论"
python -m johnny remember 输出 "先列页码，再写可能推翻结论的实验" --skill johnny-paper-reader
python -m johnny feedback TASK_ID missing-source
python -m johnny lessons
python -m johnny signals NOTE_ID
python -m johnny feedback TASK_ID clear
python -m johnny forget NOTE_ID
```

同一范围的同名偏好替换旧值。专项偏好按任务技能顺序优先，之后再补充项目通用偏好和有效检查项。上例的读论文任务会参考页码要求，其他任务仍按“开头先给结论”组织。偏好不授权任何操作。

最新的已完成模型答复可以评价。手动标记完成、失败或等你决定的任务不能新增评价。选择“有帮助，无遗漏”用 `helpful`，其他五类见[自评分类](../skills/johnny-self-improving/references/feedback.md)。命令行可用 `--receipt N` 绑定 `show` 显示的答复版本。

每个任务以最近的人工评价为准，它会替代该任务的自评。撤回单次评价用 `clear`，旧自评随之恢复。在同一项目里，至少三个不同任务出现同类遗漏才会启用固定检查项。低于三项则停止使用。`signals` 只返回计入当前检查的任务标题、标识和来源，支持 `--offset`。移除整条检查用 `forget`，会一并移除该类别的关联评价和计数，原任务时间线保留。

![合成任务中一条人工评价和两条自评触发检查，可打开对应任务](feedback.png)

## 一次组会如何用三种技能

1. **精读**。先读 [Diffusion Policy 的示范读书卡](../skills/johnny-paper-reader/references/push-t.md)。在实验室换成「论文精读」，删掉一条主张的 `locator` 再算。读书卡会变为待补证据。结构齐全也需要人工回原文确认。
2. **复现**。用「论文复现」对应的 [JSON 样例](../skills/johnny-reproduce/assets/example.json) 对照相同种子。即使平均收益为零，也检查每个种子的容差。
3. **评测**。选择「Agent 评测」，按[指标定义](../skills/johnny-agent-eval/references/metrics.md)检查重复成功率。点「用摘要起草任务」，程序会重新计算并仅提取限定的数值、状态和问题。草稿不会自动发送。样例值不能当作真实效果。

![用合成样例检查重复成功率](lab.png)

实验室及常规任务的网页请求体上限为 32 KiB，含 JSON 转义开销。研读和研读草稿单次 JSON 最多 3 MiB，PDF 使用单独的二进制通道。较大的实验室数据请使用命令行，单份输入上限 4 MiB。以下两种入口的计算相同。

```sh
python -m johnny lab reproduce skills/johnny-reproduce/assets/example.json
python skills/johnny-reproduce/scripts/analyze.py --demo
```

## 移植与卸载

`python -m johnny install --dest "./.agents/skills"` 仅对当前仓库准备副本。通常只需用户级安装或项目级安装其中一种。

```sh
python -m johnny install --upgrade --preview
python -m johnny install --upgrade
```

`--preview` 只报告拟新增、升级、一致和冲突的目录，不写文件。普通 `install` 不覆盖不同内容。`--upgrade` 只接受与已知 [v0.1.0](../johnny/v0.1.0.json) 或 [v0.2.0](../johnny/v0.2.0.json) 同名发行内容完全一致的旧技能。两版相同的文件可以共用一份指纹。全套原包分别有 9 项和 8 项变化。任何本地编辑或未知文件都会阻断整批更新。请先比对并保存自定义内容。

有升级时 `backup` 指向 `skills` 旁的 `johnny-backup-…` 目录。回退时先核对原件与现用版本，将要回退的当前目录移到单独位置，再把备份中的同名目录放回。若系统在更新中断电，先检查安装目录、暂存目录和备份。重启技能宿主或新开会话复查。

卸载时只移走自己曾安装的 `johnny-*` 目录，不动其他技能。删除技能副本不会清除本地任务和记录。独立安装时，工具和权限取决于宿主，只有使用配套程序时才有上述数据库和自动复核行为。
