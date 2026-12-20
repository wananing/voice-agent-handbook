# 02 架构模式

本章分析实时语音系统的整体拓扑选择与跨链路公共约束：前四篇对比四类核心链路形态的适用边界，后三篇界定独立于具体链路的底层架构不变量。

| 页面 | 内容 |
|---|---|
| [cascade](cascade.md) | 级联链路（流式 STT → LLM → 流式 TTS） |
| [half-cascade](half-cascade.md) | 半级联链路（音频理解模型 → 自有流式 TTS） |
| [s2s](s2s.md) | 端到端语音模型（S2S） |
| [full-duplex](full-duplex.md) | 原生全双工与组装式近全双工 |
| [turn-model](turn-model.md) | 回合模型与客户端通信协议 |
| [floor-control](floor-control.md) | 话筒归属与输出仲裁 |
| [state-and-context](state-and-context.md) | 本地权威状态与上游会话同步 |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/four-pipelines-dark.svg">
  <img alt="级联、半级联、端到端 S2S、全双工四类链路的拓扑结构与控制权边界" src="../assets/four-pipelines-light.svg" width="100%">
</picture>

## 专题技术文章（`essays/`）

前三篇为手册成稿前撰写的工程专题记录（头部附有引用简写与手册章节的对照表），第四篇为针对实时音视频桌面控制架构的独立专题剖析：

| 页面 | 核心议题 | 关联章节 |
|---|---|---|
| [cascade-first-audio-optimization](essays/cascade-first-audio-optimization.md) | 在不更换模型的前提下，级联链路的首音延迟在架构与调度层面的优化上限 | [cascade](cascade.md)、[first-audio](../03-mechanisms/first-audio.md) |
| [half-cascade-hybrid-architecture](essays/half-cascade-hybrid-architecture.md) | 半级联与回合级混合路由同时兼顾首音速度、推理能力与语音自然度的工程前提 | [half-cascade](half-cascade.md)、[state-and-context](state-and-context.md) |
| [s2s-intelligence-externalization](essays/s2s-intelligence-externalization.md) | 端到端 S2S 模型多步推理与事实抑制能力不足时的六级外置架构手段 | [s2s](s2s.md)、[tool-calls](../03-mechanisms/tool-calls.md) |
| [openai-skydive-live-computer-use](essays/openai-skydive-live-computer-use.md) | OpenAI Skydive 架构剖析：从离散截图轮询到 WebRTC 全双工实时音视频桌面控制与同步安全门控 | [full-duplex](full-duplex.md)、[transport](../01-foundations/transport.md)、[floor-control](floor-control.md) |
