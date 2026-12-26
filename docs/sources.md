# 研究来源和改写思路

第一轮调研在 2026 年 12 月 12 日至 13 日进行。用 [Find Skills](https://skills.sh/vercel-labs/skills/find-skills) 检索同类项目，再回到技能正文、仓库说明、论文和官方文档。安装量仅用于筛选候选。这里记录哪些原则影响了实现，以及如何独立验证。

```sh
npx skills find superpowers
npx skills find "ui ux pro max"
npx skills find "self improving"
npx skills find "personal assistant"
npx skills find "literature review"
npx skills find "agent development"
npx skills find "robotics testing"
```

这些检索需要联网和 Node.js，运行 Johnny 不需要它们。外部技能不随包分发，用户无需安装这些项目。Johnny 的中文指令、软件实现、样例与验证场景独立编写。外部链接中的内容适用各自的许可。

## v0.3 的持续研究

本轮于 2026 年 12 月 26 日查阅。以下资料用于设计取舍。实现和测试示例由 Johnny 项目独立编写，没有移植论文模型或复用其基准成绩。

| 参考 | 影响的设计 | 保留的限制 |
| --- | --- | --- |
| [OpenAI · Getting started with your dot](https://help.openai.com/en/articles/20001530-getting-started-with-your-dot) | 从一次委托延续到材料变化后的回访。用户可以修正记忆、静音一条发现或暂停项目检查。 | 只在本机进程运行时工作。未接云电脑、跨应用授权与主动外发。 |
| [LongMemEval](https://arxiv.org/abs/2410.10813) | 分别测试多轮提取、时间回看、事实更新、无依据时不作答。 | 使用项目自身的可复现实例，未运行 LongMemEval 数据集。 |
| [Generative Agents](https://arxiv.org/abs/2304.03442) | 观察、回忆、归纳，再用新材料验证。两次相关工作遇到相同澄清时，先查现有证据能否补齐。 | 使用可追踪的任务事件与检索规则，不模拟人格。 |
| [Reflexion](https://arxiv.org/abs/2303.11366) | 把反馈转成有条件的后续改进，区分模型自评、用户标注与后续实际检验。 | 更新项目索引与检查项，不修改模型权重。 |

[Wall-Following Robot Navigation Data](https://archive.ics.uci.edu/dataset/194/wall%2Bfollowing%2Brobot%2Bnavigation%2Bdata) 由 A. Freire、M. Veloso 和 G. Barreto 于 2009 年提供给 UCI Machine Learning Repository，源数据 [DOI 10.24432/C57C8W](https://doi.org/10.24432/C57C8W)，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。Johnny 的[复算示例](testing.md#公开机器人观测)重新定义了传感器估计目标、条件与时间分组，只公布汇总指标和变换代码。原始数据未纳入仓库，数据的许可独立于程序的 MIT 许可。

## 个人助手与通用技能

| 参考 | 在 Johnny 中的取舍 |
| --- | --- |
| [ChatGPT dot 入门指南](https://help.openai.com/zh-hans-cn/articles/20001530-getting-started-with-your-dot) | 借鉴跨回合委托、活动时间线、待决问题和用户反馈。本地服务负责持续处理，未接云电脑和第三方应用。 |
| [Superpowers](https://github.com/obra/superpowers) · [技能入口](https://skills.sh/obra/superpowers/using-superpowers) | 将需求澄清、最小可验收改动、先失败再实现、调试和交付核实分别写成技能，按任务组合。 |
| [UI/UX Pro Max](https://skills.sh/nextlevelbuilder/ui-ux-pro-max-skill/ui-ux-pro-max) · [Frontend Design](https://skills.sh/anthropics/skills/frontend-design) · [Web Design Guidelines](https://skills.sh/vercel-labs/agent-skills/web-design-guidelines) | 从使用场景确定视觉、交互与可访问性，再以断点和实际状态验收。独立实现 [sRGB 对比度工具](../skills/johnny-ui-ux/scripts/contrast.py)，参考 [WCAG 2.2](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)。 |
| [Planning with Files](https://skills.sh/othmanadi/planning-with-files/planning-with-files) · [Personal Assistant](https://skills.sh/ailabs-393/ai-labs-claude-skills/personal-assistant) · [Proactive Agent](https://skills.sh/halthelobster/proactive-agent/proactive-agent) | 持久记录目标、未决项、回执和接续条件。用本地事务管理重复领取和意外中断。 |
| [Self-Improving + Proactive Agent v1.2.16](https://clawhub.ai/ivangdavila/skills/self-improving) | 阅读其自我纠正、反思和分层记忆思路。原包面向另一宿主，Johnny 默认载入自主实现的 [johnny-self-improving](../skills/johnny-self-improving/SKILL.md)。固定五类、三项任务和八条上下文是本项目选择，便于撤销、验证和解释。 |
| [Codex Skills](https://developers.openai.com/codex/skills/) · [非交互模式](https://developers.openai.com/codex/noninteractive/) | 技能名用小写连字符，界面显示名使用 Johnny 前缀，脚本相对路径可独立安装。执行校验最终结构化回执。 |

## 科研与机器人

| 方法背景 | 手头要验证的事 |
| --- | --- |
| [Literature Review](https://skills.sh/k-dense-ai/scientific-agent-skills/literature-review) · [PRISMA 2020](https://www.prisma-statement.org/prisma-2020-checklist) | 记录检索与排除理由、版本、可比性。离线清单只覆盖给定材料。 |
| [实验设计](https://github.com/lingzhi227/agent-research-skills/blob/main/skills/experiment-design/SKILL.md) · [NeurIPS 论文检查清单](https://neurips.cc/public/guides/PaperChecklist) | 从主张倒推必要条件、预算、分母与复现缺口。 |
| [Agent Development](https://skills.sh/anthropics/claude-plugins-official/agent-development) · [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) · [HumanEval](https://arxiv.org/abs/2107.03374) · [τ-bench](https://arxiv.org/abs/2406.12045) | 将触发范围、工具契约、环境终态、失败与重复可靠性分开验证。 |
| [Robotics Testing](https://github.com/arpitg1304/robotics-agent-skills/blob/main/skills/robotics-testing/SKILL.md) · [Sim2Real Gauntlet](https://github.com/google-deepmind/robotics-antigravity-plugin/blob/main/plugins/robotics/skills/sim2real-gauntlet/SKILL.md) | 将仿真、回放、干扰条件与未知项分别记录，输出仅供复核。 |
| [ROS 2 QoS](https://design.ros2.org/articles/qos.html) · [REP 103](https://github.com/ros-infrastructure/rep/blob/master/rep-0103.rst) · [REP 105](https://github.com/ros-infrastructure/rep/blob/master/rep-0105.rst) | 提取可静态检查的接口子集，说明[未覆盖的运行条件](../skills/johnny-ros2-audit/references/ros.md)。 |

论文检索与科研技能组织参考了 K-Dense 的相关工作。Kassis, T., Agarwal, V., He, Y., Patel, D., & Brueckner, A. M. (2026). *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents.* [arXiv:2609.00065](https://doi.org/10.48550/arXiv.2609.00065).

论文精读示例使用 Chi 等人的 [Diffusion Policy: Visuomotor Policy Learning via Action Diffusion，v5](https://arxiv.org/abs/2303.04137v5)，对照了文中方法、仿真指标、表注与实测判据。仓库只提供原创摘要和定位，没有分发论文文件。其他计算样例作为方法演示。

v0.2 研读页还用 Zhao 等人的 [Learning Fine-Grained Bimanual Manipulation with Low-Cost Hardware，v1](https://arxiv.org/abs/2304.13705v1) 检查双栏、表格、章节识别和附录召回。复现步骤见[两篇论文抽查](testing.md#两篇论文抽查)。工作台的示例为另写的合成材料。

可选 PDF 组件来自 [pypdf 的 PyPI 发行包](https://pypi.org/project/pypdf/)，用[锁定的版本与校验值](../requirements-pdf.txt)安装。处理文本型页面时保留文件页序。有关扫描件、公式、表格和阅读顺序的局限，参见 [pypdf 文本提取说明](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)。
