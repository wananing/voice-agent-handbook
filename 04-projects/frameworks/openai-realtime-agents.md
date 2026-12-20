# openai-realtime-agents

> 仓库：https://github.com/openai/openai-realtime-agents
> 许可：MIT（见仓库 LICENSE 文件）
> 分析基于：commit 94c9e91（2026-01-07，锁定 `@openai/agents-realtime@0.0.5`）；文末附 2026 Q4 生产级 OpenAI Agents SDK 与 Realtime GA 演进核实
> 状态：草稿
> 最后更新：2026-12-19

仓库内路径默认相对 `src/app/`。核心会话状态机位于外部依赖 OpenAI Agents SDK 中，本仓库 `package-lock.json` 锁定 `@openai/agents-realtime@0.0.5`（`@openai/agents-core` 同为 `0.0.5`），下文标注“SDK”的代码定位均取自该锁定版本 npm 包的 `dist/*.mjs`。标注“推断”的结论由静态代码路径推导得出，未经运行期实测。

## 定位

本仓库是 OpenAI 官方发布的 Realtime API 多智能体编排参考示例，基于 Next.js 与 TypeScript 构建，由浏览器通过 WebRTC 直连 OpenAI Realtime API。该项目定位于架构模式演示而非通用生产运行时，重点展示两种基于 Agents SDK 的多角色协同拓扑（`README.md`）：

1. **Chat-Supervisor（前台接待 + 后台督导）**（默认场景，`agentConfigs/index.ts:defaultAgentSetKey`）：前台端到端实时语音模型仅承担寒暄、槽位收集与播报中性过渡填充语，复杂推理与外部工具调用统一通过单一委派工具交由后台文本模型（`gpt-4.1`）完成，再将结果回传前台朗读。
2. **Sequential Handoff（顺序角色交接）**：多个实时语音角色通过工具调用显式移交会话控制权，每次移交通过 `session.update` 替换当前连接的 `instructions` 与 `tools`。

与通用语音编排框架的核心区别在于：判停、打断与主对话上下文全部托管于 OpenAI 服务端，客户端不包含独立的音频前处理或发言调度层；后台委派与角色交接均构建于提示词约束与标准 `function_call` 之上，适合作为评估“前台 S2S + 后台文本模型”工程代价的基准参照。

## 整体架构

```
浏览器客户端（Next.js 页面）
  │ getUserMedia → RTCPeerConnection（可选 Opus / PCMU / PCMA）
  ▼
SDK RealtimeSession（OpenAIRealtimeWebRTC 传输层）
  ├─ 本地 history 镜像（依据服务端下发事件被动重建）
  ├─ 工具执行：收到 response.output_item.done 完整 function_call 后立即在浏览器端调用
  ├─ 角色交接（handoff）：transfer_to_<agent> → session.update(instructions, tools, voice) → output + response.create
  └─ 输出护栏（outputGuardrails）：按输出转写字符数分段异步分类，违规时触发 interrupt 并注入纠正消息
  │ WebRTC DataChannel（JSON 控制事件）
  ▼
OpenAI Realtime API（gpt-4o-realtime-preview-2025-06-03；server_vad；输入转写 gpt-4o-mini-transcribe）

Chat-Supervisor 后台链路：
  getNextResponseFromSupervisor.execute
    → fetch /api/responses（Next.js 服务端路由，非流式代理 Responses API）
    → gpt-4.1 ⇄ 本地模拟工具串行循环（parallel_tool_calls: false）
    → 返回 { nextResponse } 作为 function_call_output 回传前台模型重生成语音
```

**核心抽象**（位于 `@openai/agents-realtime@0.0.5`）

| 抽象 | 位置 | 作用 |
|---|---|---|
| `RealtimeAgent` | SDK `realtimeAgent.mjs:RealtimeAgent` | 封装单个角色的 `instructions`、`tools`、`handoffs` 与 `voice`；并非独立模型连接，同一会话内所有角色共享同一条 Realtime 连接，且首次出声后不可变更 `voice` |
| `RealtimeSession` | SDK `realtimeSession.mjs:RealtimeSession` | 维护本地历史镜像、调度本地工具执行、处理角色交接并运行输出转写护栏 |
| `OpenAIRealtimeWebRTC` / `OpenAIRealtimeWebSocket` | SDK `openaiRealtimeWebRtc.mjs`、`openaiRealtimeWebsocket.mjs` | 底层传输适配层；本示例采用浏览器 WebRTC 路径（`hooks/useRealtimeSession.ts`） |
| `tool({ execute })` | SDK `@openai/agents-core` | 标准函数工具定义，在本示例中直接运行于浏览器上下文 |
| `handoff` | SDK core `handoff.mjs` | 自动生成无参数的 `transfer_to_<name>` 转移工具 |

**Chat-Supervisor 单次委派时序**

1. 服务端 `server_vad` 判定用户停说（`App.tsx:updateSession` 配置 `threshold=0.9`、`silence_duration_ms=500`、`create_response=true`），服务端自动启动 `response #1`。
2. 前台 `chatAgent` 依据系统提示词先输出一句中性填充语音（如 `"One moment."`），并在同一响应内发起 `getNextResponseFromSupervisor(relevantContextFromLastUserMessage)` 工具调用（`agentConfigs/chatSupervisor/index.ts`）。系统提示词以严格白名单限制前台职责边界，后台业务工具仅以 YAML 文档形式附于提示词内供收集参数参考，禁止前台直接调用。
3. SDK 在收到 `response.output_item.done` 完整函数调用事件后立即触发本地执行（SDK `openaiRealtimeBase.mjs:OpenAIRealtimeBase`、`realtimeSession.mjs:RealtimeSession.#handleFunctionToolCall`），不等待整个 `response #1` 结束或填充语播放完毕，并在调用前将当前本地 `history` 深拷贝注入 `context.history`。
4. `agentConfigs/chatSupervisor/supervisorAgent.ts:getNextResponseFromSupervisor.execute` 过滤出 `type === 'message'` 的历史条目，经 `JSON.stringify` 序列化后与 `relevantContextFromLastUserMessage` 拼接为单条 `user` 消息，通过 `/api/responses`（`stream: false`）请求后台 `gpt-4.1`；`handleToolCalls` 在服务端路由外串行循环执行模拟业务工具，直至后台模型产出最终纯文本回答。
5. 工具返回 `{ nextResponse }`，SDK 序列化后调用 `sendFunctionCallOutput(toolCall, result, true)`，依次向 Realtime API 发送 `conversation.item.create(function_call_output)` 与 `response.create`（SDK `openaiRealtimeBase.mjs:OpenAIRealtimeBase.sendFunctionCallOutput`）。
6. 前台实时模型启动 `response #2`，将后台返回的文本重新生成为语音播报。尽管提示词要求逐字照读（`"read verbatim"`），由于本质上经过了一次模型重生成，仓库自带示例对话中仍存在措辞改写现象（见 `chatSupervisor/index.ts` 示例段）。

仓库 `README.md` 披露的唯一时延参考值：自前台填充语播放完毕至实质性回答开始出声约为 2 s。对应链路时间线如下（静态推导）：

```
用户停说 ──server_vad 静音 500 ms──▶ response #1
  ├─ 前台模型输出填充语音频 "One moment."       ◀ 首次出声（与常规 S2S 首音相当）
  ├─ 同一 response 内产出 function_call
  │    └─ SDK 立即并发请求：fetch /api/responses → gpt-4.1（stream: false）
  │                       [→ 串行执行业务工具 → 再次请求 gpt-4.1]
  │       （与客户端填充语播放时间重叠）
  ├─ 回传 function_call_output + 发送 response.create
  └─ response #2：前台模型将 nextResponse 重生成为音频  ◀ 二次出声（实质内容播报）
```

**委派参数显式复述末句要点的原因**：Realtime API 的用户输入转写与模型回复生成异步并行，SDK 需待 `input_audio_transcription.completed` 事件到达后才调用 `conversation.item.retrieve` 回填本地历史文本（SDK `openaiRealtimeBase.mjs`），因此前台模型发起工具调用时本地 `history` 中往往尚未写入用户刚刚说完的最后一句转写。示例通过在提示词中声明 `"the supervisor may not have access to that message"`，要求前台模型在调用参数 `relevantContextFromLastUserMessage` 中自行概括末句语义，以此规避异步转写竞态。

**Sequential Handoff 单次交接流程**（SDK `realtimeSession.mjs:RealtimeSession.#handleHandoff`）：

1. 当前角色调用自动生成的 `transfer_to_<name>` 工具；
2. SDK 执行 `#setCurrentAgent(newAgent)`，并由 `updateSessionConfig` 发送 `session.update` 全量替换会话的 `instructions` 与 `tools`；
3. 调用 `sendFunctionCallOutput(toolCall, '{"assistant":"<name>"}', true)` 闭合工具回合，触发新角色在新指令集下直接生成回复。

**两种编排模式对比**

| 维度 | Chat-Supervisor | Sequential Handoff |
|---|---|---|
| 切换对象 | 推理模型：复杂推理与工具调用卸载至强文本模型 | 系统指令与工具表：底层实时模型与音色保持不变 |
| 触发机制 | 普通函数工具，在 `execute` 内同步请求 Responses API | SDK 自动注入的无参数 `transfer_to_<name>` 工具 |
| 路由决策方 | 前台实时模型（受提示词白名单约束） | 当前活跃角色（依据各目标角色的 `handoffDescription`） |
| 上下文视图 | 后台每次接收剔除工具记录后的全量消息历史快照 | 共享同一服务端 `conversation` 状态 |
| 语音输出方式 | 前台先播填充语，待后台返回后再重生成语音 | 目标角色接管后直接生成语音 |
| 附加延迟开销 | 至少一次非流式文本模型往返 + 前台二次语音生成 | 一次轻量工具往返 + `session.update` |

交接过程中服务端 `conversation` 保持连续，新角色可见完整前序上下文（`@openai/agents-core` 支持的 `inputFilter` 在该版 realtime 模块中未启用）。在零售客服场景（`agentConfigs/customerServiceRetail/index.ts`）中，四个角色两两互通且统一固定为 `sage` 音色；其中退货角色（`customerServiceRetail/returns.ts` 的 `checkEligibilityAndPossiblyInitiateReturn`）在工具内部额外请求 `o4-mini` 判定退货资格，属于在 Handoff 拓扑内局部嵌套 Supervisor 推理的混合写法。

## 关键代码路径

| 功能 | 入口 | 说明 |
|---|---|---|
| 示例场景注册表 | `agentConfigs/index.ts:allAgentSets` | 注册 `simpleHandoff`、`customerServiceRetail`、`chatSupervisor` 三套配置 |
| WebRTC 会话建连 | `hooks/useRealtimeSession.ts:connect` | 装配 WebRTC 传输层、目标模型、输入转写模型与 `outputGuardrails` |
| 临时会话密钥签发 | `api/session/route.ts:GET` | Next.js 服务端代向 `/v1/realtime/sessions` 申请客户端临时凭证 |
| 判停切换与按键说话 | `App.tsx:updateSession`、`handleTalkButtonDown`、`handleTalkButtonUp` | PTT 模式下设 `turn_detection: null`，松键时执行 `commit` + `response.create` |
| 前台接待角色定义 | `agentConfigs/chatSupervisor/index.ts:chatAgent` | 规定职责白名单、过渡填充语示例与单一委派工具 |
| 后台督导委派工具 | `agentConfigs/chatSupervisor/supervisorAgent.ts:getNextResponseFromSupervisor` | 过滤组装消息历史并请求后台 `gpt-4.1` |
| 后台串行工具循环 | `agentConfigs/chatSupervisor/supervisorAgent.ts:handleToolCalls`、`fetchResponsesMessage` | 非流式串行消费后台工具调用直至收敛 |
| Responses API 代理 | `api/responses/route.ts:POST` | 固定以 `stream: false` 转发请求 |
| 工具调度与结果回传 | SDK `realtimeSession.mjs:RealtimeSession.#handleFunctionToolCall`；`openaiRealtimeBase.mjs:OpenAIRealtimeBase.sendFunctionCallOutput` | 本地执行完毕后固定发送 `function_call_output` + `response.create` |
| 人工审批钩子 | SDK `realtimeSession.mjs:RealtimeSession.#handleFunctionToolCall`（`needsApproval`） | SDK 支持拦截待批工具，本仓库示例未启用 |
| 角色交接执行 | SDK `realtimeSession.mjs:RealtimeSession.#handleHandoff` | `session.update` → 回传切换结果 → `response.create` |
| 客户端打断（WebRTC） | SDK `openaiRealtimeWebRtc.mjs:OpenAIRealtimeWebRTC.interrupt` | 发送 `response.cancel` + `output_audio_buffer.clear`，不发送客户端 `truncate` |
| 客户端打断（WebSocket） | SDK `openaiRealtimeWebsocket.mjs:OpenAIRealtimeWebSocket.interrupt`、`_interrupt` | 按本地估算 `audio_end_ms` 发送 `truncate`；本仓库未使用该传输层 |
| 输出内容安全护栏 | `agentConfigs/guardrails.ts:createModerationGuardrail`；SDK `realtimeSession.mjs:RealtimeSession.#runOutputGuardrails` | 输出转写每累积 100 字符触发一次异步分类 |
| 护栏纠正消息识别 | `hooks/useHandleSessionHistory.ts:sketchilyDetectGuardrailMessage` | 前端通过正则匹配 `Failure Details:` 渲染护栏提示条目 |
| 窄带编解码模拟 | `lib/codecUtils.ts:applyCodecPreferences` | 强制切换 Opus 48 kHz 或 PCMU / PCMA 8 kHz 以模拟电话信道 |

## 对各机制的回答

- [判停](../../03-mechanisms/turn-detection.md)：默认完全托管给服务端 `server_vad`（`threshold=0.9`、`prefix_padding_ms=300`、`silence_duration_ms=500`、`create_response=true`，见 `App.tsx:updateSession`），未启用语义判停；切换至按键说话（PTT）模式时将 `turn_detection` 置为 `null`，按下时清空输入缓冲，松开时显式发送 `input_audio_buffer.commit` 与 `response.create`（`App.tsx:handleTalkButtonUp`）。
- [打断与截断](../../03-mechanisms/interruption.md)：自然语音打断由服务端 VAD 直接处理；UI 按键按下或手动发送文本时调用客户端 `interrupt()`，在 WebRTC 传输层下发送 `response.cancel` 与 `output_audio_buffer.clear`（SDK `openaiRealtimeWebRtc.mjs:OpenAIRealtimeWebRTC.interrupt`），由服务端结合 WebRTC 媒体接收进度维护截断状态；客户端收到 `conversation.item.truncated` 后调用 `conversation.item.retrieve` 刷新本地历史镜像。后台委派请求进行中若发生用户打断，在途 `fetch('/api/responses')` 不会被 `AbortController` 取消，返回后仍会回传并触发 `response.create`，存在播报过期答案的竞态风险（推断）。
- [首音优化](../../03-mechanisms/first-audio.md)：完全依赖系统提示词引导前台模型在发起委派调用前先生成一句过渡填充语（`chatSupervisor/index.ts`），该填充语作为普通 assistant 消息永久写入对话历史；代码层无本地固定提示音兜底，若模型未生成填充语则用户在后台推理期间处于静音等待。由于后台采用非流式请求（含工具调用时至少两次串行往返）且结果需经前台二次语音生成，`README.md` 标称填充语结束至实质回答出声约需 2 s。
- [工具回合](../../03-mechanisms/tool-calls.md)：工具函数运行于浏览器端，SDK 在 `response.output_item.done` 时立即执行，完成后无条件发送 `function_call_output` 与 `response.create`（SDK `realtimeSession.mjs:RealtimeSession.#handleFunctionToolCall`）；该版原型不包含后台异步工具、中间进度播报或抑制二次生成的控制开关。退货、变更订单等写操作的前置权限校验完全交由模型按提示词判断，业务代码中未设确定性状态校验。
- [会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)：权威会话状态保存在 OpenAI 服务端 `conversation` 中，客户端 SDK 仅依据服务端事件被动维护本地 `history` 镜像供界面展示及后台委派读取；每次委派均向后台重发剔除 `function_call` / `output` 后的全量消息文本。无断线自动重连机制；角色交接保留服务端上下文，但在顶部 UI 下拉框手动切换场景集将直接断开重建连接并丢失全部历史（`App.tsx:handleSelectedAgentChange`）。
- [音频前处理](../../03-mechanisms/audio-preprocessing.md)：通过浏览器 `getUserMedia({ audio: true })` 获取麦克风输入，回声消除与降噪完全依赖浏览器内置 WebRTC 音频引擎（SDK `openaiRealtimeWebRtc.mjs`），未配置服务端 `input_audio_noise_reduction`；提供编解码器协商工具（`lib/codecUtils.ts:applyCodecPreferences`）用于在浏览器侧切换 PCMU / PCMA 8 kHz 窄带编码以测试电话音质下的识别表现。
- [评测](../../03-mechanisms/evaluation.md)：不涉及。仓库未包含自动化单元测试、评测数据集或延迟埋点脚本，`package.json` 仅定义 `dev` / `build` / `start` / `lint`，问题排查依赖前端事件日志面板与会话录音导出（`hooks/useAudioDownload.ts`）。

## 取舍与局限

- **Chat-Supervisor 提升了复杂推理准确率，但拉长了实质响应链路**：结果回注路径固定为“非流式后台推理 → `function_call_output` → `response.create` → 前台二次生成语音”，既增加了串行网络往返，又引入了前台重生成对数字、专有名词或引用格式的改写风险；同时前后台记忆视图不对称（后台丢失历史工具调用细节，前台仅见单次汇总字符串）。其工程参考价值主要在于“单一委派入口 + 提示词白名单收敛前台动作空间”以及“显式传参对冲异步输入转写竞态”两项模式。
- **Handoff 角色切换存在提示词漂移与缓存未知数**：每次交接均触发一次工具往返与全量 `session.update`（全量替换 `instructions` 对服务端前缀缓存命中率的影响未经官方文档说明，待确认）。此外，仓库迁移至 Agents SDK 后遗留了多处提示词与代码不同步的问题：例如 `returns.ts` 提示词仍引用旧版带参转移字段 `conversation_context` / `rationale_for_transfer`，`authentication.ts` 仍指示调用 `transferAgents`，而 SDK 实际生成的工具名为无参数的 `transfer_to_<name>`，体现出缺少回归测试约束的示例漂移。
- **输出护栏属于事后截断纠偏**：输出护栏基于输出音频转写文本，每累积 100 字符请求一次 `gpt-4o-mini` 审核（SDK `guardrail.mjs` 默认 `debounceTextLength=100`）；受字符累积窗口与额外分类往返延迟影响，命中违规时大部分问题语音往往已送达终端播放。违规触发 `interrupt()` 后通过注入一条 `role="user"` 的纠正指令驱动模型改口，该伪造用户消息将永久留存于服务端上下文中，且分类请求异常时默认放行（`agentConfigs/guardrails.ts`）。
- **同步工具期间无法兑现超时安抚指令**：例如 `returns` 角色提示词要求“等待不得沉默超过 10 秒”，但在同步 `function_call` 阻塞期间实时模型不会自发产出中间语音，客户端亦未设置定时器播报等待提示（推断）。

## 2026 Q4 后续演进：生产级 OpenAI Agents SDK 与 Realtime GA

以下进展依据 OpenAI Agents SDK（Python `openai-agents` 与 TypeScript `@openai/agents`）及 OpenAI Realtime API 正式版（GA）官方文档（截至 2026-12）核实，说明本原型仓库后续在官方生产栈中的演进位置：

- **原型职能收归正式版双语言 SDK**：本仓库锁定的 `@openai/agents-realtime@0.0.5` 属于预览期参考实现；生产级实时多智能体编排已统一收敛至正式版 **OpenAI Agents SDK**（Python 端 `agents.realtime` 模块与 TypeScript 端 `@openai/agents`），提供正式维护的 `RealtimeAgent`、`RealtimeRunner` 与 `RealtimeSession`，默认对接 GA 模型 `gpt-realtime` / `gpt-realtime-2.1`。
- **Realtime GA 协议层消除多项原型期限制**：
  - **统一 WebRTC 握手与原生 SIP 接入**：WebRTC 建连收敛为 `POST /v1/realtime/calls` 单步 SDP 交换，并原生支持 **SIP** 语音干线终结，使服务端可直接接听或转接（`REFER`）运营商电话呼叫而无需外挂媒体网关转码。
  - **原生 Remote MCP Server 支持**：会话配置支持直接声明远程 MCP 服务器地址，由 OpenAI 服务端就近完成工具发现与调用执行，消除浏览器或业务后端中转工具调用的额外往返。
  - **确定性的静默工具收口与带外响应**：GA 协议将 `output_modalities` 规范为单元素数组（`["audio"]` 或 `["text"]`）；回传 `function_call_output` 后若不发送 `response.create`，服务端即确定性静默闭合该工具调用而不强行开口；同时支持 `response.create(conversation="none")` 发起不写入主对话历史的带外（out-of-band）评估或后台旁路生成。
- **架构定位边界保持不变**：即便升级至正式版 Agents SDK，其 `RealtimeSession` 仍专用于单一 OpenAI Realtime 上游，不涵盖级联 STT/LLM/TTS 管线，亦未内置类似 `livekit-agents` 或 `qwen-audio-agent` 的跨多出声源（本地合成提示音、长耗时后台异步任务回帖与主对话流）客户端播放回执仲裁层。

## 相关

- 机制页：[判停](../../03-mechanisms/turn-detection.md)、[打断与截断](../../03-mechanisms/interruption.md)、[首音优化](../../03-mechanisms/first-audio.md)、[工具回合](../../03-mechanisms/tool-calls.md)、[会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)、[音频前处理](../../03-mechanisms/audio-preprocessing.md)、[评测](../../03-mechanisms/evaluation.md)
- 项目页：[pipecat](pipecat.md)（`OpenAILiveLLMService` 提供双通道前台委派实现）、[pipecat-flows](pipecat-flows.md)、[qwen-audio-agent](qwen-audio-agent.md)、[livekit-agents](livekit-agents.md)
- 对比页：[framework-matrix](../../05-comparison/framework-matrix.md)、[decision-guide](../../05-comparison/decision-guide.md)
