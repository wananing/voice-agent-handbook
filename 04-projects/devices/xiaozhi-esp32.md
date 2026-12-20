# xiaozhi-esp32

> 仓库：https://github.com/78/xiaozhi-esp32
> 许可：MIT（见仓库 LICENSE 文件）
> 分析基于：commit `8ce50d2`（2026-09-26）；文末附 2026 Q4（v2.4–v2.6）固件演进核实
> 状态：草稿
> 最后更新：2026-12-19

## 定位

`xiaozhi-esp32`（小智）是运行于乐鑫 ESP32 系列微控制器（MCU）上的开源**端侧语音交互固件**，负责麦克风音频采集、本地唤醒词检测、（可选）端侧声学回声消除（AEC）、Opus 音频编解码、网络传输、屏幕字幕/表情与灯效驱动，并将板载外设控制能力以标准 MCP Server 形式暴露给云端调用。语音识别（ASR）、语义判停、大模型推理与语音合成（TTS）均不在设备端运行，统一交由远端服务（官方托管云或开源服务端如 [xiaozhi-esp32-server](xiaozhi-esp32-server.md)）执行。

目标场景为低BOM成本消费级 AI 语音硬件（陪伴玩具、桌面语音终端、创客开发板）。仓库 `main/boards/` 按硬件厂商维护了大规模现成板级支持包（BSP），覆盖 ESP32、ESP32-S3、ESP32-C3/C5/C6 及 ESP32-P4 等芯片平台。

与桌面/移动端语音客户端的核心架构差异：

- **典型的“轻终端 + 重服务端（thin-client / thick-server）”分工**：适配百 KB 级 SRAM 与数 MB PSRAM 的 MCU 算力边界，端侧仅保留确定性的声学前端流水线与交互状态机。
- **公开轻量的双模线上协议**：支持“WebSocket JSON 控制帧 + 二进制 Opus 音频帧”与“MQTT 控制通道 + AES-CTR 加密 UDP 音频通道”两套传输规范，围绕该协议已形成多套独立开源服务端与桥接网关生态。
- **设备侧反转充当 MCP Server**：由云端会话作为 MCP Client 经同一长连接枚举并调用端侧工具（调节音量、屏幕亮度、摄像头抓拍、GPIO 控制等）。

## 整体架构

```
麦克风 ─► AudioCodec ─► AudioInputTask ─► AudioEngine（编译期按芯片选型二选一）
                                          ├─ AfeAudioEngine（S3 / P4 / S31 + PSRAM）：ESP-SR AFE = AEC + VADNet + WakeNet
                                          └─ LiteAudioEngine（ESP32 / C3 / C5 / C6）：原始 PCM 直通 + 独立轻量 WakeNet
                                                  │ 16 kHz mono PCM
                                                  ▼
                                   encode 队列 ─► OpusCodecTask（编码 16 kHz / 60 ms）─► send 队列（上限 ≤ 2.4 s）
                                                                                          │
                                                       Application（主事件循环 + 设备状态机）◄─┘
                                                                │ Protocol（WebSocket 或 MQTT + UDP）
                                                                ▼
                                                             远端服务端
                                                                │ 下行 Opus 音频包（默认 24 kHz / 60 ms）
                                                                ▼
          仅在 Speaking 态准入 ─► decode 队列（≤ 1.2 s，满则丢弃）─► OpusCodecTask 解码 ─► playback 队列（2 帧）─► 扬声器
```

- **FreeRTOS 多任务并发模型**：`AudioService` 独立划分音频采集输入、音频播放输出与 Opus 编解码三个高优先级任务（见 `main/audio/audio_service.h:28-37` 架构注释）；`Application::Run` 承载主事件循环，网络回调与外设中断均通过 `Schedule()` 将状态变迁闭包投递至主循环串行执行。
- **设备核心状态机**：定义于 `main/device_state_machine.cc`，主交互状态包含 `Idle`、`Connecting`、`Listening`、`Speaking`、`Notifying`（另含配网、激活与 OTA 升级态）。状态转移表显式允许 `Idle → Speaking` 直接跃迁（`device_state_machine.cc:71-79`），从而支撑按键说话（manual）模式下“松键即回 `Idle`、待服务端首包到达再切入 `Speaking`”的异步回合时序。
- **按需建立音频通道**：WebSocket 模式下音频连接仅在触发收音时按需发起握手（`websocket_protocol.cc:20-21`），连接级 `session_id` 由服务端 `hello` 响应下发。

## 关键代码路径

| 功能 | 入口 | 说明 |
|---|---|---|
| 主事件循环与状态迁移 | `main/application.cc:Application::Run` / `HandleStateChangedEvent` | 随状态切换启停语音采集、唤醒词引擎并重置 Opus 解码器 |
| 传输协议自动装配 | `main/application.cc:InitializeProtocol` | 依据 OTA 下发配置优先选用 `mqtt`，次选 `websocket`，均未配置时默认回退 MQTT（`:538-545`） |
| 协议层抽象基类 | `main/protocols/protocol.h:Protocol`、`protocol.cc` | 封装 `SendStartListening` / `SendStopListening` / `SendWakeWordDetected` / `SendAbortSpeaking` / `SendMcpMessage`；连续 120 s 无下行包判定会话超时 |
| WebSocket 协议实现 | `main/protocols/websocket_protocol.cc:WebsocketProtocol` | HTTP 鉴权头注入、`hello` 握手与二进制音频帧 v1 / v2 / v3 封装 |
| MQTT + UDP 协议实现 | `main/protocols/mqtt_protocol.cc:MqttProtocol` | MQTT 承载 JSON 控制信令，UDP 承载 AES-128-CTR 加密 Opus 包 |
| 下行 JSON 指令分发 | `main/application.cc:InitializeProtocol` 内的 `OnIncomingJson` 回调 | 分发 `tts` / `stt` / `llm` / `mcp` / `system` / `alert` / `custom` / `notify` 事件 |
| 下行音频状态门控 | `main/application.cc` 内的 `OnIncomingAudio` 回调 | 严格限制仅在 `Speaking` 态将下行包压入解码队列 |
| 按住说话（PTT）事件 | `Application::HandleStartListeningEvent` / `HandleStopListeningEvent` | 按下：`Idle → Listening(manual)` 或 `Speaking → abort + Listening(manual)`；松开：发送 `listen stop` 并立即切回 `Idle` |
| 单击切换交互事件 | `Application::HandleToggleChatEvent` | `Idle` 态进入默认收音模式；`Speaking` 态仅发 `abort`；`Listening` 态主动关闭音频通道 |
| 本地唤醒词触发链路 | `Application::HandleWakeWordDetectedEvent` / `ContinueWakeWordInvoke` | 支持先行编码上传唤醒前 2 s 环形缓冲音频，再发送 `listen detect` |
| 端侧音频管线与代际 | `main/audio/audio_service.cc:AudioService` | 托管收发队列、Opus 编解码、本地 `playback_generation_` 代际计数与 `ResetDecoder` |
| ESP-SR AFE 声学前端 | `main/audio/engines/afe_audio_engine.cc` | 配置端侧 AEC、VADNet 与 WakeNet 运行参数（`:143-179`） |
| 板载设备 MCP 服务 | `main/mcp_server.cc:McpServer` | 注册 `self.get_device_status`、`self.audio_speaker.set_volume`、`self.screen.*`、`self.camera.take_photo` 等 JSON-RPC 工具 |
| 官方通信协议规范 | `docs/websocket_zh.md`、`docs/mqtt-udp_zh.md`、`docs/mcp-protocol_zh.md` | 仓库附带的线上协议参考文档 |

## 设备到服务端的通信协议

### 传输承载与握手流程

| 维度 | WebSocket 模式 | MQTT + UDP 模式 |
|---|---|---|
| 控制信令承载 | WebSocket 文本帧（JSON） | MQTT 主题消息（JSON） |
| 媒体流承载 | WebSocket 二进制帧 | 原生 UDP 数据报（AES-128-CTR 加密） |
| 设备鉴权与标识 | HTTP 握手头携带 `Authorization`、`Protocol-Version`、`Device-Id`（网卡 MAC）、`Client-Id`（UUID）（`websocket_protocol.cc:102-106`） | MQTT 凭据鉴权；UDP 目标地址与会话密钥/初始向量由服务端 `hello` 动态下发（`docs/mqtt-udp_zh.md`） |
| 会话握手时限 | 设备发送 `hello` 后 10 s 内未收到服务端 `hello` 响应即判定建连失败（`websocket_protocol.cc:183-190`） | 设备经 MQTT 发送 `hello`（`transport: "udp"`），服务端返回 UDP 端点与加密参数 |
| 会话终止方式 | 主动断开 WebSocket 连接 | 发送 JSON `goodbye` 消息 |

设备上行 `hello` 报文示例（`websocket_protocol.cc:199-223`）：

```json
{
  "type": "hello",
  "version": 1,
  "features": {"mcp": true, "aec": true},
  "transport": "websocket",
  "audio_params": {"format": "opus", "sample_rate": 16000, "channels": 1, "frame_duration": 60}
}
```

其中 `features.aec` 仅在固件编译期启用了“服务端 AEC”选项时才对外声明；服务端 `hello` 响应返回连接级 `session_id` 与下行音频参数（固件默认按 `24 kHz / 60 ms` 初始化解码器，`protocol.h:79-80`）。

### 二进制音频帧封装版本

| 帧版本 | 报文结构 | 设计用途 |
|---|---|---|
| v1（默认） | 无包头裸 Opus 帧 | 标准 WebSocket 极简封装 |
| v2 | 16 字节定长头：`version(2) + type(2) + reserved(4) + timestamp(4) + payload_size(4)` + Opus 载荷 | 携带播放参考时间戳供服务端执行远端回声对齐（`protocol.h:19-26`） |
| v3 | 4 字节紧凑头：`type(1) + reserved(1) + payload_size(2)` + Opus 载荷 | 多类型二进制流复用紧凑头（`protocol.h:28-33`） |
| UDP 帧 | 16 字节头：`type(1) + flags(1) + payload_len(2) + ssrc(4) + timestamp(4) + sequence(4)` + 密文载荷（该 16 字节包头兼作 AES-CTR 计数器块） | 接收端按单调递增 `sequence` 过滤乱序与重放包（丢弃 `seq <= last_seq`，见 `mqtt_protocol.cc:300-363`） |

### JSON 控制信令集

| 方向 | 消息结构 | 语义说明 |
|---|---|---|
| 设备 → 服务端 | `{"type":"listen","state":"start","mode":"auto\|manual\|realtime"}` | 开启上行拾音，在每次请求中显式声明当前判停与双工模式（`protocol.cc:82-94`） |
| 设备 → 服务端 | `{"type":"listen","state":"stop"}` | 仅在 `manual` 按键说话模式松键时发送，通知服务端立即提交识别（`protocol.cc:96-100`） |
| 设备 → 服务端 | `{"type":"listen","state":"detect","text":"<唤醒词>"}` | 上报本地唤醒词命中事件，也可用于直接上送预设文本指令（`protocol.cc:75-80`） |
| 设备 → 服务端 | `{"type":"abort","reason":"wake_word_detected"}` | 请求服务端中止当前 TTS 下发；`reason` 字段仅定义唤醒词触发或缺省两种取值（`protocol.cc:66-73`） |
| 双向传输 | `{"type":"mcp","payload":{JSON-RPC 2.0}}` | 端云复用同一信令通道承载标准 MCP 工具发现与调用 |
| 服务端 → 设备 | `{"type":"stt","text":"..."}` | 下发用户语音转写文本供端侧屏幕渲染 |
| 服务端 → 设备 | `{"type":"llm","emotion":"happy","text":"😀"}` | 驱动端侧屏幕切换表情动画 |
| 服务端 → 设备 | `{"type":"tts","state":"start"}` / `"sentence_start","text"` / `"stop"` | 驱动设备切入 `Speaking` 态、刷新当前播报字幕及通知整轮播报结束（`application.cc:619-654`） |
| 服务端 → 设备 | `system`（如远程重启）、`alert`、`custom`、`notify`（下发 `audio_url` 由设备自主 HTTP 拉流播放） | 扩展系统运维与异步通知指令（`application.cc:586-716`） |

所有 JSON 消息均携带连接级 `session_id`。

### 协议层的回合标识缺失与端侧防串音机制

线上协议**未定义回合级 `turn_id`、句子序号或请求确认回执（ACK）**，全程仅依靠连接级 `session_id`。固件在缺乏协议层回合隔离的条件下，依赖以下三道本地状态门控防止上一回合残余音频串入新回合：

1. **接收态严格门控**：网络层收到下行音频帧时，仅在设备当前处于 `Speaking` 状态时才允许压入解码队列，其余状态下直接静默丢弃（`application.cc:554-558`）。
2. **状态跃迁清空解码器**：`HandleStateChangedEvent` 在切入 `Speaking` 态时立即调用 `ResetDecoder()`（`application.cc:1054`）；切入 `Listening` 态启动语音采集（`StartListeningAudio → EnableVoiceProcessing(true)`）时亦会触发 `ResetDecoder()` 清空残留缓冲（`application.cc:1030-1045`、`audio_service.cc:709-716`）。
3. **进程内播放代际计数**：`AudioService` 内部维护不上线的单调计数器 `playback_generation_`，每次 `ResetDecoder` 时自增，使阻塞在队列等待空位的旧世代解码帧在唤醒后立即失效丢弃（`audio_service.cc:182, 609-626`）。

## 端侧声学与编解码参数

| 链路环节 | 具体实现与参数配置 | 编译期默认状态 | 代码依据 |
|---|---|---|---|
| 上行 Opus 编码 | 16 kHz 单声道，60 ms 帧长，`complexity=0`，VBR，**启用 DTX（静音不发包）**，关闭 FEC，`application=AUDIO` | 固定启用 | `audio_service.h:40, 66-80` |
| 下行 Opus 解码 | 按服务端 `hello` 下发采样率初始化；若与板载功放采样率不一致则执行软件重采样并打印性能告警 | 默认 24 kHz / 60 ms | `application.cc:560-567` |
| 多级队列深度 | 解码队列上限 20 包（≤ 1.2 s，满则网络入口直接丢包）；上行发送队列 ≤ 2.4 s；扬声器 DMA 前置播放队列 2 帧 | 固定配置 | `audio_service.h:41-44`、`audio_service.cc:609-626` |
| 回声消除（AEC）模式 | 编译期三选一：关闭 / 设备端硬件参考 AEC / 服务端时间戳近似 AEC | **默认关闭**（`kAecOff`） | `application.cc:26-34` |
| 设备端 AEC | 基于乐鑫 ESP-SR AFE（`AEC_MODE_FD_LOW_COST` + `AEC_NLP_LEVEL_VERYAGGR`）；仅向具备硬件功放回采回路与腔体隔离的白名单板型开放 | 默认 `n` | `afe_audio_engine.cc:150-152`、`Kconfig.projbuild:961-973` |
| 服务端协同 AEC | 设备将最近播出的下行帧时间戳写入上行 v2 二进制包头供服务端对齐抵消；受端侧队列抖动制约，效果显著弱于硬件回采端侧 AEC | 默认 `n`（Kconfig 标注 `Unstable`） | `Kconfig.projbuild:975-980`、`audio_service.cc:358-367, 580-582` |
| 背景降噪（NS）与增益（AGC） | 固件未打包 NSNet 降噪权重，NS 与 AGC 均显式关闭 | 关闭 | `afe_audio_engine.cc:153, 178`、`main/audio/README.md:22-24` |
| 端侧本地 VAD | AFE 内置 `VADNet`（`VAD_MODE_0`，`vad_min_noise_ms=100`），**输出仅用于驱动板载状态指示灯**，不参与判停信令 | 仅 AFE 板型运行 | `afe_audio_engine.cc:154-160`、`application.cc:258-263` |
| 本地唤醒词引擎 | S3 / P4 / S31 + PSRAM 板型运行 AFE 内置 `WakeNet`（可选 `MultiNet` 离线命令词）；无 PSRAM 小芯片运行 `LiteAudioEngine` 独立 `WakeNet` | 按芯片选型装配 | `Kconfig.projbuild:881-910`、`main/audio/README.md:12-15` |
| 唤醒前导缓冲上传 | 借助 64 KB PSRAM 环形缓冲保留唤醒前最近 2 s 原始 PCM，唤醒命中后先行编码上送供云端做声纹核验或连读识别 | 默认 `y` | `Kconfig.projbuild:935-940`、`application.cc:978-984` |

在启用端侧 AFE 的硬件上，AEC 在待机唤醒检测与播报期间保持常驻运行，从而支持设备在全音量外放播报时仍能被本地唤醒词可靠打断（`main/audio/README.md:46-49`）。

## 三种拾音交互模式对比

| 维度 | `manual`（按住说话 PTT） | `auto`（半双工轮次对话） | `realtime`（持续上行全双工） |
|---|---|---|---|
| 启动触发方式 | 物理按键按下开始、松开提交 | 单击按键或唤醒词命中 | 单击按键或唤醒词命中 |
| 判停裁决方 | 设备端物理松键发送 `listen stop` | 远端服务端 VAD / 判停器 | 远端服务端 VAD / 判停器 |
| 播报期间麦克风状态 | 关闭上行 | 关闭上行（半双工防自激） | **保持开启并持续编码上行** |
| 默认启用条件 | 板级代码显式绑定长按 PTT 按键 | 未开启 AEC 时的默认对话模式 | 开启 AEC 时的默认对话模式（`application.cc:1188-1190`） |
| 收到 `tts stop` 后迁移目标 | 返回 `Idle` 待机态 | 自动切回 `Listening` 开启下一轮 | 自动切回 `Listening` 保持全双工 |

在 `auto` 模式下由 `Speaking` 转回 `Listening` 时，若本地解码/播放队列尚未排空，固件会等待扬声器彻底播完尾音后再开启麦克风拾音，防止网络传输提前送达 `tts stop` 信令导致外放尾音被麦克风自拾误识（`application.cc:1033-1043`）。

## 端侧打断路径的行为差异

| 打断触发路径 | 触发条件 | 端侧状态机动作与缓冲清理效果 |
|---|---|---|
| 按住说话（PTT）打断 | `Speaking` 态按下 PTT 键 | 调用 `AbortSpeaking()` 发送 `abort` → 立即同步切换至 `Listening(manual)` 并触发 `ResetDecoder()` 清空本地最多 1.2 s 待播缓冲，停播响应最干脆（`application.cc:873-876`） |
| 单击按键打断 | `Speaking` 态单击交互键 | **仅发送 `abort` 信令，不立即切换本地状态**（`HandleToggleChatEvent`，`application.cc:815-816`）；须等待服务端回传 `tts stop` 后才转入 `Listening(auto)`，且切入 `auto` 时还会等待本地播放队列自然排空（`application.cc:1033-1043`），导致已入队的最多约 1.2 s 音频在多数时序下仍会继续播完（静态代码推导，待实机复核） |
| 本地唤醒词打断 | `Speaking` 态命中本地唤醒词（需 AFE） | 发送 `abort(reason=wake_word_detected)`，清空上行待发队列并重新切入 `Listening` 态重置解码器（`application.cc:897-930`） |
| 自然语音插话打断 | `realtime` 全双工模式（依赖端侧 AEC） | 设备端不执行打断判定，仅持续上送抵消回声后的语音流；完全由服务端识别插话后下发 `tts stop` 终止播报 |

代码审计补充说明：`AbortSpeaking()` 内置位的成员变量 `aborted_` 在整个仓库中仅有两处写入（`application.cc:626, 1177`）而无任何读取分支，属于未生效遗留标志；实际停播完全由状态跃迁驱动。同时，设备端**不向服务端回传任何播放开始或已播时长回执**，服务端无法获知打断发生瞬间终端扬声器实际播到了哪一帧。

## 对各机制的回答

- [判停](../../03-mechanisms/turn-detection.md)：固件不执行对话判停。`manual` 模式由硬件按键松开确定性触发 `listen stop`；`auto` 与 `realtime` 模式通过 `listen start` 的 `mode` 字段交由服务端全权裁决，端侧 `VADNet` 仅驱动指示灯。
- [打断与截断](../../03-mechanisms/interruption.md)：PTT 按键、单击与唤醒词三类本地触发均上送 `abort` 信令，但仅发生即时状态切换的 PTT 与唤醒词路径会立即调用 `ResetDecoder` 丢弃本地缓冲，单击打断需等待服务端 `tts stop` 往返与本地队列排空；协议缺乏 `turn_id` 与终端播放进度回执，从协议根源上限制了服务端实现按实际已听内容精确截断上下文的能力。
- [首音优化](../../03-mechanisms/first-audio.md)：端侧采用浅播放队列（播放队列仅 2 帧、解码缓冲上限 1.2 s）与唤醒前 2 s 环形缓冲预上传；为迁就 MCU 算力与带宽，上行固定采用 60 ms Opus 大帧（较 WebRTC 常规 20 ms 分帧额外增加约 40 ms 封包积攒延迟）。
- [工具回合](../../03-mechanisms/tool-calls.md)：设备内置 `main/mcp_server.cc:McpServer`，通过双向 `mcp` 消息封装 JSON-RPC 2.0 协议响应服务端的 `tools/list` 与 `tools/call`，多步工具回合编排完全位于服务端。
- [会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)：不支持断线会话恢复。单次网络连接对应一个 `session_id`，网络闪断重连后重新执行 `hello` 握手分配全新会话，无序号补发或断点续传；连续 120 s 无下行数据即触发 `Protocol::IsTimeout` 断开。
- [音频前处理](../../03-mechanisms/audio-preprocessing.md)：默认关闭 AEC、NS 与 AGC；仅具备硬件回采电路的 S3 / P4 白名单开发板可在编译期开启 ESP-SR 端侧 AEC，低阶芯片走 `LiteAudioEngine` 直传原始 PCM。
- [评测](../../03-mechanisms/evaluation.md)：无自动化评测套件，仅提供编译宏 `USE_AUDIO_DEBUGGER` 将实时 PCM 经 UDP 镜像至宿主机抓包分析（`main/audio/audio_debugger.cc`）及配网态音频回环自检。

## 取舍与局限

- **极简协议牺牲了回合级确定性与精确截断能力**：省略 `turn_id`、错误帧、事件确认与播放回执降低了第三方服务端接入门槛，但在弱网高抖动或高频打断场景下，迟到的跨回合 `stt` / `tts` 控制帧缺乏协议级归属校验，且服务端无法得知用户实际听到的截断位置。
- **单击打断与服务端限速强耦合**：由于下行解码队列满 1.2 s 即直接在网卡入口静默丢包，服务端下发 TTS Opus 包必须严格按接近 1× 实时速率做流控平滑（pacing），突发全速下发会导致严重丢字；同时单击打断在端侧不主动清缓冲，停播体感延迟明显高于长按 PTT 模式。
- **远场抗噪与全双工高度依赖硬件声学设计**：未集成端侧降噪与自动增益控制，嘈杂远场拾音质量完全仰仗服务端 ASR 抗噪鲁棒性；无硬件回采电路的廉价开发板无法启用端侧 AEC，只能退回播放期闭麦的 `auto` / `manual` 半双工模式。
- **上行开启 Opus DTX 对服务端时间轴的副作用**：静音期停止发包节省了流量与功耗，但若服务端流式 ASR 或 VAD 假定固定节拍连续到达音频帧而未按包头或墙钟补零，易引发静音时长计量失真。

## 2026 Q4 固件演进（v2.4–v2.6）

以下进展依据 `78/xiaozhi-esp32` 官方仓库 `v2.4–v2.6` Release 记录（2026-10 至 2026-11）核实，补充基线 commit `8ce50d2` 之后的固件演进：

- **底层构建栈迁移至 ESP-IDF 6.0 / 6.1 与 PSA Crypto**：主干固件升级适配乐鑫 **ESP-IDF 6.0 / 6.1** 工具链，并将 MQTT 传输及 BluFi 蓝牙配网模块中的底层密码学原语统一迁移至 **PSA Crypto** 标准接口，以满足新一代 RISC-V 架构芯片（如 ESP32-C5/C6/P4）的硬件安全加速与新版 SDK 编译要求。
- **自动化 CI 构建矩阵扩展至近 200 款硬件板型**：`main/boards/` 下的开源及商用量产板级支持包持续扩容，GitHub Actions 编译验证矩阵已覆盖近 **200 款硬件板卡变体**（横跨 ESP32、C3、C5、C6、S3 及带 MIPI 显示接口的 ESP32-P4）。
- **设备侧 MCP JSON-RPC 转义修复与多行渲染优化**：修复了端侧 `McpServer` 在拼装 JSON-RPC 2.0 异常错误消息时的特殊字符转义漏洞，并完善了小尺寸 LCD/OLED 屏幕上多行长文本字幕的断行显示逻辑。
- **线上协议核心边界保持不变**：截至 `v2.6` 版本，WebSocket 与 MQTT+UDP 通信协议仍维持连接级 `session_id` 结构，**尚未引入回合级 `turn_id` 或设备端实际播放进度回执（playback receipts）**；因此上文关于跨回合迟到帧隔离与服务端精确上下文截断的协议边界结论在最新固件上依然成立。

## 相关

- 机制页：[打断与截断](../../03-mechanisms/interruption.md)、[音频前处理](../../03-mechanisms/audio-preprocessing.md)、[会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)、[工具回合](../../03-mechanisms/tool-calls.md)
- 项目页：[xiaozhi-esp32-server](xiaozhi-esp32-server.md)、[webrtc-audio-processing](../audio-processing/webrtc-audio-processing.md)
- 对比页：[framework-matrix](../../05-comparison/framework-matrix.md)
