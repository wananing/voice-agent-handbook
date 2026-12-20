# pipecat

> 仓库：https://github.com/pipecat-ai/pipecat
> 许可：BSD-2-Clause（见仓库 LICENSE 文件）
> 分析基于：commit 422ad13（CHANGELOG 版本 1.12.0）；文末附 2026 Q4（v1.15–v1.18+ 与 PhoneLLM）演进核实
> 状态：草稿
> 最后更新：2026-12-19

下文路径默认相对 `src/pipecat/`（例如 `evals/*.py` 指评测模块 `src/pipecat/evals/`）；示例路径相对 `examples/`；评测场景集 `evals/release/`、`evals/turn-completion/` 与测试目录 `tests/test_*.py` 位于仓库根目录。代码定位精确至“文件:类.方法”一级；标注“推断”的结论由静态代码路径推导得出，未经运行期实测。

## 定位

Pipecat 是基于 Python 实现的帧驱动（frame-driven）流水线框架，用于构建实时语音与多模态交互系统。框架内各组件统一抽象为 `FrameProcessor`，音频、文本与控制信号均封装为 `Frame`，沿处理器链按上下行方向逐级传递。STT、LLM、TTS、端到端语音模型（S2S）与传输层均可作为独立处理器替换组合：`services/` 下包含 73 个厂商适配目录，`transports/` 提供 Daily、SmallWebRTC、WebSocket、LiveKit 等传输实现，`serializers/` 提供 Twilio、Telnyx、Plivo 等电话媒体流协议序列化器。

与同类框架的核心差异：

- **调度基本单位为帧（Frame），而非“发言句柄”**。打断通过高优先级的 `InterruptionFrame` 沿流水线双向广播实现，各处理器收到后自行清空内部队列中的可打断帧；作为对照，[livekit-agents](livekit-agents.md) 以 `SpeechHandle` 配合优先队列串行授权出声。
- **级联链路与 S2S 链路复用同一套外层控制组件**。工具执行器（`services/llm_service.py:LLMService.run_function_calls`）与上下文聚合器（`processors/aggregators/llm_response_universal.py`）在两条路径间共享；S2S 服务适配器仅负责将本地上下文增量映射为上游会话事件。
- **判停、打断与用户静音拆分为可组合策略**（`turns/`），默认判停采用本地 `smart-turn` v3 模型。
- **内置自动化行为评测工具** `pipecat eval`（`evals/`），支持脚本化插话注入与端到端时延预算断言。
- 结构化对话状态机 Flows 自 1.5.0 起并入本仓库 `flows/` 目录，详见 [pipecat-flows](pipecat-flows.md)。

该架构的工程代价在于抽象层次较多、边缘行为分散在具体适配器内：同一状态同步问题（如断线重连后已完成工具调用的去重登记）在各厂商 S2S 服务中的实现并不一致。

## 整体架构

### 核心抽象

| 抽象 | 位置 | 作用 |
|---|---|---|
| `Frame` / `SystemFrame` / `DataFrame` / `ControlFrame` | `frames/frames.py` | 帧基类与三类优先级语义定义，见下节 |
| `FrameProcessor` | `processors/frame_processor.py:FrameProcessor` | 每个处理器维护独立的优先级输入队列与异步处理任务；通过 `push_frame` 向相邻处理器传递帧 |
| `Pipeline` | `pipeline/pipeline.py:Pipeline` | 将处理器串联为有向链，首尾封装为 `PipelineSource` / `PipelineSink` |
| `PipelineWorker` / `PipelineTask` | `pipeline/worker.py:PipelineWorker`、`PipelineTask` | 托管单条流水线的运行期生命周期：心跳监控、空闲超时、observer、RTVI 协议与错误处理策略；`PipelineTask` 为其子类 |
| `LLMContext` + `LLMContextAggregatorPair` | `processors/aggregators/llm_context.py`、`llm_response_universal.py:LLMContextAggregatorPair` | user 聚合器负责写入用户消息并触发推理（同时承担判停与打断发起职责）；assistant 聚合器负责写入助手文本、工具调用及执行结果 |
| `UserTurnStrategies` | `turns/user_turn_strategies.py:UserTurnStrategies` | 用户回合的开始（start）与结束（stop）策略集合 |
| `LLMService` | `services/llm_service.py:LLMService` | 文本 LLM 与 S2S 服务的共同基类，统一封装工具注册与并发执行 |
| `TTSService` | `services/tts_service.py:TTSService` | 文本分句聚合、词级时间戳生成与音频上下文（audio context）管理 |
| `BaseOutputTransport` | `transports/base_output.py:BaseOutputTransport` | 按设备时钟节拍发送音频帧、按展示时间戳（pts）释放词级文本帧，并维护助手播报状态 |

### 帧类型与优先级

- `SystemFrame`：高优先级控制帧，“不受用户打断影响”（见 `frames/frames.py:SystemFrame` 文档字符串），包括 `InterruptionFrame`、`UserStarted/StoppedSpeakingFrame`、`BotStarted/StoppedSpeakingFrame`、`InputAudioRawFrame`、`FunctionCallsStartedFrame`、`FunctionCallCancelFrame`、`CancelFrame` 等。
- `DataFrame`：按序投递的数据帧，发生打断时允许丢弃，如 `TextFrame`、`LLMTextFrame`、`TTSAudioRawFrame`、`TTSSpeakFrame`、`LLMMessagesAppendFrame`、`FunctionCallResultFrame`。
- `ControlFrame`：按序投递的常规控制帧，发生打断时按可打断属性决定去留，如 `LLMFullResponseStart/EndFrame`、`TTSStarted/StoppedFrame`、`EndFrame`、`FunctionCallInProgressFrame`。
- `LLMContextFrame` 直接继承自 `Frame`，经普通优先级队列投递。

**逐帧可打断标志**：`Frame.interruptible` 默认为 `True`，子类可通过 `interruptible: bool = field(default=False, init=False)` 显式声明不可打断（`frames/frames.py:Frame`）。不可打断帧包括 `FunctionCallResultFrame`、`FunctionCallInProgressFrame`、`EndFrame`、`StopFrame`、`LLMContextSummaryResultFrame`、`ServiceUpdateSettingsFrame` 等；早期 `UninterruptibleFrame` 混入类自 1.11.0 起废弃。

**三级优先队列**：`processors/frame_processor.py:FrameProcessorQueue` 按 `StartFrame`（1）> `SystemFrame`（10）> 其他帧（20）排序，同优先级内保持 FIFO。输入协程（`__input_frame_task_handler`）收到 `SystemFrame` 后立即直接执行，其余帧转入处理队列由处理协程（`__process_frame_task_handler`）顺序消费，从而保证 `InterruptionFrame` 能够越过队列中积压的数据帧即时生效。

### 数据流

级联链路（以 `examples/function-calling/` 下示例为准）：

```
transport.input() → STT → user_aggregator → LLM → TTS → transport.output() → assistant_aggregator
                           │  VAD + 判停 + 打断                    │ 按 pts 释放词级 TTSTextFrame
                           │                                      ▼
                           └────── LLMContextFrame（上行，工具结果写入后触发再推理）◄──┘
```

S2S 链路（`examples/realtime/`）：移除 STT 与 TTS 节点，将 LLM 节点替换为 `OpenAIRealtimeLLMService` / `GeminiLiveLLMService` 等实时服务，其余拓扑不变。S2S 服务将上游下发的音频增量封装为 `TTSAudioRawFrame`，将上游输出转写封装为 `TTSTextFrame`，使下游输出传输层与 assistant 聚合器无需感知链路差异。

### 判停与回合策略

判停、打断前置条件与静音策略均挂载于 user 聚合器配置（`LLMUserAggregatorParams`）：`vad_analyzer`、`user_turn_strategies`、`user_mute_strategies`、`user_idle_timeout`、`empty_user_turn`。多聚合器场景也可将独立的 `turns/user_turn_processor.py:UserTurnProcessor` 置于流水线前部共享回合事件。

| 类别 | 可选策略（`turns/`） | 说明 |
|---|---|---|
| 回合开始 | `VADUserTurnStartStrategy`、`TranscriptionUserTurnStartStrategy`（默认同时启用）、`MinWordsUserTurnStartStrategy`、`WakePhraseUserTurnStartStrategy`、`KrispVivaIPUserTurnStartStrategy`、`ExternalUserTurnStartStrategy` | 回合开始即触发对助手的打断；`MinWords` 要求转写达到指定词数后才确认回合开始，用于过滤短促附和与突发噪声 |
| 回合结束 | `TurnAnalyzerUserTurnStopStrategy`（默认，smart-turn v3）、`SpeechTimeoutUserTurnStopStrategy`、`LLMTurnCompletionUserTurnStopStrategy`、`EagerUserTurnStopStrategy`、`ExternalUserTurnStopStrategy` | 可用 `deferred()` 包装为“仅触发预推理、不关闭当前用户回合” |
| 用户静音 | `AlwaysUserMuteStrategy`、`FirstSpeechUserMuteStrategy`、`FunctionCallUserMuteStrategy`、`MuteUntilFirstBotCompleteUserMuteStrategy` | `FunctionCall` 策略在工具执行期间抑制用户输入 |

默认判停执行序列（`TurnAnalyzerUserTurnStopStrategy`）：

1. 本地 VAD（Silero，默认 `confidence=0.7`、`start_secs=0.2`、`stop_secs=0.2`，见 `audio/vad/vad_analyzer.py:VADParams`）判定语音段停止。
2. `_handle_vad_user_stopped_speaking` 调用 `smart-turn` 的 `analyze_end_of_turn()`。模型截取末尾最长 8 s 的 16 kHz 音频（`LocalSmartTurnAnalyzerV3._predict_endpoint`），语音起始前默认保留 500 ms 加上 VAD `start_secs` 的前导缓冲；若持续静音超过 `SmartTurnParams.stop_secs`（默认 3 s），则直接强制判定回合结束（`audio/turn/smart_turn/base_smart_turn.py:BaseSmartTurn.append_audio`）。
3. 模型判定语义完整后，继续等待 STT 返回定稿（finalized）转写，或等待自“实际停说时刻”起算的 STT P99 时延超时（`_timeout_handler`）。因此 STT 的 `ttfs_p99_latency` 直接计入判停关键路径；当 `stop_secs` 偏离默认值 0.2 s 时，框架会输出警告提示重新校准 `stt-benchmark`。
4. 在 S2S 模式下，聚合器自动将 `wait_for_transcript` 置为 `False`，使异步转写脱离响应触发的关键路径（`LLMUserAggregator._apply_realtime_mode_strategy_mutations`）。

空转写回合（如咳嗽或瞬态噪声）由 `turns/empty_user_turn.py:EmptyUserTurnConfig` 控制：若该空回合已打断助手播报，默认触发一次 LLM 推理以自然衔接或请求复述；若助手原本处于空闲态，则默认忽略。`user_idle_timeout` 到期后触发 `on_user_turn_idle` 回调，由业务层决定追问或挂断逻辑。

### 打断传播机制

1. user 聚合器内的回合控制器确认“用户开始说话”后，`llm_response_universal.py:LLMUserAggregator._on_user_turn_started` 在 `enable_interruptions=True` 时调用 `broadcast_interruption()`。
2. `processors/frame_processor.py:FrameProcessor.broadcast_interruption` 首先重置自身处理任务，随后向上游与下游同时发送 `InterruptionFrame`。
3. 流水线上每个处理器在 `FrameProcessor.process_frame` 中收到 `InterruptionFrame` 后执行 `_start_interruption()`：若当前正在处理的帧为可打断帧，则取消并重建处理协程（保留队列中的不可打断帧）；若当前帧不可打断，则仅清理排队中的可打断帧。
4. 各领域服务执行专项清理：
   - **LLM**：流式推理运行于处理协程内（`services/openai/base_llm.py:BaseOpenAILLMService.process_frame` → `_process_context`），协程取消即中止上游流读取；`LLMService._handle_interruptions` 同时取消所有标记为 `cancel_on_interruption=True` 的在途工具任务。
   - **TTS**：`TTSService._handle_interruption` 清空分句缓冲、词级时间戳与待发送序列，并对活跃音频上下文调用 `on_audio_context_interrupted`（由各厂商子类发送取消指令）；不支持上下文取消的 WebSocket TTS 则通过 `InterruptibleTTSService._handle_interruption` 主动断开并重建连接。
   - **输出传输层**：`BaseOutputTransport.MediaSender.handle_interruptions` 取消时钟协程（尚未到达播放时刻的词级文本帧不再向下游释放），清除音频发送队列中的可打断音频块，并发送 `BotStoppedSpeakingFrame`。
   - **assistant 聚合器**：`LLMAssistantAggregator._handle_interruptions` 将截至打断时刻已释放的词级文本写入对话历史，并标记 `interrupted=True`。
   - **S2S 服务**：OpenAI Realtime 发送 `conversation.item.truncate`（见下文）；Gemini Live 结束当前本地回复跟踪状态。

### 工具回合的帧序列

1. LLM 输出工具调用后进入 `services/llm_service.py:LLMService.run_function_calls`。若当前处于投机预推理阶段（见“首音相关机制”），遇到工具调用将直接撤销本次投机。
2. 触发 `on_function_calls_started` 事件并广播 `FunctionCallsStartedFrame`。
3. 为每个工具调用创建独立 asyncio 任务（`_run_function_call`），先行广播 `FunctionCallInProgressFrame`；assistant 聚合器在上下文中写入 `tool_calls` 及占位结果：同步工具占位状态为 `IN_PROGRESS`，异步工具写入 `"started"` 提示消息（`llm_response_universal.py:LLMAssistantAggregator._handle_function_call_in_progress`）。
4. 工具处理函数调用 `params.result_callback(result, properties=...)` 回传结果；每个调用维护 `settled` 状态位，已收口调用的重复回调将被直接拒绝。
5. 广播 `FunctionCallResultFrame`；assistant 聚合器用正式结果替换占位条目，并根据策略评估 `run_llm`，需继续推理时向上游推送 `LLMContextFrame`（`_maybe_push_context_after_function_result`）。

`run_llm` 判定规则（`LLMAssistantAggregator._handle_function_call_result`）：结果为空时不触发；`FunctionCallResultProperties.run_llm` 显式指定值优先；否则同一批并行调用（`group_parallel_tools=True` 时共享 `group_id`）仅在最后一个调用完成时触发一次推理。即便判定需要推理，若此时用户正在说话则暂停触发；若队列内仍有其他待处理结果帧则延后合并；若助手仍在播报前导语音，则置位 `_push_context_on_bot_stopped_speaking`，待收到 `BotStoppedSpeakingFrame` 后再推送上下文。

**同步与异步工具语义**由 `register_function(..., cancel_on_interruption=...)` 或 `@tool_options` 控制（`LLMService.register_function`）：

| 维度 | `cancel_on_interruption=True`（默认，同步） | `cancel_on_interruption=False`（异步，1.0.0 起） |
|---|---|---|
| 打断发生时 | 取消任务，上下文写入 `CANCELLED`，不触发再推理（`_handle_function_call_cancel`） | 任务继续后台执行 |
| 结果返回时对话已推进 | — | 以 `developer` 角色消息追加最终结果（`processors/aggregators/async_tool_messages.py`）；延期判定见 `LLMAssistantAggregator._is_deferred` |
| 中间进度回报 | 不支持 | 支持 `is_final=False` 推送中间状态（S2S 服务不支持该帧，会丢弃并记录错误） |
| 系统提示与主动取消 | — | 系统指令自动附加 `ASYNC_TOOL_INSTRUCTIONS`（`LLMService._compose_system_instruction`）；`cancellable_by_llm=True` 时自动注册取消工具 |

调用超时（全局 `function_call_timeout_secs` 或单工具 `timeout_secs`）由 `LLMService._timeout_function_call` 统一接管，取消任务后触发模型向用户说明超时状态。

### S2S 服务的上游会话封装

- **本地上下文仅作镜像与工具结果差分源，不做双向全量同步**。在 OpenAI Realtime 适配器（`services/openai/realtime/llm.py:OpenAIRealtimeLLMService._handle_context`）中，首次接收上下文时会将初始历史注入上游并登记已完成工具调用（见 `adapters/services/open_ai_realtime_adapter.py`），随后调用 `_create_response()`；此后再次收到上下文时，仅通过 `_process_completed_function_calls(send_new_results=True)` 差分提取新完成的工具结果，执行 `_send_tool_result` 后发送 `response.create`，其余本地上下文改动均不向服务端同步。Gemini Live 采用相同假设（`services/google/gemini_live/llm.py:GeminiLiveLLMService._handle_context` 注释明确假定新上下文中除上游已知消息外仅包含待回传的工具结果）。
- **半级联配置路径**：`examples/realtime/realtime-openai-text.py` 将 OpenAI Realtime 设为 `output_modalities=["text"]`，下游串联 `CartesiaTTSService`；`realtime-ultravox-text.py` 以相同方式将 Ultravox 文本流接入独立 TTS。框架可直接运行“上游音频理解出文本 + 下游自有 TTS 合成”的半级联拓扑，但未针对该路径引入额外的首音协同优化。
- **运行期消息追加缺口**：基线 commit 中 OpenAI Realtime 的 `_handle_messages_append` 尚未实现，仅输出 `logger.error("!!! NEED TO IMPLEMENT MESSAGES APPEND")`。
- **上游转写回填**：聚合器通过 `LLMServiceMetadataFrame` 识别出实时模型服务后自动切换至 realtime 模式（`LLMUserAggregator._handle_llm_service_metadata`），用户侧转写延迟至助手开始回复时写入本地上下文。
- **判停归属切换**：启用 OpenAI 服务端 VAD 时，官方推荐搭配 `ExternalUserTurnStrategies`，将服务端 `speech_started` 事件转换为 `ProposedUserStartedSpeakingFrame` 交由聚合器广播打断（`OpenAIRealtimeLLMService._handle_evt_speech_started`）；设 `turn_detection=False` 时切换为客户端手动判停，本地判停完成后依次发送 `input_audio_buffer.commit` 与 `response.create`（`_handle_user_stopped_speaking`），打断时执行清空输入缓冲、重放前导音频（pre-roll）与 `response.cancel`（`_handle_interruption`）。Gemini Live 不产出服务端回合帧，需由本地 VAD 跟踪回合；当 `GeminiVADParams(disabled=True)` 时，客户端通过 `activity_start` / `activity_end` 显式划定语音窗口（`GeminiLiveLLMService._handle_user_started_speaking` / `_handle_user_stopped_speaking`）。
- **音频截断近似计算**：`OpenAIRealtimeLLMService._truncate_current_audio_response` 发送 `conversation.item.truncate` 时，取 `audio_end_ms = min(墙钟经过时间, 已接收音频总时长)`，计时起点为收到首个音频增量包的时刻（`_handle_evt_audio_delta`）。该值反映服务端下发进度而非终端实际播放进度，未扣除网络与播放队列缓冲。Gemini Live 适配器未实现客户端截断指令，依赖服务端自身下发的 `interrupted` 状态。
- **迟到音频帧过滤缺口**：`_handle_evt_audio_delta` 记录了 `response_id`，但未与已取消的响应 ID 做比对过滤；若上游在 `response.cancel` 后仍有在途音频包到达，存在被当作新回复送入下游播放的可能（推断，取决于上游服务端取消后的排空行为，待确认）。

### 首音相关机制

- **推理触发时机**：级联路径下一旦判停完成，`LLMUserAggregator._on_user_turn_inference_triggered` 立即调用 `push_aggregation()` 更新上下文并推送 `LLMContextFrame`；经 `deferred()` 包装的策略可在正式关闭用户回合前先行触发推理。
- **投机抢先生成（Speculative Inference）**：`EagerUserTurnStrategies` 适用于支持提前输出预判转写（eager transcript）的流式 STT（如 Deepgram Flux、Cartesia）。当 STT 预测说话即将结束时，聚合器基于预判转写构造临时上下文（`LLMUserAggregator._run_speculative_inference`，不污染正式上下文），并由 LLM 服务内的 `SpeculationGate` 暂存输出帧；待正式判停确认且定稿转写与预判转写匹配（`NormalizedMatch` / `ExactMatch`）后立即放行，不匹配则丢弃重跑。
- **TTS 文本聚合粒度**：默认 `TextAggregationMode.SENTENCE` 使用 `SimpleTextAggregator` 缓冲至句末标点（代码注释估计每句引入约 200–300 ms 聚合等待）；切换为 `TextAggregationMode.TOKEN` 后可将 token 流直通支持流式文本输入的 TTS 服务。发送前可通过 `skip_aggregator_types`、`text_transforms`、`text_filters`（如 `utils/text/markdown_text_filter.py`）执行符号清洗与发音替换。
- **TTS 连接与上下文复用**：WebSocket TTS 默认在同一 LLM 回复回合内复用音频上下文 ID（`reuse_context_id_within_turn=True`），使跨句音频保持韵律连续；不支持取消协议的 TTS 在打断后需经 `InterruptibleTTSService` 断开重连，下一轮首音将额外承担一次建连开销（推断）。
- **分段时延度量**：各 `FrameProcessor` 采集自身 TTFB、处理耗时与 TTS 首音频耗时（`FrameProcessor.process_ttfa_metrics`）；`observers/user_bot_latency_observer.py` 统计“用户停说 → 助手出声”端到端延迟，并在 `enable_metrics=True` 时拆解各服务 TTFB、文本聚合等待、工具调用耗时以及未被任何服务认领的调度空档。仓库未附带基准实测数值。

### 评测与测试工具

- **处理器级单元测试**：仓库根目录 `tests/` 下包含 282 个 `test_*.py` 文件，其中 53 个使用内置测试运行器 `tests/utils.py:run_test`（对应 `src/pipecat/tests/utils.py`），可在无外部网络服务依赖的条件下向单个处理器注入输入帧并断言上下行输出帧序列。
- **端到端行为评测**：CLI 命令 `pipecat eval run`（`cli/commands/eval.py`）以 `-t eval` 模式启动待测流水线，由评测线束作为 RTVI 客户端接入模拟用户交互（`evals/client.py`、`evals/harness.py`），支持两类场景定义（`evals/scenario.py`）：
  - **确定性脚本（`turns:`）**：逐轮定义用户输入与期望事件，覆盖 `function_call`、`function_call_stopped`（区分正常结束与取消）、`llm_response`、`tts_response`、`response`、`bot_interrupted`、VAD/回合事件及 `llm_marker`（`evals/events.py`）；断言支持 `within_ms` 时延预算、`absent: true` 负向约束与 `eval:` LLM 评分准则，用户轮支持通过 `send_after: {event, delay_ms}` 精确注入打断插话（`evals/script.py`）。
  - **目标导向仿真（`persona:` + `goal:`）**：由 LLM 扮演具有特定意图的用户完成多轮对话，对话结束后由 Judge 模型按逐轮二元准则判定是否达标（`evals/simulation.py`、`evals/judge.py`）。
  - **测试模态**：支持纯文本（RTVI `send-text`）与全音频（使用 Kokoro 合成或预录音频作为上行输入，使用 Moonshine 转写助手下行音频后送交 Judge，`evals/audio.py`、`evals/tts.py`）两种模式，并可通过 `--repeat N` 聚合多次运行的通过率与失败分布（`evals/suite.py`、`evals/results.py`）。
- **内置回归场景集**：`evals/release/` 覆盖插话打断、空转写、异步工具取消、餐厅预订仿真等发布前回归用例；`evals/turn-completion/` 专项评测各文本模型输出 `●` / `◐` / `○` 语义判停标记的准确性。

### 进程与并发模型

运行期采用单进程 `asyncio` 协程模型。每个 `FrameProcessor` 至少维护输入与处理两个协程任务，输出传输层另行维护音频发送、时钟推进与视频发送任务。单个 `PipelineWorker` 承载一路会话；多 worker 间可通过内部消息总线交接会话控制权（`pipeline/worker.py:PipelineWorker.on_bus_message`，示例见 `examples/multi-worker/`）。多进程扩缩容与作业派发交由外部容器或托管 Runner 负责，核心仓库不包含类似 LiveKit Agents 的预热进程池调度器。

## 关键代码路径

| 功能 | 入口 | 说明 |
|---|---|---|
| 帧定义与优先级分类 | `frames/frames.py:Frame`、`SystemFrame`、`DataFrame`、`ControlFrame` | `interruptible` 字段支持逐帧定制可打断性 |
| 三级优先队列 | `processors/frame_processor.py:FrameProcessorQueue` | `StartFrame` > `SystemFrame` > 其他帧 |
| 打断广播与任务重建 | `processors/frame_processor.py:FrameProcessor.broadcast_interruption`、`_start_interruption` | 重建处理协程，保留不可打断帧 |
| 用户回合状态控制 | `processors/aggregators/llm_response_universal.py:LLMUserAggregator._on_user_turn_started`、`_on_user_turn_stopped` | 发出回合帧、广播打断、写入用户消息并触发推理 |
| 默认判停策略装配 | `turns/user_turn_strategies.py:default_user_turn_stop_strategies` | `TurnAnalyzerUserTurnStopStrategy(LocalSmartTurnAnalyzerV3)` |
| smart-turn 判停协同 | `turns/user_stop/turn_analyzer_user_turn_stop_strategy.py:TurnAnalyzerUserTurnStopStrategy` | VAD 停说 → 声学判停推理 → 等待定稿转写或 STT P99 超时 |
| smart-turn 本地推理 | `audio/turn/smart_turn/local_smart_turn_v3.py:LocalSmartTurnAnalyzerV3` | ONNX 推理，截取末尾 8 s 16 kHz 音频；内置 `smart-turn-v3.2-cpu.onnx` |
| VAD 参数与控制器 | `audio/vad/vad_analyzer.py:VADParams`、`audio/vad/vad_controller.py:VADController` | 默认 `confidence=0.7`、`start_secs=0.2`、`stop_secs=0.2` |
| 用户空闲检测 | `turns/user_idle_controller.py:UserIdleController` | 助手播报结束后开始计时，工具执行期与用户发言期暂停计时 |
| 投机抢先生成 | `turns/user_stop/eager_user_turn_stop_strategy.py:EagerUserTurnStopStrategy`、`turns/speculation_gate.py:SpeculationGate` | 依赖 STT eager 转写；遇工具调用立即回滚 |
| LLM 语义判停标记 | `turns/user_turn_completion_mixin.py:UserTurnCompletionLLMServiceMixin`、`FilterIncompleteUserTurnStrategies` | 模型输出 `●` / `◐` / `○` 标记，未完成时不播报回复 |
| 工具并发执行 | `services/llm_service.py:LLMService.run_function_calls`、`_run_function_call` | 每调用独立协程任务；`settled` 状态位拦截重复回调 |
| 打断时取消同步工具 | `services/llm_service.py:LLMService._handle_interruptions`、`_cancel_function_call_tasks` | 仅取消 `cancel_on_interruption=True` 的工具任务 |
| 工具结果聚合与再推理 | `llm_response_universal.py:LLMAssistantAggregator._handle_function_call_result`、`_maybe_push_context_after_function_result` | 合并同批并行调用结果；助手播报期间延后触发 |
| 异步工具消息协议 | `processors/aggregators/async_tool_messages.py`；`LLMAssistantAggregator._is_deferred` | 规范化 started / intermediate / final / cancelled 消息注入 |
| TTS 文本分句器 | `utils/text/simple_text_aggregator.py:SimpleTextAggregator`；`services/tts_service.py:TextAggregationMode` | 默认 `SENTENCE`（含中文句末标点），可切换为 `TOKEN` |
| TTS 打断清理 | `services/tts_service.py:TTSService._handle_interruption`、`InterruptibleTTSService._handle_interruption` | 清空缓冲，按厂商能力取消音频上下文或断开重连 |
| 词级时间戳绑定 | `services/tts_service.py:TTSService._add_word_timestamps` | 为 `TTSTextFrame` 绑定展示时间戳 pts |
| 播放端队列排空 | `transports/base_output.py:BaseOutputTransport.MediaSender.handle_interruptions` | 取消时钟任务并丢弃可打断音频帧 |
| 输入音频降噪滤波 | `transports/base_input.py:BaseInputTransport`（`audio_in_filter`）；`audio/filters/` | 适配 RNNoise、Koala、Krisp VIVA、ai-coustics |
| OpenAI Realtime 同步与截断 | `services/openai/realtime/llm.py:OpenAIRealtimeLLMService._handle_context`、`_process_completed_function_calls`、`_truncate_current_audio_response` | 仅同步新增工具结果；按接收墙钟估算截断位置 |
| OpenAI Realtime 会话重置 | `services/openai/realtime/llm.py:OpenAIRealtimeLLMService.reset_conversation` | 断开重连、重置工具登记并在下一轮重放历史 |
| Gemini Live 同步与重连 | `services/google/gemini_live/llm.py:GeminiLiveLLMService._handle_context`、`_handle_connection_error`、`_reconnect` | 连续 3 次重连失败视为致命错误；携带 resumption handle |
| Nova Sonic 主动会话轮转 | `services/aws/nova_sonic/session_continuation.py:SessionContinuationHelper` | 默认运行 360 s 后后台预建接续会话 |
| 前台委派后台推理 | `services/openai/live/llm.py:OpenAILiveLLMService`、`ResponsesDelegation`、`ClientDelegation`；`workers/llm/backend_llm_worker.py:BackendLLMWorker` | commentary / thinking 双通道协同 |
| 长会话上下文摘要 | `processors/aggregators/llm_context_summarizer.py:LLMContextSummarizer` | 摘要压缩时保证不切断未完成的工具调用对 |
| 服务故障自动切换 | `pipeline/service_switcher.py:ServiceSwitcherStrategyFailover` | 依据 `is_usable` 状态切换备用服务实例 |
| 自动化评测框架 | `evals/`（`scenario.py`、`script.py`、`simulation.py`、`judge.py`、`suite.py`）；CLI 入口位于 `cli/main.py` | 支持脚本化断言与模拟用户评测 |
| 处理器单元测试工具 | `tests/utils.py:run_test` | 单处理器帧序列输入输出断言 |
| 端到端延迟观测器 | `observers/user_bot_latency_observer.py`、`observers/turn_tracking_observer.py` | 分段 TTFB 与工具调用耗时拆解 |

## 对各机制的回答

- [判停](../../03-mechanisms/turn-detection.md)：由 user 聚合器内的 `UserTurnController` 按策略链驱动，默认回合开始策略为 VAD + 转写，结束策略为本地 `smart-turn` v3（`turns/user_turn_strategies.py:UserTurnStrategies`）。`TurnAnalyzerUserTurnStopStrategy` 在 VAD 停说后执行声学模型推理，确认语义完整后继续等待定稿转写或 STT P99 超时；S2S 模式下自动将 `wait_for_transcript` 置为 `False`。可按场景替换为 `SpeechTimeoutUserTurnStopStrategy`（纯静音超时）、`FilterIncompleteUserTurnStrategies`（LLM 输出 `●` / `◐` / `○` 标记）或 `ExternalUserTurnStrategies`（托管给服务端判停）。用户空闲计时由 `turns/user_idle_controller.py:UserIdleController` 在助手播报结束后启动，工具执行或用户发言期间自动挂起。
- [打断与截断](../../03-mechanisms/interruption.md)：用户回合开始即双向广播 `InterruptionFrame`（`SystemFrame`），各处理器在 `FrameProcessor._start_interruption` 中取消重建处理任务并丢弃可打断帧；LLM 流随任务取消中止，TTS 在 `TTSService._handle_interruption` 中清空缓冲并取消音频上下文，输出传输层在 `MediaSender.handle_interruptions` 中清空待播音频与时钟队列。级联路径支持词级上下文截断（仅到达 pts 播放时刻的 `TTSTextFrame` 写入上下文）；OpenAI Realtime 由 `_truncate_current_audio_response` 按“收到首个音频增量起的墙钟时间”发送 `conversation.item.truncate`，Gemini Live 无截断指令。可通过 `MinWordsUserTurnStartStrategy` 等开始策略提高打断触发条件；旧输出清理依赖“打断瞬间的队列冲刷”，未引入跨处理器的响应代际 ID 拦截在途迟到帧。
- [首音优化](../../03-mechanisms/first-audio.md)：TTS 默认采用按句聚合（`SimpleTextAggregator`，支持中文句末标点，命中标点后需等待下一个非空白字符确认断句），流式 TTS 可切换为 `TextAggregationMode.TOKEN` 逐 token 推送；投机抢先生成通过 `EagerUserTurnStopStrategy` + `SpeculationGate` 实现，依赖 STT 输出预判转写，确认前暂存输出、遇到工具调用立即回滚。仓库未提供首音延迟实测基准，待确认。
- [工具回合](../../03-mechanisms/tool-calls.md)：`LLMService.run_function_calls` 为每个调用派生异步任务，不阻塞主帧流水线；执行期播报通常在 `on_function_calls_started` 回调内推送 `TTSSpeakFrame`（注意其 `append_to_context` 默认为 `True`）。通过 `FunctionCallResultProperties.run_llm=False` 可跳过回传后的二次推理；并行工具调用自动合并为单次再推理，且若助手正在说话则延后至播报完毕再推送上下文；`cancel_on_interruption=False` 的异步工具在打断后继续运行，迟到结果以 `developer` 消息补充注入。
- [会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)：S2S 适配器仅将新完成的工具结果从本地上下文差分同步至上游，其余本地改动不回传；断线恢复策略因厂商而异：OpenAI Realtime 无自动重连，依赖 `reset_conversation` 手动重建并重放历史；Gemini Live 支持最多 3 次自动重连并携带 resumption handle；Nova Sonic 通过 `SessionContinuationHelper` 定期主动轮转会话。长会话可挂载 `LLMContextSummarizer` 压缩本地上下文，但对 S2S 上游需配合会话重建方能生效。
- [音频前处理](../../03-mechanisms/audio-preprocessing.md)：输入传输层支持挂载 `audio_in_filter`（`audio/filters/` 提供 RNNoise、Koala、Krisp VIVA、ai-coustics 封装），VAD 支持 Silero、Krisp VIVA 与 ai-coustics Quail。核心仓库未包含服务端声学回声消除（AEC）实现，回声消除交由终端设备或底层 WebRTC 媒体栈完成。
- [评测](../../03-mechanisms/evaluation.md)：`pipecat eval` 以 RTVI 客户端驱动待测流水线，支持确定性脚本（`turns:`）与 LLM 用户仿真（`persona:`），可断言 `function_call`、`bot_interrupted`、`within_ms` 时延预算、`absent` 与 `send_after` 插话时机，覆盖文本与音频（Kokoro 合成 + Moonshine 转写）双模态，支持 `--repeat` 统计稳定性；单元层提供 `tests/utils.py:run_test`。

## 取舍与局限

- **“空间式”队列冲刷难以拦截网络在途迟到帧**：打断仅清空触发时刻各处理器队列内的可打断帧，未维护全局响应代际或按 `response_id` 过滤；打断广播完成后才从上游 WebSocket 到达的残余音频包仍可能重新进入下游播放队列（OpenAI Realtime 适配器未校验已取消的 `response_id`，推断）。
- **TTS 输出帧未继承触发帧的可打断属性**：`TTSService` 合成出的 `TTSAudioRawFrame` 不会自动继承上游 `TTSSpeakFrame` 的 `interruptible=False` 属性，若需实现不可打断的系统提示音需在传输层或自定义处理器中另行保护（推断）。
- **S2S 路径下工具结果回传受前导播报阻塞**：`FunctionCallResultFrame` 作为普通 `DataFrame` 需流经输出传输层，排在已入队音频之后到达 assistant 聚合器，且聚合器在助手说话期间会延后推送上下文；因此模型自身生成的前导语音播完前，工具执行结果无法回传上游（推断；`OpenAILiveLLMService` 已改为在 `push_frame` 内直接拦截结果帧即时回传）。
- **`run_llm=False` 在 S2S 路径下的延迟同步风险**：设 `run_llm=False` 时结果暂不推送上下文、亦不立即发往上游，需等待下一次上下文推送才一并补发并调用 `response.create`，在开启服务端自动 VAD 响应时可能与上游自发生成的回合产生时序竞争（推断，待确认）。
- **S2S 状态管理分散在各厂商子类**：历史重放格式（OpenAI 拼接为单条 user 消息、Gemini 将工具调用转为纯文本、Nova 丢弃工具消息）、重连策略与截断精度均各自实现，`reset_conversation` 未上提至统一基类，可作为各厂商实时接口行为差异的对照参考，但不宜直接视为跨上游可移植的统一语义。
- **Gemini Live 重连存在重复回传旧工具结果的隐患**：`_disconnect` 清空了已完成工具登记表，但重连后未像 OpenAI 适配器那样先以 `send_new_results=False` 静默重建基线登记（推断）。
- **投机抢先生成不覆盖工具调用回合**：投机阶段一旦解析出工具调用即整体撤销重跑，避免产生外部副作用。
- **提示语默认写入模型上下文**：`TTSSpeakFrame.append_to_context` 默认为 `True`，不希望填充语污染上下文时需显式关闭；S2S 流水线不含独立 TTS 节点，无法直接消费 `TTSSpeakFrame` 播报本地固定提示语。
- **接口迭代频繁**：历史版本遗留较多废弃参数（如 `aggregate_sentences`、`UninterruptibleFrame`、`filter_incomplete_user_turns`），阅读外部早期示例时需核对当前版本签名。

## 2026 Q4 后续版本演进（v1.15–v1.18+ 与 PhoneLLM）

以下进展依据 Pipecat 官方 `v1.15–v1.18+` Release / Changelog 与 Pipecat Labs 技术发布（2026-10 至 2026-12）核实，补充基线 commit `422ad13`（1.12.0）之后的演进：

- **多模态界面协同与共享连接生命周期（`v1.17–v1.18+`）**：新增 `pipecat.workers.ui`（`UIWorker`），通过无障碍树快照（accessibility snapshots）观测客户端页面结构，并经 RTVI 协议下发 `scroll_to`、`highlight`、`select_text`、`click` 等前端界面操作指令，实现语音播报与图形界面联动；新增 `pipecat.utils.shared`（`acquires` / `releases` 装饰器），为多处理器共享底层传输客户端提供异常安全的引用计数与生命周期回收。
- **语音发音控制、SIP 队列化转接与滤波器错误传播（`v1.16–v1.18+`）**：内置跨厂商统一的 IPA 音素发音替换转换器（pronunciation transforms）；支持通过 `UserIdleTimeoutUpdateFrame` 在会话运行期动态调整用户空闲超时阈值；新增 `DailySIPTransferFrame` 与 `DailySIPReferFrame`，支持将 SIP 盲转/协商转接指令排入当前助手语音队列尾部，确保“正在为您转接”提示语完整播完后再执行信令转接；`AICFilter`、`KoalaFilter`、`RNNoiseFilter` 等输入音频滤波器在 `start()` 初始化失败时改为显式发出 `ErrorFrame`，避免静默失效。
- **声明式状态机与 S2S 链路的适用边界（`pipecat.flows`）**：并入核心仓库的 `flows/` 扩展了声明式 YAML/JSON 状态机定义能力，但其节点迁移机制依赖即时修改本地对话上下文并热替换工具表，因此仍主要面向级联链路；在 S2S 链路下，受限于上游实时会话对中途改写历史与热替换工具表的协议约束，仍无法无损套用同一套状态机热切换语义。
- **语音专用非推理文本模型（Pipecat Labs `PhoneLLM`）**：针对通用推理模型（thinking models）因隐式思维链导致首 token 延迟（TTFT）飙升的问题，Pipecat Labs 基于 NVIDIA Nemotron 3 Nano 训练并开源了专用于级联语音对话的 `PhoneLLM Alpha 2` 系列权重与配套评测集 `PhoneBench`。其中 `PhoneLLM Mini` 采用 30B 总参数 / 约 3.5B 激活参数的 MoE 架构，剥离冗余推理 token 并原生对齐 `pipecat.flows` 工具调用格式，在 Modal、Baseten、Cloudflare Workers AI 等托管环境下实测 TTFT 约为 300 ms；`PhoneLLM Max`（120B / A12B）则引入受控微推理（microthinking）以兼顾多步复杂业务逻辑。

## 相关

- 机制页：[判停](../../03-mechanisms/turn-detection.md)、[打断与截断](../../03-mechanisms/interruption.md)、[首音优化](../../03-mechanisms/first-audio.md)、[工具回合](../../03-mechanisms/tool-calls.md)、[会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)、[音频前处理](../../03-mechanisms/audio-preprocessing.md)、[评测](../../03-mechanisms/evaluation.md)
- 项目页：[pipecat-flows](pipecat-flows.md)、[livekit-agents](livekit-agents.md)、[smart-turn](../turn-vad/smart-turn.md)、[openai-realtime-agents](openai-realtime-agents.md)
- 对比页：[framework-matrix](../../05-comparison/framework-matrix.md)、[decision-guide](../../05-comparison/decision-guide.md)
- 专题页：[OpenAI Skydive 实时音视频桌面控制专题](../../02-architectures/essays/openai-skydive-live-computer-use.md)（对照 `OpenAILiveLLMService` 双通道委派与 `UIWorker` 界面协同）
