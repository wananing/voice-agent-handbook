# 级联架构：流式 ASR → 文本 LLM → 流式 TTS

> 状态：草稿
> 最后更新：2026-12-19

**核心特征**：级联架构将实时语音交互解耦为"流式语音识别（ASR）→ 文本推理与工具调度（LLM）→ 流式语音合成（TTS）"三个独立阶段。阶段间以显式文本作为接口，支持在出声前执行确定性规则拦截、内容审核与发音改写，且任一环节均可独立替换与评测。其主要工程挑战在于多阶段延迟叠加：若任一衔接处退化为整段阻塞等待，端到端首音延迟将比三个模型自身的首包耗时之和多出 1–2 秒。因此，级联架构的设计核心在于**全链路流式重叠与关键路径裁剪**。

---

## 1. 链路拓扑与数据流

```
 麦克风 ─► 判停层（VAD + 语义判停 / 按键状态机）
              │ 实时音频帧
              ▼
         ┌──────────┐ partial / final ┌──────────┐  token 流  ┌──────────┐  短语/句子  ┌──────────┐  PCM/Opus ┌──────────┐
         │ 流式 ASR │───────────────► │ 文本 LLM │──────────► │ 切句缓冲 │───────────► │ 流式 TTS │─────────► │ 下行限速 │─► 播放
         │ (预建连) │                 │ 工具调用 │            │ 首段短切 │             │ (预热池) │           │ 播放回执 │
         └──────────┘                 └────┬─────┘            └──────────┘             └────┬─────┘           └────┬─────┘
                                           │ 结构化调用                                      │                      │
                                           ▼                                                 └──────────┬───────────┘
                                    工具执行与收口层                                                    ▼
                                （模板直念 / 回传续写）                                  本地上下文存储（按实际播放进度截断）
```

三个模型阶段之间传递的数据均为纯文本：对话上下文由应用层本地维护，每次推理请求可精确控制注入的历史窗口、系统状态块与工具表。级联是目前生产环境（尤其是中文与多工具业务场景）应用最广泛的链路形态。

---

## 2. 适用边界

**适用场景**：

- **要求出声前内容可控与可审计**：高合规要求、金融/医疗/客服等需要严格事实约束的场景，可在文本进入 TTS 前执行敏感词过滤、数字格式校验或确定性改写。
- **工具调用密集或包含写操作**：工具参数由成熟的文本 LLM 生成；执行结果既可填入固定模板交由 TTS 直接播报（跳过二次 LLM 推理），也可在需要组织语言时仅付出一次文本 LLM 的首 token 耗时（TTFT）。
- **依赖高推理能力或特定领域微调模型**：可直接接入任意前沿文本模型或针对语音对话微调的低延迟 MoE 模型（如关闭思考链的轻量模型），不受端到端语音模型推理上限的制约。
- **中文、方言、儿童语音或专业术语场景**：可独立选用带热词增强、二遍纠错或领域微调的专用 ASR，并配合支持拼音标注与文本规范化（TN）的中文 TTS。
- **自托管与混合云部署**：各阶段均可独立部署于本地 GPU（如 `FunASR` + `vLLM` + `CosyVoice2/3` 或 `VoxCPM2`）或按需混用不同云厂商接口。

**受限场景**：

- **追求极致日常闲聊首音与副语言表现力**：级联至少包含一段 TTS 首包开销，且标准 ASR 转写会丢失用户语调、笑声、叹气等副语言特征；此类纯闲聊场景下端到端 [S2S](s2s.md) 更具优势。
- **无法承担多服务连接管理的极简原型**：需同时维护 ASR、LLM、TTS 三组流式会话、超时重试与连接池。

---

## 3. 核心指标权衡与关键路径优化

| 评估维度 | 级联链路表现 | 技术说明 |
|---|---|---|
| 普通回合首音延迟 | 中（优化后约 1.1–1.4 s） | 首音 ≈ 判停耗时 + ASR 定稿残余 + LLM 首 token 与首段切句 + TTS 首包 + 下行与播放缓冲。按键硬件实测有内容首音 P50 约 1.4 s（同条件云端 S2S 约为 0.87–0.96 s） |
| 工具回合首音延迟 | 较快（约 1.3–1.6 s） | 模板化结果可直接送 TTS 播报；需模型二次组织语言时仅增加文本 TTFT 且前缀 KV 缓存稳定。同套按键项目实测级联工具回合 P50 约 1.4 s，快于 S2S 工具回合的 2.1 s |
| 内容可控性与一致性 | 高 | 文本先于音频产生；系统提示语、工具模板播报与模型自由回复共用同一 TTS 音色，不存在多音色割裂 |
| 副语言与情感自然度 | 中 | 受限于文本接口的信息损失以及 TTS 在长句或跨句拼接时的韵律平滑度 |
| 供应商锁定程度 | 低 | 三段均具备标准化接口与多家商业云、开源权重替代方案 |
| 级联误差传播 | 存在 | ASR 同音字误识会直接误导下游 LLM 推理与工具参数提取，需配合热词表与工具层前置准入校验（Gate）缓解 |

### 3.1 五段延迟拆解与流式重叠策略

详细公式见 [first-audio](../03-mechanisms/first-audio.md) 与 [latency-budget](../01-foundations/latency-budget.md)：

| 关键路径阶段 | 朴素串行实现的额外开销 | 流式衔接与非关键路径化手段 |
|---|---|---|
| ① 端点判停 | 固定长静音阈值（如 800 ms）造成每轮固定空等 | VAD 短静音（约 200 ms）触发轻量音频语义判停（如 `smart-turn v3.2`），或采用融合语义判停的流式 STT（如 Deepgram `/v2/listen` `Flux` 原生输出 `EagerEndOfTurn` / `EndOfTurn`） |
| ② ASR 定稿残余 | 判停后才整段上传识别 | 回合开始（按键按下或 VAD 起点）即建立双向流式连接并实时喂帧，判停时刻仅需等待末尾百毫秒级定稿残余 |
| ③ LLM 首 token 与首段切分 | 等完整句子生成后才调用 TTS；推理模型默认开启长思考链 | **关闭思考模式（Thinking）** 或选用专为语音优化的无思考链 MoE 模型（如火山方舟/阿里云百炼显式设 `enable_thinking=False`，Pipecat Labs `PhoneLLM Mini` 30B-A3.5B 将 TTFT 压至 ~300 ms）；首段遇中文标点且满 6 字即切分送交 TTS |
| ④ TTS 连接与首包合成 | 拿到首段文本后才发起 TLS/WebSocket 握手 | 回合开始时并行预热 LLM 与 TTS 连接池；支持双向增量文本流入的云端 TTS（如火山 TTS v3、百炼 `cosyvoice-v2` / `cosyvoice-v3-flash` `duplex` 模式）在单会话内流式推入 token/短语 |
| ⑤ 下行传输与起播 | 整句音频合成完毕后一次性下发 | 服务端按 20 ms / 60 ms 帧实时节奏限速下发，播放当前句的同时后台并行预合成下一句 |

按上述五项手段核算，在不更换底层模型的前提下，开放麦级联的理论有内容首音可由朴素串行的约 3.6 s 降至 1.1–1.4 s（基于分段耗时的理论推算值，详见专题文 [级联架构的首音优化](essays/cascade-first-audio-optimization.md)）。

### 3.2 级联流式实现中的三项高频边界约束

1. **抢先生成（Speculative Generation）禁止提前执行有副作用的工具**：开放麦下利用 `EagerEndOfTurn` 或 `PREFLIGHT_TRANSCRIPT` 提前启动 LLM 推理时，若用户在判停最终确认前继续说话（`TurnResumed`）或二遍 ASR 修正了关键词，投机推理必须作废。因此输出音频须由代际闸门（如 Pipecat `SpeculationGate`、LiveKit `schedule_speech=False`）扣留，且工具调用必须延迟至回合正式确认后执行。
2. **中文切句器不可依赖空白符分词**：部分源自英文生态的实现（如 `unmute`）按空格切分流式词块，直接用于中文会导致整段回复积压至 `EOS` 才送入 TTS。中文分句器必须按中文全角标点配合字数上限（如首段 12–15 字无标点强制切分）工作。
3. **云端双向流式 TTS 的会话状态与取消协议约束**：
   - 火山引擎双向流式 TTS v3 官方协议规定，`CancelSession (101)` **仅允许在 `SessionStarted (150)` 之后、`FinishSession (102)` 之前发送**；若客户端已推完文本并发送 `FinishSession`，在后续音频播放中途发生打断时严禁再发 `CancelSession`，否则会触发服务端协议错误。
   - 阿里云百炼 CosyVoice 双工流式接口（`streaming: "duplex"`）在单次 `run-task` 内通过 `continue-task` 增量推入文本（载荷省略 `model` 字段），但两次 `continue-task` 间隔或连接空闲超过 **60 秒** 服务端将主动断开连接，连接池淘汰阈值需小于 60 秒。

---

## 4. 状态一致性与打断控制

### 4.1 基于播放进度结算对话上下文

级联链路中 LLM 的流式生成速率远高于音频实时播放速率。当用户在播报中途打断时，写入本地上下文存储的助手回复必须截断至**客户端实际已播放的位置**，而非 LLM 已生成的全文：

- **词级时间戳对齐**：若 TTS 返回词级或字符级时间戳（如部分商业云 TTS，或 Pipecat 按 `pts` 时钟释放 `TTSTextFrame`），可按打断时刻精确截取已播词序列；
- **句级回执加时长比例估算**：6 个主流开源中文自托管 TTS 目前均不输出流式词级时间戳（VoxCPM 的 `stable-ts` 为生成后离线对齐）。此时应以句为单位跟踪客户端 `playback.started / ended / interrupted(played_ms)` 回执，已播完的句子全量记入历史，被打断的当前句按 `played_ms / sentence_duration_ms` 比例截取字符前缀。

### 4.2 在途迟到帧的代际隔离

取消流式 LLM 任务与异步 TTS 流后，网络缓冲区或后台协程仍可能继续产出少量残余文本块与 PCM 帧。运行时必须维护单调递增的发声代际号（`generation`），在入队、授权与逐帧下发三处校验代际，丢弃所有归属旧代际的迟到数据（详见 [floor-control](floor-control.md)）。

---

## 5. 代表性开源实现对照

| 项目 | 级联管线组织方式 | 关键源码位置 |
|---|---|---|
| [pipecat](../04-projects/frameworks/pipecat.md) | 帧驱动处理器链：`transport.input → STT → user_aggregator → LLM → TTS → transport.output → assistant_aggregator`；按 `pts` 释放词级文本帧 | `processors/aggregators/llm_response_universal.py`、`transports/base_output.py` |
| [livekit-agents](../04-projects/frameworks/livekit-agents.md) | `AgentSession(stt=..., llm=..., tts=...)`；以 `SpeechHandle` 优先队列统一调度模型回复、工具执行与 `say()` 播报 | `voice/agent_session.py`、`voice/agent_activity.py` |
| [xiaozhi-esp32-server](../04-projects/devices/xiaozhi-esp32-server.md) | 多线程队列串联 Silero VAD → ASR → LLM → 分句 TTS → 60 ms 步进限速下发；工具返回支持 `RESPONSE`（直念）与 `REQLLM`（再生成）分流 | `main/xiaozhi-server/core/connection.py`、`core/providers/tts/base.py` |
| [unmute](../04-projects/full-duplex/unmute.md) | Kyutai 流式 STT（含停顿预测头）+ OpenAI 兼容文本 LLM + Kyutai 流式 TTS；LLM 请求与 TTS 建连并行发起 | `unmute/unmute_handler.py` |
| [ten-framework](../04-projects/frameworks/ten-framework.md) | 基于有向图的扩展节点编排（ASR 扩展 → `main_control` → LLM 扩展 → TTS 扩展） | `ai_agents/agents/examples/voice-assistant/tenapp/property.json` |

---

## 6. 关联页面

- 基础概念：[asr](../01-foundations/asr.md)、[tts](../01-foundations/tts.md)、[vad](../01-foundations/vad.md)、[transport](../01-foundations/transport.md)、[latency-budget](../01-foundations/latency-budget.md)
- 相邻架构：[半级联](half-cascade.md)、[端到端 S2S](s2s.md)、[原生全双工](full-duplex.md)、[回合模型](turn-model.md)、[话筒归属](floor-control.md)、[状态与上下文](state-and-context.md)
- 核心机制：[判停](../03-mechanisms/turn-detection.md)、[首音优化](../03-mechanisms/first-audio.md)、[打断与截断](../03-mechanisms/interruption.md)、[工具回合](../03-mechanisms/tool-calls.md)、[评测](../03-mechanisms/evaluation.md)
- 专题论述：[级联架构的首音优化](essays/cascade-first-audio-optimization.md)
