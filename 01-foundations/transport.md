# 传输：WebRTC、WebSocket、Opus 与电话网接入

> 状态：草稿
> 最后更新：2026-12-19

本文界定实时音频流在终端设备、应用网关与上游模型服务之间的传输机制，涵盖 WebSocket 与 WebRTC 的协议特性差异、信令与电话网（SIP）接入拓扑、Opus 编码封装策略、下行发送限速以及 MCU 级硬件的端侧约束。

---

## 1. 传输协议与媒体栈对比

### 1.1 WebSocket 与 WebRTC 的底层差异

| 维度 | WebSocket | WebRTC |
|---|---|---|
| 传输层协议 | TCP（生产环境通常运行于 TLS 之上） | UDP 之上的 RTP / RTCP（SRTP 加密） |
| 丢包与乱序语义 | 传输层保证按序可靠交付，无应用层丢包 | 允许丢包与乱序到达，由媒体栈负责恢复 |
| 弱网退化形态 | **队头阻塞（Head-of-Line Blocking）**：重传期间音频中断，恢复后历史积压帧突发到达 | 单帧缺失或到达间隔抖动，由自适应抖动缓冲与丢包隐藏（PLC）平滑吸收 |
| 接收端抖动缓冲 | 协议不含缓冲策略，需应用层自行实现环形缓冲与水位控制 | 标准 `libwebrtc` 内置 NetEQ 自适应抖动缓冲与加减速重采样 |
| 时钟与 RTT 测量 | 需在应用层二进制帧头自定义采样计数与心跳测量 | RTP 时间戳配合 RTCP Sender Report（NTP ↔ RTP 映射）原生计算 RTT |
| 建连与信令开销 | 单条 HTTP Upgrade 长连接即可同时承载 JSON 控制帧与二进制音频帧 | 需通过外部信令交换 SDP，公网穿透依赖 ICE / STUN / TURN（主流无状态信令采用 WHIP，见 §1.2） |
| 服务端集成成本 | 低，标准异步 I/O 库即可直接终结 | 较高，生产环境通常依托 SFU（如 LiveKit、Daily）或原生 C++/Rust 媒体栈 |

**媒体栈实现差异（`libwebrtc` vs `aiortc`）**：WebRTC 的弱网抗性并非来自 UDP 协议本身，而是来自 `libwebrtc` 媒体引擎的 NetEQ 抖动缓冲、NACK 重传与 Opus PLC。纯 Python 实现的 [`aiortc`](../04-projects/audio-processing/aiortc.md)（包括基于 `aiortc` 封装的原型工具如 `FastRTC` 与 Pipecat `SmallWebRTC`）在音频接收端仅维护固定容量的重排缓冲（`capacity=16, prefetch=4`），未实现音频 NACK 与解码器 PLC：一旦发生单包丢失，后续已到达帧会被阻塞，直至序号推进 16 包（20 ms 帧长下约 320 ms）后一次性突发交付（基于源码推断）。面向公网移动蜂窝环境的 WebRTC 部署需确保服务端同样具备完整的 RTP 恢复栈或接入成熟 SFU。

### 1.2 适用场景与接入拓扑

**WebRTC 适用场景**：

- **浏览器与移动端原生 App 公网直连**：客户端内置完整的 `libwebrtc` 媒体栈，在采集侧原生提供硬件或操作系统级回声消除（AEC）、自动增益（AGC）与下行 NetEQ 缓冲。
- **基于 SFU 房间模型的实时系统**：网关以房间参与者身份订阅用户音轨并发布机器人音轨（如 [livekit-agents](../04-projects/frameworks/livekit-agents.md)、Daily transport）。
- **WHIP（IETF RFC 9725）无状态信令直连**：2026 年主流语音网关与云端实时 API（如 OpenAI Realtime `POST /v1/realtime/calls`）普遍采用基于 HTTP `POST` 的单次 SDP Offer/Answer 交换（同时建立双向音频轨与 JSON 事件 `RTCDataChannel`），省去了独立维护状态化 WebSocket 信令通道的开销。

**WebSocket 适用场景**：

- **资源受限的自有硬件接入**：在 ESP32 等 MCU 上无需移植完整的 ICE / DTLS / SRTP 协议栈，仅用单条连接即可承载 JSON 控制帧与二进制 Opus 帧（如 [xiaozhi-esp32](../04-projects/devices/xiaozhi-esp32.md)）。
- **服务端到模型服务（Server-to-Server）**：机房或云内网环境下 TCP 丢包率极低，主流流式 ASR、流式 TTS 与云端 S2S 接口均以 WebSocket 作为标准服务端接入方式。

在 WebSocket 上构建双向语音协议时，应用层必须显式补齐 RTP 在底层提供的四项元数据：

| 需补齐的协议字段 | 工程用途 |
|---|---|
| 单调递增帧序号（`seq`） | 在发生断线重连与环形缓冲补发时检测缺口范围并执行幂等去重 |
| 采样计数时间戳（`ts_samples`） | 度量上行传输抖动、对齐按键或唤醒边界、判定静音区间长度 |
| 回合标识（`turn_id`） | 打断冲刷后在网关与设备端双向隔离迟到的旧回合音频帧与异步结果 |
| 端侧播放进度回执（`playback.*`） | 服务端无法感知设备端音频缓冲区的实际消耗进度，打断后的上下文精确截断依赖客户端上报已播放时长 |

此外，部分物联网设备采用 **MQTT 控制信令 + UDP 裸音频流** 的混合传输（例如 `xiaozhi-esp32` 的 MQTT+UDP 模式：采用 16 字节包头携带 `ssrc`、`timestamp` 与 `sequence`，并复用该 16 字节头作为 AES-128-CTR 加密的 nonce；接收端仅丢弃 `seq <= last` 的乱序旧包，不执行重传）。

**电话网（PSTN / SIP）接入的两类路径**：

1. **语音网关终结转 WebSocket**：由 Twilio、Telnyx、Plivo 或 FreeSWITCH 终结 SIP 呼叫，按 8 kHz `G.711 μ-law / A-law` 通过 WebSocket 与 Agent 运行时交互（如 Pipecat 的各类电话 `Serializer`）。窄带 8 kHz 采样率会损失高频辅音信息，对 ASR 与音频语义判停模型的识别率有一定影响。
2. **原生 SIP 直连云端或 SFU**：OpenAI Realtime GA 与 LiveKit SIP 支持直接终结企业级 SIP Trunk（支持呼叫转移 `REFER` 及多轮自动语音信箱/应答机检测 AMD），将协议转换与抖动缓冲下沉至基础设施层。

### 1.3 Opus 编解码参数策略

| 参数项 | WebRTC 标准链路 | 自定义 WebSocket / UDP 链路 |
|---|---|---|
| 参数协商 | SDP 固定协商为 `opus/48000/2`，通过 `fmtp` 控制 `useinbandfec` 与 `usedtx` | 握手帧自定义协商（如上行 `16 kHz / 1 ch / 20 ms 或 60 ms`，下行 `16 kHz` 或 `24 kHz`） |
| 帧封装 | 每个 RTP 包承载一帧 Opus 载荷 | 单个二进制消息承载一帧裸 Opus（或附加固定长度帧头 / Ogg 页封装，如 Moshi 采用 24 kHz Ogg Opus） |
| 内部采样率 | 线上传输按 48 kHz 时钟计，端侧解码可直接按目标采样率输出 | 直接按 16 kHz 或 24 kHz 单声道初始化编解码器，避免 48 kHz 立体声转换开销（见 [audio-basics](audio-basics.md)） |
| 带内前向纠错（FEC） | 建议开启，用于抵抗 UDP 随机丢包 | **应当关闭**：TCP 无丢包，开启 FEC 仅增加无效码率 |
| 非连续传输（DTX） | 静音期降码率省带宽 | **谨慎开启**：DTX 会造成服务端接收时间轴不连续，需依据帧头时间戳决定是否补齐静音，否则易与服务端 VAD 冲突 |
| 丢包隐藏（PLC） | 由 `libwebrtc` NetEQ 自动调度 | 仅在断线重连发现序号缺口或 UDP 跳号时按需调用解码器 PLC，且连续补偿上限通常不超过数帧 |

### 1.4 网络抖动与突发处理

在 TCP / WebSocket 链路上，弱网重传恢复后会出现短时高吞吐的**突发到达（Burst）**。网关在重传阻塞期间**不应向上游流式 ASR 或 S2S 服务主动填补合成静音帧**——一旦注入长段静音，上游服务端 VAD 会将其误判为用户停顿并提前切段提交。

### 1.5 下行发送限速（Pacing）

服务端 TTS 或 S2S 模型的音频生成速度通常远快于实时播放速度（可达实时的 5–10 倍）。若服务端不加限速地将整句音频一次性推入连接，打断发生时大量尚未播放的音频已滞留在网络套接口与设备端缓冲区中，且服务端将无法估算播放进度。因此成熟实现均在服务端实施**接近 1× 实时的下行限速，仅维持浅预缓冲（Lead Window）**：

| 系统实现 | 下行步进与超前量配置 |
|---|---|
| Pipecat WebSocket 输出 | 按 40 ms 分块以 1× 实时速率下发，客户端缓冲约维持单块余量 |
| LiveKit `room_io` | `AudioSource` 发送队列上限约 200 ms |
| Unmute | 维持约 320 ms 的发送超前窗口 |
| `xiaozhi-esp32-server` | 首 5 包（`5 × 60 ms = 300 ms`）连续下发填充端侧初始缓冲，随后严格按 60 ms/包限速；固件解码队列上限为 20 包（1.2 s），溢出直接丢弃 |
| Pipecat MoQ（深缓冲对照） | `audio_out_max_buffer_ms=25000`，允许大幅超前推送，因此强依赖独立的客户端 `flush` 控制原语 |

下行限速的代价是抗抖动余量较浅，当 TCP 往返抖动超过客户端预缓冲窗口时会产生播放欠载（Underrun）；工程上通常将下行超前量设定在 `200–300 ms`，并在客户端播放器进入首帧输出前预留 `200–250 ms` 的起播缓冲（Preroll）。

### 1.6 MCU 端侧资源约束（以 ESP32 系列为例）

参照 [`xiaozhi-esp32`](../04-projects/devices/xiaozhi-esp32.md) 在乐鑫芯片上的实现边界：

- **算力与帧长权衡**：为降低 MCU 编码负载，固件采用 `complexity=0` 与 `60 ms` Opus 帧长（相较于 20 ms 帧减少三分之二的包头与调度开销，但引入额外的组帧延迟与更粗的判停时间粒度）。
- **片外内存（PSRAM）约束**：完整声学前端（ESP-SR AFE，含硬件回采 AEC 与唤醒词）仅在配备 PSRAM 的 ESP32-S3 / ESP32-P4 等型号上默认启用；无 PSRAM 的 ESP32-C3 / C5 / C6 采用精简音频通路，上行直接发送原始 PCM 且不支持本地 AEC。
- **回声消除的物理位置限制**：AEC 必须获取扬声器实时播放参考信号并与麦克风信号保持亚毫秒级时钟同步，只能在端侧硬件或宿主操作系统内完成。网络服务端因存在可变传输抖动，无法可靠执行线性回声抵消；无端侧 AEC 的硬件无法稳定运行开放麦"边播边听"模式，应采用按键半双工模式。

---

## 2. 传输层特性对上层状态机的影响

| 架构决策点 | 关联的传输层约束 | 延伸阅读 |
|---|---|---|
| 客户端协议帧结构设计 | 需携带 `turn_id`、单调序号、采样时间戳，并定义明确的回合终态 | [回合模型](../02-architectures/turn-model.md) |
| 打断时的双向队列冲刷 | 服务端待发限速队列与客户端播放缓冲必须协同清空，并通过代际号拦截在途旧包 | [话筒归属](../02-architectures/floor-control.md)、[打断与截断](../03-mechanisms/interruption.md) |
| 对话历史按已播进度截断 | WebRTC 下服务端可按已发帧粗略估算；WebSocket + 端侧缓冲下必须依赖客户端播放回执 | [打断与截断](../03-mechanisms/interruption.md) |
| 断线续接与缺口补偿 | 依靠上下行序号识别断连期间丢失的音频帧并执行有限窗口重传 | [会话恢复](../03-mechanisms/session-recovery.md) |
| 开放麦全双工可行性边界 | 取决于客户端是否具备可用 AEC（浏览器 `libwebrtc`、系统级 AEC 或硬件回采 AFE） | [音频前处理](../03-mechanisms/audio-preprocessing.md)、[全双工](../02-architectures/full-duplex.md) |

---

## 3. 常见工程误区

- **误将 `aiortc` 等同于完整 `libwebrtc` 弱网栈**：在公网弱网环境直接使用无 NACK、无 PLC 的轻量 WebRTC 库，丢包时会产生数百毫秒的阻塞与突发卡顿。
- **在 TCP / WebSocket 连接上启用 Opus FEC**：徒增带宽占用而无纠错收益。
- **上行同时开启 Opus DTX 与服务端静音计时判停**：时间轴空洞会导致服务端 VAD 计时失准。
- **在网络阻塞期间向上游补发静音帧**：会误触发上游服务端 VAD 切段。
- **不限速下发整段合成音频**：导致打断响应延迟长达数秒，且无法定位用户实际听到的截断位置。
- **控制指令（如 `abort`、`tts stop`）缺少回合与句子标识**：高并发打断或弱网重排时，迟到的控制帧会误杀新启动的回合。

---

## 4. 相关页面

- 同层基础：[audio-basics](audio-basics.md)、[latency-budget](latency-budget.md)、[vad](vad.md)
- 架构模式：[回合模型](../02-architectures/turn-model.md)、[话筒归属](../02-architectures/floor-control.md)、[全双工](../02-architectures/full-duplex.md)、[S2S](../02-architectures/s2s.md)
- 核心机制：[打断与截断](../03-mechanisms/interruption.md)、[会话恢复](../03-mechanisms/session-recovery.md)、[音频前处理](../03-mechanisms/audio-preprocessing.md)
