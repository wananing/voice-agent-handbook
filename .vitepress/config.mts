import { defineConfig } from "vitepress";

export default defineConfig({
  title: "Voice Agent Handbook",
  description: "实时语音 Agent 工程架构手册、28 个开源项目源码级拆解与 Coding Agent Skill",
  base: "/voice-agent-handbook/",
  cleanUrls: true,
  ignoreDeadLinks: true,
  srcExclude: ["_templates/**", "skills/**", "node_modules/**"],

  head: [
    ["meta", { property: "og:type", content: "website" }],
    ["meta", { property: "og:title", content: "Voice Agent Handbook" }],
    [
      "meta",
      {
        property: "og:description",
        content: "实时语音 Agent 系统架构规范与 28 个开源项目源码级对照分析",
      },
    ],
    [
      "meta",
      {
        property: "og:image",
        content: "https://wananing.github.io/voice-agent-handbook/assets/social-preview.png",
      },
    ],
    ["meta", { name: "twitter:card", content: "summary_large_image" }],
    [
      "meta",
      {
        name: "twitter:image",
        content: "https://wananing.github.io/voice-agent-handbook/assets/social-preview.png",
      },
    ],
  ],

  rewrites: {
    "README.md": "index.md",
    "(:dir)/README.md": "(:dir)/index.md",
    "(:dir)/(:sub)/README.md": "(:dir)/(:sub)/index.md",
  },

  themeConfig: {
    search: {
      provider: "local",
    },
    nav: [
      { text: "首页", link: "/" },
      { text: "首音预算计算器", link: "/01-foundations/calculator" },
      { text: "选型决策", link: "/05-comparison/decision-guide" },
      { text: "28 个项目", link: "/04-projects/" },
      { text: "English", link: "/README.en" },
      {
        text: "voice-agent-kit",
        link: "https://github.com/wananing/voice-agent-kit",
      },
    ],

    sidebar: [
      {
        text: "导读",
        items: [
          { text: "手册总览", link: "/" },
          { text: "English Overview", link: "/README.en" },
          { text: "首音预算计算器", link: "/01-foundations/calculator" },
          { text: "选型决策指南", link: "/05-comparison/decision-guide" },
        ],
      },
      {
        text: "01 · 基础知识",
        collapsed: false,
        items: [
          { text: "导读", link: "/01-foundations/" },
          { text: "音频基础", link: "/01-foundations/audio-basics" },
          { text: "流式 ASR", link: "/01-foundations/asr" },
          { text: "流式 TTS 的三种形态", link: "/01-foundations/tts" },
          { text: "VAD 与判停", link: "/01-foundations/vad" },
          { text: "传输协议 (WS vs WebRTC)", link: "/01-foundations/transport" },
          { text: "一轮对话的延迟预算", link: "/01-foundations/latency-budget" },
        ],
      },
      {
        text: "02 · 架构模式与专题",
        collapsed: false,
        items: [
          { text: "导读", link: "/02-architectures/" },
          { text: "级联链路 (Cascade)", link: "/02-architectures/cascade" },
          { text: "半级联链路 (Half-Cascade)", link: "/02-architectures/half-cascade" },
          { text: "端到端语音 (S2S)", link: "/02-architectures/s2s" },
          { text: "原生全双工 (Full-Duplex)", link: "/02-architectures/full-duplex" },
          { text: "回合模型 (Turn Model)", link: "/02-architectures/turn-model" },
          { text: "话筒归属与输出仲裁", link: "/02-architectures/floor-control" },
          { text: "状态与上下文管理", link: "/02-architectures/state-and-context" },
          { text: "专题：级联架构的首音优化", link: "/02-architectures/essays/cascade-first-audio-optimization" },
          { text: "专题：半级联与混合架构", link: "/02-architectures/essays/half-cascade-hybrid-architecture" },
          { text: "专题：S2S 架构下的智力外置", link: "/02-architectures/essays/s2s-intelligence-externalization" },
          { text: "专题：OpenAI Skydive 实时桌面控制", link: "/02-architectures/essays/openai-skydive-live-computer-use" },
        ],
      },
      {
        text: "03 · 七个核心机制",
        collapsed: false,
        items: [
          { text: "导读", link: "/03-mechanisms/" },
          { text: "判停 (Turn Detection)", link: "/03-mechanisms/turn-detection" },
          { text: "打断与上下文截断", link: "/03-mechanisms/interruption" },
          { text: "首音延迟优化", link: "/03-mechanisms/first-audio" },
          { text: "工具回合与收口", link: "/03-mechanisms/tool-calls" },
          { text: "会话恢复与上下文同步", link: "/03-mechanisms/session-recovery" },
          { text: "音频前处理 (AEC/NS/AGC)", link: "/03-mechanisms/audio-preprocessing" },
          { text: "评测与 Trace", link: "/03-mechanisms/evaluation" },
        ],
      },
      {
        text: "04 · 28 个开源项目源码拆解",
        collapsed: true,
        items: [
          { text: "项目总览", link: "/04-projects/" },
          { text: "框架 · Pipecat", link: "/04-projects/frameworks/pipecat" },
          { text: "框架 · Pipecat Flows", link: "/04-projects/frameworks/pipecat-flows" },
          { text: "框架 · LiveKit Agents", link: "/04-projects/frameworks/livekit-agents" },
          { text: "框架 · TEN Framework", link: "/04-projects/frameworks/ten-framework" },
          { text: "框架 · OpenAI Realtime Agents", link: "/04-projects/frameworks/openai-realtime-agents" },
          { text: "框架 · Qwen Audio Agent", link: "/04-projects/frameworks/qwen-audio-agent" },
          { text: "全双工 · Moshi", link: "/04-projects/full-duplex/moshi" },
          { text: "全双工 · Unmute", link: "/04-projects/full-duplex/unmute" },
          { text: "端到端 · Qwen3-Omni", link: "/04-projects/e2e-models/qwen3-omni" },
          { text: "端到端 · Step-Audio2", link: "/04-projects/e2e-models/step-audio2" },
          { text: "端到端 · Ultravox", link: "/04-projects/e2e-models/ultravox" },
          { text: "ASR · FunASR", link: "/04-projects/asr/funasr" },
          { text: "ASR · SenseVoice", link: "/04-projects/asr/sensevoice" },
          { text: "ASR · FireRedASR", link: "/04-projects/asr/fireredasr" },
          { text: "ASR · sherpa-onnx", link: "/04-projects/asr/sherpa-onnx" },
          { text: "TTS · CosyVoice", link: "/04-projects/tts/cosyvoice" },
          { text: "TTS · Fish Speech", link: "/04-projects/tts/fish-speech" },
          { text: "TTS · IndexTTS", link: "/04-projects/tts/index-tts" },
          { text: "TTS · Spark-TTS", link: "/04-projects/tts/spark-tts" },
          { text: "TTS · FireRedTTS2", link: "/04-projects/tts/fireredtts2" },
          { text: "TTS · VoxCPM", link: "/04-projects/tts/voxcpm" },
          { text: "判停/VAD · Smart-Turn", link: "/04-projects/turn-vad/smart-turn" },
          { text: "判停/VAD · TEN-VAD", link: "/04-projects/turn-vad/ten-vad" },
          { text: "音频/传输 · aiortc", link: "/04-projects/audio-processing/aiortc" },
          { text: "音频/传输 · RNNoise", link: "/04-projects/audio-processing/rnnoise" },
          { text: "音频/传输 · WebRTC Audio Processing", link: "/04-projects/audio-processing/webrtc-audio-processing" },
          { text: "端侧/硬件 · xiaozhi-esp32", link: "/04-projects/devices/xiaozhi-esp32" },
          { text: "端侧/硬件 · xiaozhi-esp32-server", link: "/04-projects/devices/xiaozhi-esp32-server" },
        ],
      },
      {
        text: "05 · 横向对比与选型",
        collapsed: false,
        items: [
          { text: "导读", link: "/05-comparison/" },
          { text: "编排框架对比矩阵", link: "/05-comparison/framework-matrix" },
          { text: "开源模型与许可矩阵", link: "/05-comparison/model-matrix" },
          { text: "选型决策指南与配方", link: "/05-comparison/decision-guide" },
        ],
      },
    ],

    editLink: {
      pattern: "https://github.com/wananing/voice-agent-handbook/edit/master/:path",
      text: "在 GitHub 上编辑此页 / 提交纠错 PR",
    },

    socialLinks: [
      { icon: "github", link: "https://github.com/wananing/voice-agent-handbook" },
    ],

    footer: {
      message: "Released under CC BY 4.0 · Companion Runtime: voice-agent-kit (MIT)",
      copyright: "Copyright © 2026 wananing",
    },
  },
});
