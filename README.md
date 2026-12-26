# Johnny

[![Johnny CI](https://github.com/GChiender/Johnny/actions/workflows/ci.yml/badge.svg)](https://github.com/GChiender/Johnny/actions/workflows/ci.yml)
[![License MIT](https://img.shields.io/badge/license-MIT-3952db.svg)](LICENSE)

面向机器人和 AI 研究者的个人助手。把“周五前读完这篇论文”变成一张能接着做的任务，把“值得复现吗”拆成原文证据、对照条件与一次可证伪的实验。

**20 个可独立安装的技能 · 10 个离线科研工具 · Python 3.11+ · PDF 支持可选 · 无模型 API Key**

[快速上手](#快速上手) · [研读论文](#研读论文) · [科研工具](#从论文到机器人) · [使用手册](docs/guide.md) · [参考来源](docs/sources.md) · [测试方法](docs/testing.md)

![Johnny 的新任务页，演示项目中有三项研究任务](docs/desktop.png)

## 快速上手

```sh
git clone https://github.com/GChiender/Johnny.git
cd Johnny
python -m johnny check
python -m johnny serve
```

用当前电脑的浏览器打开 [127.0.0.1:7731](http://127.0.0.1:7731/)。如果系统命令是 `python3`，请替换上面的 `python`。无需安装依赖。默认在本机整理任务、给出技能建议和计算科研数据。

1. 输入“下周三下午两点提醒我准备组会”，核对时间建议后点选并保存。到期会在开启的页面显示。
2. 输入“继续上次的组会”或“今天先做什么？”。打开任务可以改期、补充要求、逐轮核对依据和下载记录。
3. 在「实验室」选择「Agent 评测」，把样例的 `k` 从 2 改成 1，重新计算。用摘要起草任务，编辑后再决定是否保存或交给模型。

## 研读论文

打开「论文研读」→「试读示例」，对照两份合成的抓取实验。一个报告仿真成功率，另一个报告遮挡下的实机结果。先看试次数和适用条件，再决定能否比较。勾选两侧的原文，可下载 Markdown 笔记或起草一个有出处的后续任务。

![两份合成实验按同一问题并排展示，标出仿真、实机和试次数差异](docs/reading.png)

也可以粘贴正文、拖入 UTF-8 文稿或在命令行检索。网页最多同时阅读三篇。PDF 需在运行 Johnny 的环境中[安装可选依赖](docs/guide.md#启用文本型-pdf)。检索在本机完成。没有 OCR，页码按文件顺序，图表和公式请回原文复核。

```sh
python -m johnny read skills/johnny-paper-reader/references/push-t.md --question "成功率" --format md
```

## 交给模型之前

### 让 Codex 分析或起草

需要已用 ChatGPT 登录的官方 Codex CLI。在终端按 Ctrl+C 停止上一个服务，指定要处理的**可信项目目录**，再打开同一网址。

```sh
python -m johnny --project . serve --codex
```

只有点击「交给 Codex」或执行 `ask` / `run` 才发送任务。调用会使用订阅额度。Johnny 请求只读分析，支持后台处理、追问、查看依据和继续补充；「保存任务」只写入本地数据库。详见[发送范围与运行边界](docs/guide.md#哪些信息会发送)。

### 只把技能带到其他项目

```sh
python -m johnny install
```

安装到用户目录下的 `.agents/skills`。再次安装会跳过一致的副本，遇到不同内容先报错。已有 v0.1.0 的用户可先执行 `python -m johnny install --upgrade --preview`，核对[升级与备份方式](docs/guide.md#移植与卸载)。也可用 `--dest` 指定目录，或直接复制一个完整的 [skills](skills) 子目录。重新打开支持 Agent Skills 的客户端，在新会话中试用以下请求。

- `$johnny-paper-reader 精读 arXiv:2303.04137v5。哪一条脚注会改变我对复现成本的估计？`
- `$johnny-agent-architect 设计一个组会助手。查论文可直接做，邮件只能起草。给出超时后的恢复规则。`
- `$johnny-robot-agent $johnny-ros2-audit 评审这份离线巡检回放，区分过期观测和坐标系错误。`

独立技能遵循各自宿主的权限。项目记忆、后台任务和网页由配套的 Johnny 程序提供。

## 从论文到机器人

每项都带 `SKILL.md`、可编辑的 `assets/example.json` 和独立的 `scripts/analyze.py`。点击名称可查看具体输入、方法与适用范围。

| 想判断的问题 | 专项技能 | 本地计算 |
| --- | --- | --- |
| 哪条证据决定是否复现？ | [johnny-paper-reader](skills/johnny-paper-reader/SKILL.md) | 核对版本、定位、主张与访问层级 |
| 两篇论文能否放在一张表里？ | [johnny-literature-map](skills/johnny-literature-map/SKILL.md) | 版本去重、按评价协议分组 |
| 这批文献里有哪些新工作？ | [johnny-frontier-radar](skills/johnny-frontier-radar/SKILL.md) | 比对题录快照，区分新增和修订 |
| 预算能跑完哪些对照？ | [johnny-experiment](skills/johnny-experiment/SKILL.md) | 生成运行清单，查划分重叠和耗时 |
| 均值相似会不会掩盖失败？ | [johnny-reproduce](skills/johnny-reproduce/SKILL.md) | 配对种子、误差方向、容差与缺测 |
| 工具超时后还能继续吗？ | [johnny-agent-architect](skills/johnny-agent-architect/SKILL.md) | 静态检查权限、预算、重试与副作用 |
| 一次成功和稳定完成差多少？ | [johnny-agent-eval](skills/johnny-agent-eval/SKILL.md) | 计算 pass@k、pass^k、违规与延迟 |
| 这帧数据能证明决策结果吗？ | [johnny-robot-agent](skills/johnny-robot-agent/SKILL.md) | 回放离线事件，追踪时序和中断 |
| ROS 2 两端约定一致吗？ | [johnny-ros2-audit](skills/johnny-ros2-audit/SKILL.md) | 静态核对类型、部分 QoS 和 TF 树 |
| 哪种扰动导致局部退化？ | [johnny-sim2real](skills/johnny-sim2real/SKILL.md) | 逐条件配对，列出缺测、异常及延迟 |

试一次不经过模型的评测。

```sh
python -m johnny lab agent-eval --demo
python -m johnny lab robot-agent skills/johnny-robot-agent/assets/example.json
```

合成样例里，两项任务各试三次，分别通过两次和一次。每项抽两次，按任务等权计算，至少成功一次的估计为 **83.3%**，两次都成功只有 **16.7%**。[计算口径](skills/johnny-agent-eval/references/metrics.md)和[实验室界面](docs/lab.png)可供复核。这些数字仅描述样例。

## 跨项目的十个通用技能

| 用途 | 技能 |
| --- | --- |
| 日程、交接与复盘 | [johnny-assistant](skills/johnny-assistant/SKILL.md) · [johnny-brief](skills/johnny-brief/SKILL.md) · [johnny-self-improving](skills/johnny-self-improving/SKILL.md) |
| 从需求到验证 | [johnny-plan](skills/johnny-plan/SKILL.md) · [johnny-build](skills/johnny-build/SKILL.md) · [johnny-debug](skills/johnny-debug/SKILL.md) · [johnny-verify](skills/johnny-verify/SKILL.md) |
| 设计、调研与积累方法 | [johnny-ui-ux](skills/johnny-ui-ux/SKILL.md) · [johnny-research](skills/johnny-research/SKILL.md) · [johnny-skill-forge](skills/johnny-skill-forge/SKILL.md) |

每个 Johnny 任务加载个人助手、自我改进和最多三个专项技能。可以把“先给页码”限定在论文精读。交给 Codex 前可展开查看本次参考的项目记忆。

在答复下方选择反馈，你的评价优先于该任务的自评。同类遗漏在三个不同的已完成任务中出现后，Johnny 才启用预写的复核提示。可在[项目记忆](docs/guide.md#让反馈在项目里生效)查来源或撤回。模型权重和宿主规则保持原样。

## 范围与贡献

参考 [ChatGPT dot 的任务跟进方式](https://help.openai.com/zh-hans-cn/articles/20001530-getting-started-with-your-dot)。当前实现面向单机单人，提醒依赖打开的页面，执行需要本机服务。未提供云端常驻、跨应用代办、后台推送、模型训练或机器人控制。论文工具帮助核对材料，真实性仍需对照原文。

欢迎用可公开的反例、精简数据和测试改进本项目。请先读[贡献指南](CONTRIBUTING.md)。代码和原创技能按 [MIT](LICENSE) 许可发布。
