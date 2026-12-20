# Voice Agent Handbook

中文 · [English](README.en.md) · [在线文档](https://wananing.github.io/voice-agent-handbook/)

<img src="./assets/hero-banner.png" alt="Voice Agent Handbook — 从原理到实践，构建真正可用的实时语音 Agent" width="100%">

本仓库是一份实时语音 Agent 的系统架构与开源实现分析文档，面向从事语音交互系统设计、开发与选型的工程师，包含以下两部分内容：

1. **链路架构与核心机制**：对比级联（STT → LLM → TTS）、半级联、端到端语音模型（S2S）与原生全双工四类架构的适用边界，并拆解端点判停、打断与上下文截断、首音延迟控制、工具调用收口、会话恢复、音频前处理与系统评测七项核心机制的技术方案。
2. **开源项目源码对照**：针对 28 个开源语音项目（涵盖编排框架、全双工模型、端到端音频模型、ASR、TTS、判停/VAD、音频处理及硬件端固件），对照上述七项机制核查其具体实现。所有结论均定位至源文件路径、函数或类名，并注明所依据的 Git commit。

除直接浏览仓库内的 Markdown 文件外，也可通过[在线文档站](https://wananing.github.io/voice-agent-handbook/)进行全文检索，或使用[首音延迟预算计算器](https://wananing.github.io/voice-agent-handbook/01-foundations/calculator)估算分段耗时。

## 背景与核心问题

文本 Agent 可以在完成完整推理后再输出回复，而实时语音 Agent 通常需要在用户停止说话后约 1 秒内给出可感知的音频反馈，否则用户会认为设备无响应或连接中断。这一延迟约束决定了语音交互系统的整体分层与状态机形态，ASR 与 TTS 只是链路中的局部组件。

本手册围绕以下三个工程问题展开（对应的专题分析见 [`02-architectures/essays/`](02-architectures/essays/)）：

1. **级联链路的首音延迟构成**：级联链路由端点判停、ASR、LLM、TTS 与下行播放五段串行组成。以一套按键式语音设备的基准链路为例，三个模型自身的首包耗时合计约 1.0 s，但端到端有内容首音达 3.6 s；额外耗时主要来自静音超时等待、整句转写定稿等待、整句 TTS 合成、连接建立及端侧播放缓冲。通过流式识别预建连、LLM/TTS 连接预热、首短语切分与句间预合成，将非必要等待移出关键路径后，在不更换模型的前提下，理论首音可降至 1.1–1.4 s（该区间为基于分段耗时的推算值，尚未完成端到端实测验证）。详见 [级联架构的首音优化](02-architectures/essays/cascade-first-audio-optimization.md)、[cascade](02-architectures/cascade.md) 与 [first-audio](03-mechanisms/first-audio.md)。
2. **半级联与混合路由的工程前提**：单一模型难以同时兼顾首音延迟、复杂推理能力与语音自然度。端到端 S2S 在常规对话回合中延迟最低、副语言表现更自然，但缺乏出声前的文本审核层，且工具回合耗时最高；文本链路支持出声前内容控制且工具处理更快，但增加了一段 TTS 合成耗时。工程上的折中方式是在回合粒度进行动态路由（常规对话走 S2S，事实查询与工具调用走文本链路），其成立依赖四项前提：音色一致、本地维护权威上下文记录、确定性的路由规则，以及预先探明的上游协议能力位。详见 [半级联与混合架构](02-architectures/essays/half-cascade-hybrid-architecture.md)、[half-cascade](02-architectures/half-cascade.md) 与 [state-and-context](02-architectures/state-and-context.md)。
3. **端到端 S2S 模型的推理能力外置**：同代 S2S 模型的综合推理与指令遵循能力弱于文本模型，但差距因任务类型而异。在 63 句冻结语料的单步工具选择盲测中，S2S 原生 Function Calling 准确率为 81%，与小型文本模型（84%）接近；真正拉开差距的是多步推理、长上下文保持以及对未提供事实的幻觉抑制。较为成熟的工程方案由 S2S 承担实时交互与语调表达，将状态管理、前置校验与复杂推理外置到确定性的工具层和后台文本模型。由于每次外置都会引入一次工具回合，而 S2S 工具回合的回传再生成比普通回合慢约 1.2 s，能力外置需要配合"静默收口 + 本地模板或本地 TTS 播报"，以避免二次模型生成带来的额外延迟。详见 [S2S 架构下的智力外置](02-architectures/essays/s2s-intelligence-externalization.md)、[s2s](02-architectures/s2s.md) 与 [tool-calls](03-mechanisms/tool-calls.md)。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/latency-timeline-dark.svg">
  <img alt="级联、半级联、S2S 三种链路从用户停止说话到播出首个有内容音频的分段耗时分解" src="./assets/latency-timeline-light.svg" width="100%">
</picture>

图中实线框表示实测数据，虚线框表示理论推算值或设计目标值；数据口径说明见后文。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/s2s-tool-closure-dark.svg">
  <img alt="S2S 工具回合收口策略对比：标准回传再生成（约 2.1 s）与静默收口加本地模板或 TTS 直报（约 1.15–1.30 s）及打断收口不变量" src="./assets/s2s-tool-closure-light.svg" width="100%">
</picture>

## 阅读与检索路径

文档按五层结构组织，可根据具体需求选择切入路径：

- **按技术机制查阅**：排查端点判停方案、打断后上下文截断策略或工具回合延迟成因等问题时，从 [03-mechanisms](03-mechanisms/) 进入。每篇机制文档末尾均附有 28 个开源项目的实现方式与代码路径对照表。
- **按开源项目查阅**：了解特定框架或模型的内部实现（如 `pipecat` 的管道打断帧传播机制、`livekit-agents` 的 `RealtimeModel` 上下文同步方式）时，从 [04-projects](04-projects/) 进入。各项目文档采用统一结构，逐项说明七个核心机制的代码实现。
- **按业务场景选型**：进行新项目架构评估时，从 [decision-guide](05-comparison/decision-guide.md) 进入。该页包含八项需求边界问题、选型决策树及六类典型场景的参考组合与已知限制。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/handbook-map-dark.svg">
  <img alt="手册五层结构、机制页与项目页的交叉引用关系" src="./assets/handbook-map-light.svg" width="100%">
</picture>

## 配套运行时：voice-agent-kit

本仓库聚焦架构原理与源码对照，不包含运行时代码。配套仓库 [voice-agent-kit](https://github.com/wananing/voice-agent-kit)（Python 包名 `vak`）依据本手册归纳的协议与模块规范提供了可执行的参考实现，涵盖设备回合协议（`va/1`）、打断与代际冲刷、输出仲裁、工具调用收口、会话重建与分段延迟追踪（trace），支持在四种链路形态间切换配置：

- 默认内置离线模拟组件，无需配置外部 API 密钥即可在本地运行完整的回合、打断与工具调用流程；
- 配置云厂商或自托管服务凭据后，可通过 `vak bench` 测量当前网络环境下的分段首包延迟，并通过 `vak trace summarize` 汇总回合耗时分布；
- 附带首音对照实验指南，说明各项延迟优化的开启位置与定量验证方法。

初次接触实时语音系统的读者，建议先阅读 [01-foundations](01-foundations/) 了解基础术语与延迟预算，再通过 `voice-agent-kit` 观察单轮对话与打断的状态流转，随后按具体问题查阅 [03-mechanisms](03-mechanisms/)。

## 目录结构

- **[01-foundations](01-foundations/)（基础概念）**：界定后续章节共用的工程术语与度量口径，包括音频采样率与分帧编码、流式 ASR 的首字延迟与定稿延迟、流式 TTS 的三种形态、VAD 与语义判停的职责边界、WebSocket 与 WebRTC 的传输特性对比，以及单轮对话的延迟预算拆解。
- **[02-architectures](02-architectures/)（架构模式）**：前四篇分别论述[级联](02-architectures/cascade.md)、[半级联](02-architectures/half-cascade.md)、[端到端 S2S](02-architectures/s2s.md) 和[原生全双工](02-architectures/full-duplex.md)四类链路的拓扑结构与优缺点；后三篇讨论独立于具体链路的公共架构约束，包括[回合模型](02-architectures/turn-model.md)（帧级 `turn_id` 绑定与明确终态）、[话筒归属与输出仲裁](02-architectures/floor-control.md)（发声授权、代际编号与队列冲刷）以及[状态与上下文管理](02-architectures/state-and-context.md)（本地权威状态记录与上游镜像重建）。`essays/` 目录收录四篇深度专题（含 [OpenAI Skydive 实时音视频桌面控制架构剖析](02-architectures/essays/openai-skydive-live-computer-use.md)）。
- **[03-mechanisms](03-mechanisms/)（核心机制）**：分别探讨[判停](03-mechanisms/turn-detection.md)、[打断与截断](03-mechanisms/interruption.md)、[首音优化](03-mechanisms/first-audio.md)、[工具回合](03-mechanisms/tool-calls.md)、[会话恢复与上下文同步](03-mechanisms/session-recovery.md)、[音频前处理](03-mechanisms/audio-preprocessing.md)及[评测方法](03-mechanisms/evaluation.md)。每篇均按"问题定义 → 主流技术路线与代价 → 开源项目实现对照 → 场景选型建议"的结构编排。
- **[04-projects](04-projects/)（开源项目实现分析）**：覆盖 28 个开源仓库，按职责分为八类：编排框架（6 个）、开源全双工（2 个）、端到端音频模型（3 个）、ASR（4 个）、TTS（6 个）、判停与 VAD（2 个）、音频前处理与传输（3 个）、硬件端与配套服务端（2 个）。每篇文档顶部均标注所分析的基准 commit。
- **[05-comparison](05-comparison/)（横向对比与选型指南）**：包括[编排框架对比矩阵](05-comparison/framework-matrix.md)、[开源模型与权重许可矩阵](05-comparison/model-matrix.md)及[选型决策指南](05-comparison/decision-guide.md)，区分架构层面的本质差异与工程实现进度差异。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/four-pipelines-dark.svg">
  <img alt="四类实时语音链路的拓扑结构、信号形态与控制权边界，以及跨链路通用的七项核心运行时机制" src="./assets/four-pipelines-light.svg" width="100%">
</picture>

## 代表性源码分析结论

以下结论均基于对应项目的源码核查或受控测试记录，括号内标注具体模块与基准 commit：

1. **`pipecat-flows` 独立包已于 1.4.0 停止演进并合入主库**：该仓库的 README、导入时的 `DeprecationWarning` 以及 `pyproject.toml` 中 `pipecat-ai>=1.4.0,<1.5.0` 的版本约束均表明，自 `pipecat-ai 1.5.0` 起流程编排模块已迁入主库 `pipecat.flows`，并新增了 YAML / JSON 声明式流程支持。新项目应直接使用 `pipecat` 主库。（[pipecat-flows](04-projects/frameworks/pipecat-flows.md)，commit `96223f4`）
2. **`livekit-agents` 已将纯文本判停插件标记为废弃，替换为音频原生 EOT 模型**：新版 `inference/eot/detector.py:TurnDetector` 截取末尾 1.2 s 的 16 kHz 音频进行端点预测（常量定义于 `transports.py:_CLIENT_BUFFER_SECONDS`，`languages.py:LOCAL_LANGUAGES` 中对应的中文阈值为 `0.355`，本地推理常驻内存约 108 MB），但其模型权重受 LiveKit Model License 约束，禁止脱离 LiveKit Agents 框架使用。若需宽松开源许可且支持中文微调的开放麦判停方案，可采用 BSD-2-Clause 许可的 `smart-turn` v3.2（官方公布的中文测试集 `n=929` 准确率为 85.79%）。（[turn-detection](03-mechanisms/turn-detection.md)，commit `e7e7783`）
3. **六个开源 TTS 项目中仅 CosyVoice 2/3 支持增量文本流式输入（`bistream`），但该模式不兼容 vLLM**：`Qwen2LM.inference_bistream` 按训练阶段 5:15 的比例交错消费文本与语音 token，其余五个 TTS 模型均要求一次性传入完整文本片段。但 `cosyvoice/cli/model.py` 中明确通过 `assert` 限制 `bistream` 模式无法启用 vLLM 加速，Triton 部署运行时亦未包含该路径。高并发部署场景需放弃 token 级文本流式输入，改为按短语切分请求并流式返回音频块。（[cosyvoice](04-projects/tts/cosyvoice.md)，commit `074ca6d`）
4. **`Qwen3-Omni` 与 `Step-Audio2 mini` 开源仓库仅支持整段音频输入，双向实时流式交互仅见于商业云接口**：`Qwen3-Omni` 本地 Web 示例需在录音结束后手动提交，`vllm serve` 仅加载 Thinker 模块并输出纯文本；`Step-Audio2` 支持 SSE 流式输出，但输入侧按 25 s 整块切分。`Ultravox` 仅输出文本流（`ultravox/inference/infer.py:LocalInference.infer_stream`），需外接 TTS 才能输出语音。（[model-matrix](05-comparison/model-matrix.md)）
5. **TEN Framework 在 Apache-2.0 之上附加了商业与终端部署限制**：其根目录 `LICENSE` 第 1 条禁止将软件部署至终端用户设备（含移动终端），并禁止以与 Agora 竞争的方式提供服务（注：独立的 `ten-vad` 仓库移除了终端设备部署限制，仍保留非竞争条款）。涉及端侧部署的选型需提前核查许可条款。（[ten-framework](04-projects/frameworks/ten-framework.md)，commit `ca00160c`）
6. **S2S 会话中的工具调用在被打断时同样必须显式收口**：实测记录显示，当工具结果已回传且模型正在播报时触发用户打断，若补发一条最小收口回执 `{"interrupted": true}`，后续回合在 20 次测试中全部正常恢复出声（20/20）；未补发时为 15/20（总计 40 次打断测试中发生死锁 0 次、重复调用 0 次）。即便工具结果改由本地 TTS 直接播报，上游的工具调用状态也必须先行闭合。（[tool-calls](03-mechanisms/tool-calls.md)）
7. **将短耗时工具委派给后台文本模型会显著增加端到端延迟**：`qwen-audio-agent` 的智能座舱基准测试统计了"用户语音结束至工具开始执行"的耗时（92 个工具回合，其中前台有效样本 90 个、后台委派有效样本 68 个），前台直连均值为 1.317 s，后台委派均值为 3.363 s（`examples/smart-cockpit/bench/results/voice-surface-short-20260911.json.md`）。因此延迟预算在 2 s 以内的单步工具调用适宜保留在前台处理。（[tool-calls](03-mechanisms/tool-calls.md)，commit `f6dd0e3`）
8. **`unmute` 的打断事件虽命名为 `unmute.interrupted_by_vad`，但内部并未运行 VAD 模型**：其两条打断触发路径均直接来自流式 STT 输出——机器播报期间 STT 产出新词（`_stt_loop`），或会话持续 3 s 后 STT 输出的停顿概率低于 0.4（`unmute_handler.py:UnmuteHandler.receive`）。阅读源码时不能仅凭事件命名推断架构实现。（[unmute](04-projects/full-duplex/unmute.md)，commit `e348e56`）
9. **不同框架关于"GPT-Live 是否支持工具静默收口"的结论差异源于所连接的后端接口不同**：`livekit-agents` 中的 `GPTLiveModel` 连接 `gpt-live-1` 的 `/live/sessions` 端点，该端点不支持在不触发回复的前提下闭合工具调用，传入 `reply_required=False` 仅会打印告警日志 `"GPT Live will answer it anyway"`（`gpt_live_model.py:_append_items`）；而 `qwen-audio-agent` 的同名适配器实际连接标准 OpenAI Realtime 接口（`wss://api.openai.com/v1/realtime`），发送 `function_call_output` 后不发送 `response.create` 即可实现静默收口。（[tool-calls](03-mechanisms/tool-calls.md)）
10. **S2S WebSocket 会话建立后再动态插入历史消息难以被模型稳定召回，历史上下文应在建连初始化阶段注入**：在断线重连后的上下文召回测试中（询问重连前告知的姓名，每组 6 次），建会话时一次性注入成对历史问答为 6/6 正确，基于会话 ID 续接为 1/6，建会话后逐条插入历史消息为 0/6。主流编排框架同样未走通中途注入路径，例如 `pipecat` 的 OpenAI Realtime 服务中 `_handle_messages_append` 仅留有一行 `NEED TO IMPLEMENT` 错误日志（`services/openai/realtime/llm.py`）。（[session-recovery](03-mechanisms/session-recovery.md)，commit `422ad13`）
11. **`Moshi` 目前仅适合作为原生全双工机制的研究参照**：其官方 `FAQ.md` 注明仅支持英语对话，不支持系统提示词注入与工具调用，且 PyTorch 服务端实现中的 `handle_chat` 使用全局 `asyncio.Lock` 互斥，单实例同一时刻只能处理一路连接。（[moshi](04-projects/full-duplex/moshi.md)，commit `e6a55d2`）
12. **`xiaozhi-esp32` 的设备通信协议不包含回合标识（`turn_id`），且参考服务端在打断时未按实际播放位置截断历史**：固件端仅依赖连接级 `session_id` 与本地 `Speaking` 状态门控过滤非播报期的下行音频包（`application.cc:OnIncomingAudio`）。当发生打断时，开源服务端 `xiaozhi-esp32-server` 会将 LLM 已生成的完整文本写入对话历史（`core/connection.py`），而设备端亦不回传实际播放进度，导致模型后续上下文与用户实际听到的内容不一致。（[interruption](03-mechanisms/interruption.md)，commit `8ce50d2` 与 `87c6df77`）

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/project-landscape-dark.svg">
  <img alt="手册所分析的 28 个开源项目在实时语音链路中的职责分布" src="./assets/project-landscape-light.svg" width="100%">
</picture>

## 数据来源与口径

文档中引用的定量数据严格区分以下三类口径：

- **实测数据**：采集自实际按键式语音设备的运行记录（以按键松开时刻为计时起点）。凡有明确样本量的测试均已注明样本数 `n`；少数早期从线上 trace 提取的 P50 观察值未留存样本量，仅作数量级参考。所有实测值均受限于特定的测试网络与上游配置。
- **仓库自述数据**：引自对应开源项目的 README、论文或基准测试文档，均标注原始出处。由于不同项目的测量起算点并不统一（例如六个 TTS 项目对"首包延迟"采用了四种不同定义），对比矩阵中专门列明了口径差异，不做脱离前提的横向折算。
- **代码推断与待确认项**：由静态源码阅读得出但尚未经运行实测验证的结论，或上游文档未明确披露的行为，统一标注为"待确认"。目前全库共有 218 处待确认标记；[选型决策指南 §5](05-comparison/decision-guide.md#5-本手册还没有数据支撑的决策点) 从中筛选出了 10 项直接影响架构决策的待实测课题（主流云端 S2S 的服务端判停关闭与静默收口能力、18 个开源模型权重的商用许可条款已根据官方文档与模型卡核实回填）。

## 版本基准与时效说明

`04-projects/` 下各项目分析页均基于 2026 年 9 月底至 10 月初的代码快照编写，基准 commit hash 标注于每篇文档首部。实时语音开源生态演进较快（例如编写期间即发生了 `pipecat-flows` 并入主库与 `livekit-agents` 替换判停插件两项架构变更），查阅项目页时请以所标注的 commit 为准；`02-architectures/` 与 `03-mechanisms/` 中的架构分类与机制边界具有相对长期的参考价值。

## 文档规范与贡献方式

- 机制分析页与项目分析页分别遵循 [`_templates/`](_templates/) 下的标准结构模板；
- 所有涉及源码行为的描述均须精确到文件路径与函数或类名，无法在源码或官方文档中核实的细节须如实标注为"待确认"；
- 文件名采用英文 `kebab-case`，正文使用中文，代码标识符与专有技术术语保留英文原名；
- 配图统一采用纯手写 SVG，同时提供浅色与深色两套主题文件，绘图规范见 [`assets/STYLE.md`](assets/STYLE.md)。

如需修正已有结论或补充新的开源项目分析，请按上述模板编写页面，同步更新对应机制页末尾的对照表，并通过 Pull Request 提交。

## Claude Code Skill

[`skills/voice-agent-handbook/`](skills/voice-agent-handbook/) 将本手册的选型逻辑与架构规范封装为 Claude Code Skill，包含三类工作流：**架构咨询**（基于 8 项边界问题与决策树输出架构方案）、**代码评审**（对照七项核心机制逐项排查现有代码库隐患）以及**协议与模块脚手架**（依据设备协议、输出仲裁、工具收口、上游适配、上下文管理与 trace 六份规范模板生成设计文档与代码骨架），并附带首音预算计算器（`latency_budget.py`）与 trace 校验脚本（`trace_check.py`）。

本仓库已配置为 Claude Code 插件源，可在 Claude Code 中直接添加安装：

```text
/plugin marketplace add wananing/voice-agent-handbook
/plugin install voice-agent-handbook@voice-agent-handbook
```

也可将 `skills/voice-agent-handbook/` 目录直接复制或软链接至 `~/.claude/skills/`。

在首轮基准对照测试中（覆盖三种工作流各 1 个测试用例，对比启用与未启用该 Skill 的输出），结构化断言通过率为 96% 对 55%（脚手架模式差异最显著），对应的上下文 token 消耗与响应耗时约为未启用时的两倍。评测用例与断言定义位于 `skills/voice-agent-handbook/evals/`。

## 许可证

本仓库的文档正文与 SVG 配图采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可协议发布。所分析各开源项目的源码与模型权重分别适用其原仓库及官方模型卡声明的许可证，核查汇总见各项目页头部与 [model-matrix](05-comparison/model-matrix.md)（其中 `Spark-TTS-0.5B` 与 `fish-speech` 模型权重仅限非商业用途，`livekit/turn-detector` 模型权重仅限在 LiveKit Agents 框架内使用）。

## 分析覆盖的开源项目（28 个）

**编排框架**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| pipecat | <https://github.com/pipecat-ai/pipecat> | `422ad13` | [pipecat](04-projects/frameworks/pipecat.md) |
| pipecat-flows | <https://github.com/pipecat-ai/pipecat-flows> | `96223f4` | [pipecat-flows](04-projects/frameworks/pipecat-flows.md) |
| livekit-agents | <https://github.com/livekit/agents> | `e7e7783` | [livekit-agents](04-projects/frameworks/livekit-agents.md) |
| TEN Framework | <https://github.com/TEN-framework/ten-framework> | `ca00160c` | [ten-framework](04-projects/frameworks/ten-framework.md) |
| openai-realtime-agents | <https://github.com/openai/openai-realtime-agents> | `94c9e91` | [openai-realtime-agents](04-projects/frameworks/openai-realtime-agents.md) |
| qwen-audio-agent | <https://github.com/QwenAudio/qwen-audio-agent> | `f6dd0e3` | [qwen-audio-agent](04-projects/frameworks/qwen-audio-agent.md) |

**开源全双工**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| Unmute | <https://github.com/kyutai-labs/unmute> | `e348e56` | [unmute](04-projects/full-duplex/unmute.md) |
| Moshi | <https://github.com/kyutai-labs/moshi> | `e6a55d2` | [moshi](04-projects/full-duplex/moshi.md) |

**端到端音频模型**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| Qwen3-Omni | <https://github.com/QwenLM/Qwen3-Omni> | `e423585` | [qwen3-omni](04-projects/e2e-models/qwen3-omni.md) |
| Step-Audio2 | <https://github.com/stepfun-ai/Step-Audio2> | `76e272b` | [step-audio2](04-projects/e2e-models/step-audio2.md) |
| Ultravox | <https://github.com/fixie-ai/ultravox> | `69ddc63` | [ultravox](04-projects/e2e-models/ultravox.md) |

**语音识别（ASR）**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| FunASR | <https://github.com/modelscope/FunASR> | `12e417f` | [funasr](04-projects/asr/funasr.md) |
| SenseVoice | <https://github.com/FunAudioLLM/SenseVoice> | `ea15219` | [sensevoice](04-projects/asr/sensevoice.md) |
| FireRedASR | <https://github.com/FireRedTeam/FireRedASR> | `834635e` | [fireredasr](04-projects/asr/fireredasr.md) |
| sherpa-onnx | <https://github.com/k2-fsa/sherpa-onnx> | `040afe3` | [sherpa-onnx](04-projects/asr/sherpa-onnx.md) |

**语音合成（TTS）**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| CosyVoice | <https://github.com/FunAudioLLM/CosyVoice> | `074ca6d` | [cosyvoice](04-projects/tts/cosyvoice.md) |
| fish-speech | <https://github.com/fishaudio/fish-speech> | `214da3c` | [fish-speech](04-projects/tts/fish-speech.md) |
| IndexTTS | <https://github.com/index-tts/index-tts> | `ee40fa7` | [index-tts](04-projects/tts/index-tts.md) |
| Spark-TTS | <https://github.com/SparkAudio/Spark-TTS> | `2f1ea90` | [spark-tts](04-projects/tts/spark-tts.md) |
| FireRedTTS-2 | <https://github.com/FireRedTeam/FireRedTTS2> | `404f3f6` | [fireredtts2](04-projects/tts/fireredtts2.md) |
| VoxCPM | <https://github.com/OpenBMB/VoxCPM> | `f772e49` | [voxcpm](04-projects/tts/voxcpm.md) |

**判停与 VAD**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| smart-turn | <https://github.com/pipecat-ai/smart-turn> | `4786657` | [smart-turn](04-projects/turn-vad/smart-turn.md) |
| TEN VAD | <https://github.com/TEN-framework/ten-vad> | `22a3bcd` | [ten-vad](04-projects/turn-vad/ten-vad.md) |

**音频前处理与传输**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| RNNoise | <https://github.com/xiph/rnnoise> | `70f1d25` | [rnnoise](04-projects/audio-processing/rnnoise.md) |
| webrtc-audio-processing | <https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing> | `d0569cf` | [webrtc-audio-processing](04-projects/audio-processing/webrtc-audio-processing.md) |
| aiortc | <https://github.com/aiortc/aiortc> | `8a28646` | [aiortc](04-projects/audio-processing/aiortc.md) |

**端侧固件与配套服务端**

| 项目 | 仓库 | 分析基准 | 文档链接 |
|---|---|---|---|
| xiaozhi-esp32 | <https://github.com/78/xiaozhi-esp32> | `8ce50d2` | [xiaozhi-esp32](04-projects/devices/xiaozhi-esp32.md) |
| xiaozhi-esp32-server | <https://github.com/xinnan-tech/xiaozhi-esp32-server> | `87c6df77` | [xiaozhi-esp32-server](04-projects/devices/xiaozhi-esp32-server.md) |
