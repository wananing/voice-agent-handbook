# livekit-agents

> 仓库：https://github.com/livekit/agents
> 许可：代码 Apache-2.0；`turn-detector` 与本地 `v1-mini` 判停权重适用 LiveKit Model License（仅限配合 LiveKit Agents 运行时使用，禁止独立拆出）；Krisp 降噪插件为商业授权
> 分析基于：commit e7e7783（`livekit-agents` 1.8.3）；文末附 2026 Q4（v1.9 与 v2.0）演进核实
> 状态：草稿
> 最后更新：2026-12-19

下文代码路径默认相对 `livekit-agents/livekit/agents/`，插件路径相对 `livekit-plugins/`。标注“推断”的结论由静态代码路径推导得出，未经运行期实测。

## 定位

LiveKit Agents 是面向生产部署的 Python 实时语音与多模态 Agent 运行时。Agent 进程以 WebRTC 参与者身份加入 LiveKit 房间，在服务端集中完成音频接收、判停、模型推理、语音合成播报与打断仲裁。目标场景涵盖基于 LiveKit 媒体网与 SIP 语音网关的电话/语音助手，以及需要开箱即用的回合控制、工具编排与实时模型封装的业务系统。

与同类开源框架的核心差异：

- **单一会话抽象统合两条执行路径**。级联路径（STT + 文本 `llm.LLM` + TTS）与端到端实时模型路径（`llm.RealtimeModel`，如 OpenAI Realtime、Gemini Live）共享同一套 `AgentSession` / `Agent` / 工具 / 打断 API。第三类 `llm.DuplexModel`（GPT-Live）在会话初始化时由 `DuplexRealtimeAdapter` 封装为 `RealtimeModel`（`voice/agent_session.py:AgentSession.__init__`），因此运行期实际仅维护两条执行路径。
- **以“发言句柄（`SpeechHandle`）”作为核心调度单位**。通过 `SpeechHandle` 配合优先级队列串行授权，同一时刻仅允许一个发言占用输出通道，工具执行、打断与主动播报 `say()` 均围绕发言句柄协同；这一点与 [pipecat](pipecat.md) 的帧级流水线广播模型形成鲜明对比。
- **插件生态与配套基础设施完整**。仓库内置 75 个 `livekit-plugins-*` 适配包（覆盖 STT、TTS、文本 LLM、实时模型、数字人及降噪），提供自研语义判停模型、自适应打断检测器、按用户停顿习惯动态调节的端点控制器，以及基于预热进程池的生产派单模型与对话评测套件。

主要约束在于传输与作业调度深度绑定 LiveKit 房间协议及 Worker 派单架构，且核心状态机复杂度较高（仅 `voice/agent_activity.py` 单文件即超过五千行）。

## 整体架构

```
LiveKit 房间 (WebRTC)
  │ 用户上行音轨
  ▼
room_io 输入（_ParticipantAudioInputStream：降噪帧处理器 / AGC）
  │
  ▼
AgentSession ── 当前活跃 Agent 对应一个 AgentActivity
  │
  ├─ AudioRecognition：VAD → STT → 判停（turn detector + endpointing）
  │       ├─ on_preemptive_generation（转写未定稿时提前启动 LLM 推理，仅限级联）
  │       └─ on_end_of_turn ──► _user_turn_completed_impl ──► _generate_reply
  │
  ├─ 级联路径：_pipeline_reply_task
  │       llm_node 流 ─┬─ 文本 → tts_node → 播放
  │                    └─ function call → perform_tool_executions（与前导播放并行）
  │       播放完毕且工具收口 → 若需续答则开启下一轮推理
  │
  ├─ 实时模型路径：_realtime_reply_task / _realtime_generation_task
  │       RealtimeSession.message_stream（音频或文本）→ 播放
  │       function_stream → 工具执行 → update_chat_ctx 回传 → 按需触发 generate_reply
  │
  └─ 发言仲裁：_schedule_speech 优先队列 + _scheduling_task，同一时刻仅授权一个 SpeechHandle
  ▼
room_io 输出（AudioSource）→ LiveKit 房间
```

**核心抽象**

| 抽象 | 位置 | 作用 |
|---|---|---|
| `AgentSession` | `voice/agent_session.py:AgentSession` | 会话顶层容器，持有 `stt` / `vad` / `llm` / `tts` / `turn_detection` 等组件实例与会话级参数，对外暴露 `say()`、`generate_reply()`、`interrupt()`、`run()` |
| `Agent` / `AgentTask` | `voice/agent.py:Agent`、`AgentTask` | 业务角色定义：封装 `instructions`、`tools`、`chat_ctx` 及可重载的 `stt_node` / `llm_node` / `tts_node` / `realtime_audio_output_node` / `on_user_turn_completed`；工具函数返回新 `Agent` 实例即触发角色交接（handoff） |
| `AgentActivity` | `voice/agent_activity.py:AgentActivity` | `Agent` 的运行期执行实体，承载发言调度队列、打断状态机与两条回复路径，实现 `RecognitionHooks` |
| `AudioRecognition` | `voice/audio_recognition.py:AudioRecognition` | 汇合 VAD、STT 与语义判停信号，向上层产出回合结束（end-of-turn）与抢先生成事件 |
| `SpeechHandle` | `voice/speech_handle.py:SpeechHandle` | 单次发言生命周期句柄，设 `LOW=0` / `NORMAL=5` / `HIGH=10` 三档优先级，支持打断与 `await` 等待，单次句柄可跨越“LLM → 工具 → LLM”多步回合 |
| `RunContext` | `voice/events.py:RunContext` | 注入工具执行函数的运行上下文，提供 `update()`、`with_filler()`、`wait_for_playout()`、`disallow_interruptions()`、`foreground()` 等原语 |
| `_ToolExecutor` | `voice/tool_executor.py:_ToolExecutor` | 管理在途工具调用的去重、取消与后台异步结果回帖 |
| `RealtimeModel` / `RealtimeSession` / `RealtimeCapabilities` | `llm/realtime.py` | 端到端实时模型统一接口与上游能力位声明结构 |

**双路径统一与分流机制**：`voice/agent_activity.py:AgentActivity._generate_reply` 依据 `self.llm` 的类型选择 `_realtime_reply_task`（`llm.RealtimeModel`）或 `_pipeline_reply_task`（`llm.LLM`）。两条路径共用 `SpeechHandle` 优先级调度、工具执行引擎（`voice/generation.py:perform_tool_executions`）、播放进度跟踪与已播文本回写（`voice/generation.py:forward_generation`）以及本地 `ChatContext`。核心差异集中于上下文同步方式（级联路径每轮发送全量 `chat_ctx`，实时路径需与有状态上游增量同步）与判停控制权归属。不同厂商实时模型的行为差异通过插件声明 `RealtimeCapabilities`（`llm/realtime.py:RealtimeCapabilities`）驱动，不依赖按厂商名称硬编码分支；核心能力位包括 `message_truncation`、`turn_detection`、`can_disable_turn_detection`、`auto_tool_reply_generation`、`audio_output`、`mutable_chat_context`、`mutable_instructions`、`mutable_tools`、`per_response_tool_choice` 与 `supports_say`。

**进程与并发模型**：Worker 守护进程管理一个预热子进程池，遵循“一会话一子进程”隔离策略，`ipc/job_proc_executor.py:ProcJobExecutor.launch_job` 显式校验单进程不重复承载运行中作业。派单准入依据宿主 CPU 负载滑动均值（`worker.py:_DefaultLoadCalc`，生产默认阈值 `load_threshold=0.7`，见 `worker.py:ServerOptions`）。`num_idle_processes` 个空闲子进程预先执行 `prewarm_fnc`（通常用于预加载 Silero VAD 等模型）；语义判停等重型本地推理则集中托管于 Worker 级共享推理进程，供同一节点上的所有会话子进程复用。

## 关键代码路径

| 功能 | 入口 | 说明 |
|---|---|---|
| 会话启动与组件装配 | `voice/agent_session.py:AgentSession.start` | `DuplexModel` 在 `__init__` 中封装为 `RealtimeModel` |
| 回复路径分流 | `voice/agent_activity.py:AgentActivity._generate_reply` | 按 `self.llm` 类型分流至级联或实时任务 |
| 发言优先级调度 | `voice/agent_activity.py:AgentActivity._schedule_speech` / `_scheduling_task` | 优先队列排序与串行出声授权 |
| 判停评估主流程 | `voice/audio_recognition.py:AudioRecognition._run_eou_detection` | VAD 静音后查询判停器，按概率在 `min_delay` / `max_delay` 间选取等待窗口 |
| 端点延迟与动态调节 | `voice/turn.py:EndpointingOptions`、`voice/endpointing.py:DynamicEndpointing` | 默认 `0.5 s / 3.0 s`；流式检测器下为 `0.3 s / 2.5 s` |
| 声学语义判停器 | `inference/eot/detector.py:TurnDetector` | 新版纯音频判停接口；旧文本插件 `livekit-plugins-turn-detector` 已标记废弃 |
| 实时模型判停权协商 | `voice/agent_activity.py:AgentActivity._resolve_rt_turn_detection_enabled` | 会话启动时一次性裁决服务端或客户端判停 |
| 投机抢先生成 | `voice/agent_activity.py:AgentActivity.on_preemptive_generation`；复用校验位于 `_user_turn_completed_impl` | 仅在级联路径生效 |
| 级联单轮执行 | `voice/agent_activity.py:AgentActivity._pipeline_reply_task_impl` | LLM 流式生成、TTS 合成与工具调用并行推进 |
| 实时模型单轮执行 | `voice/agent_activity.py:AgentActivity._realtime_generation_task_impl` | 消费上游消息流播放、回传工具结果并执行打断截断 |
| 半级联文本转语音 | `_realtime_generation_task_impl` 内的 `_process_one_message` | 上游仅输出文本模态且会话配置了 TTS 时，将文本流转发至 `tts_node` |
| 打断触发入口 | `voice/agent_activity.py:AgentActivity.interrupt`、`_interrupt_by_audio_activity`、`_on_input_speech_started` | 汇合本地 VAD、自适应打断模型与服务端 `speech_started` 三路信号 |
| 播放位置与文本同步 | `voice/generation.py:forward_generation` | 记录实际播放毫秒数 `playback_position` 与同步文本 `synchronized_transcript` |
| 工具执行与回复判定 | `voice/generation.py:perform_tool_executions`、`make_tool_output` | `reply_required` 默认值由 `make_tool_output` 推导 |
| 异步长耗时工具 | `voice/events.py:RunContext.update`、`voice/tool_executor.py:_ToolExecutor._deliver_reply` | 首次 `update` 即收口当前调用，最终结果待会话空闲时合并回帖 |
| 主动播报 | `voice/agent_session.py:AgentSession.say` → `AgentActivity.say` | 支持传入预合成音频帧，可选是否写入对话上下文 |
| OpenAI Realtime 核心会话 | `llm/_realtime/openai.py:RealtimeSession` | `livekit-plugins-openai` 下的同名模块仅做符号重导出 |
| 上下文差分计算 | `llm/utils.py:compute_chat_ctx_diff` | 基于消息 `id` 的最长公共子序列（LCS）差分 |
| OpenAI 会话断线重连 | `llm/_realtime/openai.py:RealtimeSession._main_task` 内的 `_reconnect` | 重发会话配置并逐条重放服务端上下文镜像 |
| 跨模型故障转移适配器 | `llm/realtime_fallback_adapter.py:RealtimeModelFallbackAdapter`（`_swap`、`restart_session`） | 基于本地已截断上下文在备用模型上重建会话 |
| 进程内单轮测试 | `voice/agent_session.py:AgentSession.run` → `voice/run_result.py:RunResult` | 文本注入驱动，内置事件结构断言与 LLM Judge |
| 多维对话质量评估 | `evals/judge.py`、`evals/evaluation.py:JudgeGroup` | 内置任务完成度、工具调用准确性、简洁度等评估维度 |

## 对各机制的回答

### [判停](../../03-mechanisms/turn-detection.md)

**级联路径采用三层协同判停：**

1. **VAD 层**：默认采用 Silero 插件或内置 `inference.VAD`，负责切分语音起止边界。
2. **语义判停器（可选）**：VAD 判定语音停止后，`AudioRecognition._run_eou_detection` 请求判停器输出回合结束概率；若概率低于对应语种的 `unlikely_threshold`，端点等待时长由 `min_delay` 切换为 `max_delay`（`voice/audio_recognition.py` 中的 `_bounce_eou_task`）；等待窗口内用户再次开口则当次计时作废。
3. **端点等待层**：`voice/turn.py:EndpointingOptions` 默认 `min_delay=0.5 s`、`max_delay=3.0 s`（接入流式检测器时降至 `0.3 s` / `2.5 s`）。设为 `mode="dynamic"` 时，`voice/endpointing.py:DynamicEndpointing` 根据该用户历史句间停顿以及“刚判停即被用户继续说话打断”的样本在线上调 `min_delay`（上限为 `max_delay`）。

接入 STT 时，EOU 评估需等待定稿（final）转写到达：若 `_audio_transcript` 仍为空，`_run_eou_detection` 直接返回，待定稿转写抵达且用户处于静音态时再以 `trigger="stt"` 重新触发。手动调用 `commit_user_turn()` 时，若最近 0.5 s 内未收到定稿转写，最多等待 `transcript_timeout=2.0 s`，超时则将临时（interim）转写降级作为定稿提交；若音频流已关闭，还会先向 STT 注入 `stt_flush_duration=2.0 s` 静音帧冲刷尾字（`voice/audio_recognition.py:AudioRecognition._commit_user_turn`）。

**两代语义判停模型对比：**

- **初代文本判停插件** `livekit-plugins-turn-detector`（`english` / `multilingual`）：以最近 6 轮对话文本（上限 128 token，见 `turn_detector/base.py`）作为输入，通过 ONNX 在共享推理进程中运行，现已在 `__init__.py` 中标记废弃。
- **新一代纯音频判停器** `inference/eot/detector.py:TurnDetector`：`v1` 运行于云端，`v1-mini` 运行于本地（常驻内存约 108 MB），仅截取末尾 1.2 s 的 16 kHz 音频（`inference/eot/transports.py:_CLIENT_BUFFER_SECONDS`）。多语种概率阈值定义于 `inference/eot/languages.py:LOCAL_LANGUAGES`，其中中文 `zh` 阈值为 `0.355`。
- LiveKit 在独立仓库 `livekit/eot-bench`（Apache-2.0）与 `livekit/eot-bench-data` 开源了覆盖 14 个语种（含中文，不含儿童语音）的判停评测集；但 `turn-detector` 与 `v1-mini` 模型权重受 LiveKit Model License 约束，禁止脱离 LiveKit Agents 框架独立部署。

**`turn_detection` 模式选择**：`voice/turn.py:TurnDetectionMode` 支持 `"stt"`、`"vad"`、`"realtime_llm"`、`"manual"` 或自定义检测器实例；未显式指定时按 `realtime_llm → vad → stt → manual` 优先级自动推断。`"manual"` 模式配合 `AgentSession.commit_user_turn()` / `clear_user_turn()` 可直接支撑硬件按键说话（PTT）。

**实时模型外置判停的约束条件**：

- 裁决逻辑位于 `AgentActivity._resolve_rt_turn_detection_enabled`，在会话初始化时一次性固定，运行期不可动态切换。
- 仅当上游插件声明 `can_disable_turn_detection=True`，且调用方显式配置了本地 VAD + 判停器（或指定 `"vad"` / `"manual"` 模式、自适应打断）时，框架才会在建连时传入 `turn_detection_disabled=True` 关闭服务端判停（`llm/_realtime/openai.py:RealtimeModel.session`）。
- OpenAI 插件额外支持“服务端切段、客户端控回”的半关闭形态：设 `create_response=False` 时保留服务端 VAD 切段但禁止自动生成回复，改由框架按客户端判停策略决定触发时机（`llm/_realtime/openai.py:_server_turn_taking_enabled`）。
- Gemini、AWS Nova Sonic、Ultravox 等插件在基线版本中均声明 `can_disable_turn_detection=False`（注：Gemini Live 官方协议本身支持 `automaticActivityDetection.disabled=true` 配合 `activityStart/End` 手动划窗，但 LiveKit 插件 `livekit-plugins-google/.../realtime_api.py:452` 尚未适配该路径而硬编码为 `False`）。在此类插件上配置的本地判停器将被忽略并输出一条告警日志（`AgentActivity._validate_turn_detection`）。

### [打断与截断](../../03-mechanisms/interruption.md)

**打断信号源**：级联路径由本地 VAD 经 `AgentActivity._interrupt_by_audio_activity` 触发；实时模型在保留服务端判停时完全交由上游 `input_speech_started` 事件经 `AgentActivity._on_input_speech_started` 触发，期间直接屏蔽本地声学打断信号。

**前置过滤与误打断恢复**（`voice/turn.py:InterruptionOptions`）：

- 基础门槛：持续发声时长 `min_duration=0.5 s`，以及可选的最小转写词数 `min_words`。
- 两阶段暂停与误打断恢复（`false_interruption_timeout=2.0 s` + `resume_false_interruption=True`）：当底层输出通道支持暂停（`audio_output.can_pause`，判定见 `AgentActivity._pause_enabled`）时，声学触发仅先调用 `pause()` 挂起播放并记入 `_paused_speech`；直至拿到有效定稿转写或确认提交用户回合时，才由 `_cancel_speech_pause` 调用 `handle.interrupt(source="user_turn")` 正式终止发言。若用户停说后 2.0 s 内未形成有效回合（且在途判停亦未确认完成），则自动调用 `resume()` 恢复原播报并抛出 `agent_false_interruption` 事件（`_start_false_interruption_timer`）。输出不支持暂停时则直接执行硬打断。
- 自适应打断分类：`mode="adaptive"` 启用 `inference/interruption.py:AdaptiveInterruptionDetector` 区分真实抢话与附和声、背景重叠人声。
- 回声消除收敛保护：`aec_warmup_duration` 默认 3.0 s（`voice/agent_session.py:_DEFAULT_AEC_WARMUP_DURATION`），会话首次进入播报态时启动一次性保护窗口，屏蔽端侧 AEC 收敛前的自激回声误打断。

**禁止打断控制**：支持会话级或单次播报级 `allow_interruptions=False`，以及工具执行期动态调用 `RunContext.disallow_interruptions()`；但在启用服务端自动判停的实时模型上无法阻止上游自行取消回复，`AgentActivity._generate_reply` 检测到该冲突配置时将直接抛出异常。

**按播放位置精确截断**：

- `voice/generation.py:forward_generation` 在打断时先行清空发送缓冲（`clear_buffer()`）并等待播放器回报实际消费进度：已播出至少一帧的标记为 `partial`，同步记录 `playback_position` 与 `synchronized_transcript`；一帧未播出的标记为 `skipped`。
- **文本对齐精度边界**：`use_tts_aligned_transcript` 默认关闭，此时 `synchronized_transcript` 由音频-文本同步器按平均语速线性估算（中文按单字匀速推进）；仅当显式开启 `use_tts_aligned_transcript=True` 且所接云端 TTS 插件声明 `aligned_transcript=True`（如 ElevenLabs、Cartesia）时，才按 `TimedString` 词级时间戳精确截断（`voice/agent_session.py:482-485`、`voice/transcription/synchronizer.py:239-256`）。
- **上游截断同步**：级联路径直接将已播文本写入本地 assistant 消息并标记 `interrupted=True`。实时模型路径下，若上游声明 `message_truncation=True`，对 `partial` 消息调用 `rt_session.truncate(message_id, audio_end_ms=播放位置, audio_transcript=已播文本)`（OpenAI 插件在音频模态下发送 `conversation.item.truncate`，播放位置为 0 时改发 `conversation.item.delete`；文本模态下通过删除并重建该条目写入已播文本），对 `skipped` 消息通过 `update_chat_ctx` 从服务端移除。
- **重连镜像未同步截断的缺陷**：OpenAI 插件在音频模态下调用 `truncate()` 时未同步裁剪本地维护的服务端镜像 `_remote_chat_ctx`，接收循环亦未消费 `conversation.item.truncated` 事件（`llm/_realtime/openai.py:998-1007, 1226-1240`）。一旦触发内置 `_reconnect` 重放 `_remote_chat_ctx`，此前被打断的回复将以未截断全文重新注入上游；而跨模型故障转移适配器 `RealtimeModelFallbackAdapter` 基于本地已截断的 `agent._chat_ctx` 重建会话，不受该问题影响。Gemini 与 AWS Nova Sonic 不支持服务端截断，仅更新本地历史。

### [首音优化](../../03-mechanisms/first-audio.md)

- **投机抢先生成（Preemptive Generation，默认开启，仅限级联）**：
  - 触发条件：STT 产出 preflight 预判转写，或定稿转写早于语义判停完成到达时，`AgentActivity.on_preemptive_generation` 调用 `_generate_reply(..., schedule_speech=False)` 立即启动后台 LLM 推理，但暂不将发言句柄排入出声队列。
  - 命中校验：正式判停完成后，`_user_turn_completed_impl` 依次校验转写文本等价（忽略大小写与标点）、`on_user_turn_completed` 钩子处理后的 `chat_ctx` 等价、`tools` 列表一致及 `tool_choice` 一致；四项全满足则直接授权该预生成句柄出声，否则丢弃重跑。
  - 副作用隔离：默认仅抢跑 LLM，设 `preemptive_tts=True` 时连同 TTS 一并预合成；工具执行严格延迟至发言句柄正式获权出声后启动（`_pipeline_reply_task_impl`），确保投机作废时无外部状态污染。单轮抢跑受 `max_speech_duration=10 s` 与 `max_retries=3` 约束（`voice/turn.py:PreemptiveGenerationOptions`）。
- **判停预取与流式管道**：接入流式判停器时 `min_delay` 降至 0.3 s，并在静音满 200 ms 时提前预取一次判停推理；LLM 输出 token 流边生成边送入 `tts_node`；预热子进程池通过 `prewarm_fnc` 消除会话首轮的本地模型冷加载开销。仓库未附带端到端首音延迟实测数据，待确认。

### [工具回合](../../03-mechanisms/tool-calls.md)

- **并行执行与调度让渡**：级联路径下 LLM 流式输出的调用由 `perform_tool_executions` 与前导语音播放并行执行；实时路径下 `function_stream` 与音频播放并发启动。前导语音播完后当前发言句柄立即让出调度器转入后台等待工具完成，从而允许工具执行期间的 `say()` 或填充语正常获权播报。
- **执行期出声原语**：`session.say(text, audio=..., add_to_chat_ctx=...)` 以 `NORMAL` 优先级入队，支持直接传入预合成音频帧，并可通过 `add_to_chat_ctx=False` 避免提示语写入模型上下文（例外：当上游声明 `supports_say=True` 如 Phonic、Ultravox 时，交由实时模型自身朗读，`add_to_chat_ctx=False` 将被忽略）；`RunContext.with_filler(source, delay, ...)` 在会话连续静默满 `delay` 秒后自动触发填充语（`voice/filler_scheduler.py:_FillerScheduler`）；前端进度通知走 `tool_execution_updated` 事件通道，不进入模型上下文。
- **跳过二次推理控制**：由 `FunctionCallOutput.reply_required` 决定（非 `None` 返回值默认为 `True`，返回 `None` 或纯角色交接时为 `False`，见 `voice/generation.py:make_tool_output`）。业务代码可通过返回 `ToolResult(output, reply_required=False)`、抛出 `StopResponse()` 或在 `function_tools_executed` 回调中调用 `cancel_tool_reply()` 抑制二次生成；工具结果本身仍写入上下文并回传上游以闭合调用状态。“工具内调用 `say()` 播报固定模板 + 返回 `reply_required=False`”即为确定性结果直报模式。
- **长耗时异步工具**：工具首次调用 `await ctx.update(msg)` 时，`msg` 立即作为原 `call_id` 的正式输出返回并闭合当次调用（`voice/events.py:RunContext.update`），协程继续在后台执行；后续进度与最终结果合成为 `{id}_update_{n}` / `{id}_final` 虚拟调用对，由 `_ToolExecutor._deliver_reply` 等待会话完全空闲（无在播语音、用户未说话、无进行中判停）后合并触发一次 `generate_reply(tool_choice="none")`，并根据结果是否已被后续对话覆盖切换总结提示词以避免重复播报。级联路径另通过 `_inject_running_tool_calls` 为仍在后台运行的工具注入临时占位结果，防止模型重复发起相同调用。
- **实时模型路径的工具回传约束**：回传结果前须等待队列内所有在播发言全部结束（`_realtime_generation_task_impl` 注释指出多数实时模型不支持并发生成多路响应）。不自动续答的上游（如 OpenAI Realtime）由框架按 `reply_required` 决定是否调用 `generate_reply`；自动续答的上游由插件将 `reply_required=False` 映射为静默收口参数（如 Gemini 的 `FunctionResponseScheduling.SILENT`）。需区分 `GPTLiveModel`（对接 `/live/sessions` 的双通道委派模型）与标准 OpenAI Realtime：`GPTLiveModel` 上游协议要求收到工具结果后必须触发 `response.create` 方能闭合调用，否则将阻塞后续全部工具执行，因此无法实现静默收口。`max_tool_steps`（默认 3）仅在级联路径生效。

### [会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)

- **双向条目 ID 对齐**：本地 `ChatContext` 消息直接使用上游 `item_id`；用户转写完成时按服务端 `item_id` 建档（`AgentActivity._on_input_audio_transcription_completed`），服务端自发生成的条目经 `remote_item_added` 回补本地（`_on_remote_item_added`）。
- **增量同步（可变上下文上游，如 OpenAI Realtime）**：插件维护仅由服务端确认事件推进的镜像 `llm/remote_chat_context.py:RemoteChatContext`；调用 `RealtimeSession.update_chat_ctx` 时通过 `llm/utils.py:compute_chat_ctx_diff` 执行基于 ID 的 LCS 差分，删除非公共旧条目、按 `previous_item_id` 插入新条目、对文本变更的同 ID 条目执行先删除后重建，并统一等待 5 s 确认。`instructions` 与 `tools` 变更走 `session.update`。
- **受限上游的降级处理**：Gemini 不支持删除历史条目，工具表变更需断开整条连接重建；AWS Nova Sonic 仅支持建连时一次性注入历史，超过 `MAX_MESSAGES=40` 条直接截断；`GPTLiveModel` 在会话启动后不支持修改 `instructions` 与历史消息。
- **断线重连与跨模型故障转移**：OpenAI 插件内置 `_reconnect`（同时用于默认 20 分钟 `max_session_duration` 到期轮转）会重发配置并重放服务端镜像（指定 `exclude_function_call=True` 剔除全部工具调用与输出），在途 `generate_reply` 以 `RealtimeError` 终止且不会由外层自动重答。Gemini 插件优先使用 `session_resumption` 句柄恢复，无句柄时将本地上下文打包为单条 `send_client_content` 重发，遇 `1007`（上下文超限）直接判定为致命错误不再重试。生产级会话切换推荐使用 `llm/realtime_fallback_adapter.py:RealtimeModelFallbackAdapter`（`_swap` / `restart_session`），该适配器基于本地“用户实际听到”的已截断 `agent._chat_ctx` 建立新会话，并支持通过 `regenerate_on_swap` 自动续答被打断的在途回复。
- **错误分级与长会话治理**：OpenAI 插件仅将配额、鉴权、计费四类错误判为致命错误；`AgentSession._on_error` 对级联组件按 `max_unrecoverable_errors=3` 容错计数，实时模型出现不可恢复错误则直接终止会话。框架层未内置自动滑动窗口截断或自动摘要，提供手动调用的 `ChatContext.truncate` 与依赖文本 LLM 的 `ChatContext._summarize`。

### [音频前处理](../../03-mechanisms/audio-preprocessing.md)

- 服务端音频入口位于 `voice/room_io/_input.py:_ParticipantAudioInputStream`：可在 VAD 之前挂载 `noise_cancellation` 帧处理器（如商业授权的 `livekit-plugins-krisp`）；自动增益控制（AGC）基于 `rtc.AudioProcessingModule(auto_gain_control=True)` 实现，未挂载固定降噪处理器时默认开启，挂载固定降噪处理器时默认关闭以避免双重增益失真（`voice/room_io/room_io.py:131-136`）。
- Silero VAD 仅在自身推理支路执行降采样，不影响送往 STT 的原始高采样率主路音频。
- 房间模式下服务端不执行声学回声消除（缺乏终端扬声器实时参考信号与精确播放延迟），完全依赖客户端 WebRTC 媒体栈完成端侧 AEC，服务端仅通过 `aec_warmup_duration` 规避连接初期收敛窗口；仅本地调试用的 `console` 模式同时持有麦克风与扬声器设备句柄，启用了内置 APM 回声消除（`cli/_legacy.py`）。

### [评测](../../03-mechanisms/evaluation.md)

- **进程内无房间单轮/多轮测试**：`AgentSession.run(user_input=...)` 直接在内存注入文本驱动 Agent 状态机，返回 `voice/run_result.py:RunResult` 支持 `ChatMessageAssert`、`FunctionCallAssert`、`AgentHandoffAssert` 以及 `ChatMessageAssert.judge(llm, intent=...)` 语义判分，并支持通过 `mock_tools` 隔离外部副作用（示例见 `examples/drive_thru/test_agent.py`）。
- **整段对话评估与多模态仿真**：`evals/judge.py` 与 `JudgeGroup` 提供任务完成度、角色交接、工具调用、安全性、连贯性与简洁度评估器；`simulation.py:SimulationContext` 对接 LiveKit 仿真调度器，支持文本与音频双模态对抗测试；`testing.py:fake_job_context` 支持脱离 Worker 进程池独立运行单元测试。核心仓库未内置声学噪声注入测试与首音延迟自动化基准。

## 取舍与局限

- **统一 API 掩盖了双路径的语义不对称**：级联与实时模型虽共用 `AgentSession`，但抢先生成、`max_tool_steps`、运行中工具占位防重等机制仅在级联路径生效，精确截断、外置判停与静默工具收口则完全受制于具体实时模型插件的 `RealtimeCapabilities` 声明。
- **实时模型工具回传策略偏保守**：为规避上游并发响应冲突，实时路径强制等待当前队列全部发言播完后才回传工具结果；同步工具若在打断后仍未退出，最多可阻塞下一轮调度约 5 s（`voice/speech_handle.py:INTERRUPTION_TIMEOUT`）。
- **上下文同步与内置重连存在一致性缝隙**：`say()` 走本地 TTS 播报时仅更新本地历史，需等待下一次触发 `update_chat_ctx` 才差分同步至上游；OpenAI 插件内置 `_reconnect` 重放的是未反映音频截断的 `_remote_chat_ctx` 且剥离了全部工具记录，生产环境主动轮转会话应改用 `RealtimeModelFallbackAdapter.restart_session()`。
- **向音频模态会话注入文本历史存在模态漂移风险**：将纯文本历史同步至实时音频会话后，上游模型可能退化为仅输出文本回复，框架在 `_process_one_message` 中对此设有专门的异常检测（`"Text message received from Realtime API with audio modality"`）。
- **部署架构强绑定 LiveKit 且单会话内存基线较高**：“一会话一子进程”提供了强故障隔离，但单路并发内存开销显著高于单进程多协程架构，且输入输出强依赖 LiveKit 房间媒体协议。
- **半级联路径缺乏专项首音优化**：OpenAI Realtime 插件设为 `modalities=["text"]` 并挂载会话 TTS 时，框架复用级联路径的 `perform_tts_inference` 将上游文本流转发合成，使模型回复与 `say()` 保持统一音色，但未针对该链路引入额外的首包流水线优化。

## 2026 Q4 后续版本演进（v1.9 与 v2.0）

以下进展依据 `livekit/agents` 官方 `v1.9.x`（2026-11）与 `v2.0`（2026-12）Release / Changelog 核实，补充基线 commit `e7e7783`（1.8.3）之后的演进：

- **回合配置收拢、电话语音信箱识别与手动端点增强（`v1.9.x`）**：引入统一的 `TurnHandlingOptions` 配置结构，归并端点等待、打断门槛与抢先生成参数；新增多轮自动语音信箱检测（Multi-turn Answering Machine Detection, AMD，`#6202`），用于 SIP 电话外呼接通后的真人与自动应答留言分流；为 AssemblyAI 等流式 STT 插件补齐客户端手动回合提交（`mode="manual"`，`#8751`），并在判停器侧保留语音起始前 0.5 s 的预起始音频缓冲（pre-onset buffer）以提升短句端点识别稳定度；新增 Zoom 语音代理集成插件（`livekit-plugins-zoom-ai`），并正式开源 14 语种判停基准 `eot-bench`。
- **v2.0 协议栈升级与新增实时多模态插件（`v2.0`，2026-12）**：底层依赖基线升级至 `livekit-api>=2.0.1` 与 `livekit-protocol>=2.0.1`；原生新增 **Meta Muse Realtime Voice** 端到端语音模型支持（`meta.realtime.RealtimeModel()`，对应 `meta/muse-realtime-voice-1.0`）；集成 **Hume Audio Decisions API**，支持基于原始音频帧的副语言情绪与用户受挫度实时评估；OpenAI 直连 Realtime 插件默认模型更新至 `gpt-realtime-2.1`；TTS 插件生态新增 Fish Audio `s3-pro` 与 Murf `Falcon 2.1` 适配。

## 相关

- 机制页：[判停](../../03-mechanisms/turn-detection.md)、[打断与截断](../../03-mechanisms/interruption.md)、[首音优化](../../03-mechanisms/first-audio.md)、[工具回合](../../03-mechanisms/tool-calls.md)、[会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)、[音频前处理](../../03-mechanisms/audio-preprocessing.md)、[评测](../../03-mechanisms/evaluation.md)
- 项目页：[pipecat](pipecat.md)、[ten-framework](ten-framework.md)、[openai-realtime-agents](openai-realtime-agents.md)、[qwen-audio-agent](qwen-audio-agent.md)
- 架构页：[级联](../../02-architectures/cascade.md)、[半级联](../../02-architectures/half-cascade.md)、[S2S](../../02-architectures/s2s.md)、[发言权](../../02-architectures/floor-control.md)、[状态与上下文](../../02-architectures/state-and-context.md)
- 对比页：[framework-matrix](../../05-comparison/framework-matrix.md)、[decision-guide](../../05-comparison/decision-guide.md)
