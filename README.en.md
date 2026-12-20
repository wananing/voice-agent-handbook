# Voice Agent Handbook

[中文](README.md) · English

[![Online Docs & Calculator](https://img.shields.io/badge/docs-Online%20Site%20%2B%20Latency%20Calculator-0969da.svg)](https://wananing.github.io/voice-agent-handbook/)
[![License: CC BY 4.0](https://img.shields.io/badge/license-CC%20BY%204.0-blue.svg)](https://creativecommons.org/licenses/by/4.0/)
![Projects Analyzed](https://img.shields.io/badge/repos%20analyzed-28-informational.svg)
![Agent Skill](https://img.shields.io/badge/Coding%20Agent%20Skill-Claude%20Code%20%7C%20Cursor%20%7C%20Codex-2ea44f.svg)

An engineering handbook and Coding Agent Skill for real-time voice agents. It covers two things:

1. **Architecture & mechanism trade-offs** across all four voice pipelines (cascade, half-cascade, end-to-end speech-to-speech, and native full-duplex) and seven non-negotiable runtime mechanisms: turn detection, barge-in & context truncation, first-audio latency, tool-call closure, session recovery, audio preprocessing, and evaluation.
2. **Source-level teardowns of 28 open-source repositories** (`pipecat`, `livekit-agents`, `TEN Framework`, `openai-realtime-agents`, `qwen-audio-agent`, `Moshi`, `Unmute`, `CosyVoice`, `FunASR`, `smart-turn`, `xiaozhi-esp32`, etc.), pinned to exact commit hashes and traced down to `file:function`.

> Note: The 59 chapter files inside `01-foundations/` through `05-comparison/` are written in Chinese (retaining English technical identifiers and `file:function` paths). This English index summarizes the core findings, structure, and how to use the repository directly as a Coding Agent Skill in English or Chinese conversations.

## Three Ways to Use This Repo

- **Read online & use the latency calculator**: Browse the [searchable online docs site](https://wananing.github.io/voice-agent-handbook/) and [interactive first-audio latency budget calculator](https://wananing.github.io/voice-agent-handbook/01-foundations/calculator), or navigate directly by mechanism ([03-mechanisms](03-mechanisms/)), by upstream project ([04-projects](04-projects/)), or via the 8-question architecture decision tree ([decision-guide](05-comparison/decision-guide.md)).
- **Install as a Coding Agent Skill (Recommended)**: [`skills/voice-agent-handbook/`](skills/voice-agent-handbook/) packages the handbook's engineering rules into three executable workflows — **Architecture Consultant**, **Codebase Auditor**, and **Protocol Scaffolder** — plus a first-audio budget calculator and JSONL trace validator (96% vs. 55% assertion pass rate in blind evaluation):
  ```text
  # In Claude Code (or symlink skills/voice-agent-handbook into ~/.claude/skills/ or ~/.agents/skills/)
  /plugin marketplace add wananing/voice-agent-handbook
  /plugin install voice-agent-handbook@voice-agent-handbook
  ```
- **Run & benchmark with the companion runtime**: [voice-agent-kit](https://github.com/wananing/voice-agent-kit) (`vak`) implements the handbook's contracts in Python (turn protocol `va/1`, generation-fenced output arbiter, 6-state tool closure, [zero-install browser waterfall & barge-in demo](https://wananing.github.io/voice-agent-kit/?demo=1), and `vak bench` / `vak probe`).

---

## Origin: Why Time Shapes Everything in Voice

In 2026 I shipped a push-to-talk voice agent on a children's hardware device. Three production problems refused to go away, each turning into a [long-form technical essay](02-architectures/essays/); to verify my hypotheses, I read every serious open-source voice implementation I could find. This handbook is the result.

1. **Where does first-audio latency actually go in a cascade?** Endpointing, ASR, LLM, TTS, and downlink buffering run in series. Adding the raw model TTFTs of our three models gave ~1.0 s, yet measured end-to-end first audio was **3.6 s**. Over two seconds went into silent waiting: waiting for silence timeouts, full-utterance ASR finals, full-sentence TTS synthesis, TLS handshakes, and device jitter buffers. Moving connection setup, streaming ASR, phrase splitting, and TTS lookahead off the critical path brings the same models down to **1.1–1.4 s** without changing a single weight. ([cascade](02-architectures/cascade.md), [first-audio](03-mechanisms/first-audio.md))
2. **Can a half-cascade achieve speed, intelligence, and natural prosody at once?** No single model wins all three: S2S is fastest and most expressive on casual turns, but has no pre-speech text guardrail and pays a heavy latency tax on tool turns; text cascades are auditable and fast on tools, at the cost of a TTS hop. Routing casual turns to S2S and factual/tool turns to a text path only works if four invariants hold simultaneously: unified voice identity, a single local source of truth for context, deterministic routing rules, and pre-probed upstream capability flags. ([half-cascade](02-architectures/half-cascade.md), [state-and-context](02-architectures/state-and-context.md))
3. **How do you compensate for S2S reasoning gaps without paying a 1.2 s penalty per tool?** On a frozen 63-utterance blind tool-selection eval, native S2S function calling scored 81% vs. 84% for a small text LLM — narrow tool selection is not where S2S fails. It fails on multi-step reasoning, long context, and hallucinating unprovided facts. Mature systems keep S2S for presence and prosody while externalizing state, gates, and reasoning into deterministic tool layers and background text models — **paired with silent tool closure and local TTS/template readback**, avoiding a second S2S regeneration pass (~1.2 s saved per tool turn). ([s2s](02-architectures/s2s.md), [tool-calls](03-mechanisms/tool-calls.md))

All three answers reduce to one constraint: **a text agent can think before speaking; a voice agent must produce audible feedback within ~1 second of user silence or the user assumes the device is broken.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/latency-timeline-dark.svg">
  <img alt="Where time goes in a single turn across cascade, half-cascade, and S2S pipelines" src="./assets/latency-timeline-light.svg" width="100%">
</picture>

Solid boxes denote measured values; dashed boxes denote calculated targets.

---

## Five-Layer Structure

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/handbook-map-dark.svg">
  <img alt="Five-layer structure of the handbook with cross-linked mechanism and project pages" src="./assets/handbook-map-light.svg" width="100%">
</picture>

- **[01-foundations](01-foundations/)**: Shared engineering vocabulary — sample rates & framing, streaming ASR first-word vs. finalization latency, the three meanings of "streaming TTS", VAD vs. semantic endpointing, WebSocket vs. WebRTC, and turn latency budgets.
- **[02-architectures](02-architectures/)**: Pipeline topologies ([cascade](02-architectures/cascade.md), [half-cascade](02-architectures/half-cascade.md), [s2s](02-architectures/s2s.md), [full-duplex](02-architectures/full-duplex.md)) plus three pipeline-independent invariants: [turn-model](02-architectures/turn-model.md) (why `turn_id` belongs on every frame), [floor-control](02-architectures/floor-control.md) (generation numbers and atomic flush), and [state-and-context](02-architectures/state-and-context.md) (why local history is truth and upstream sessions are write-only mirrors).
- **[03-mechanisms](03-mechanisms/)**: Deep dives into the 7 universal mechanisms — [turn-detection](03-mechanisms/turn-detection.md), [interruption](03-mechanisms/interruption.md), [first-audio](03-mechanisms/first-audio.md), [tool-calls](03-mechanisms/tool-calls.md), [session-recovery](03-mechanisms/session-recovery.md), [audio-preprocessing](03-mechanisms/audio-preprocessing.md), and [evaluation](03-mechanisms/evaluation.md). Every page ends with a cross-repo implementation table and explicit scenario recommendations.
- **[04-projects](04-projects/)**: Standardized teardowns of 28 open-source projects across 8 categories, citing exact commit SHAs and `file:function` paths.
- **[05-comparison](05-comparison/)**: Flattened [framework-matrix](05-comparison/framework-matrix.md), [model-matrix](05-comparison/model-matrix.md) (including verified commercial weight licenses), and the [decision-guide](05-comparison/decision-guide.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/four-pipelines-dark.svg">
  <img alt="Four voice agent pipeline architectures: cascade, half-cascade, S2S, and full-duplex" src="./assets/four-pipelines-light.svg" width="100%">
</picture>

---

## Selected Findings (Verified Against Source & Docs)

1. **`pipecat-flows` standalone package stopped at 1.4.0.** Its README, import-time `DeprecationWarning`, and `pipecat-ai>=1.4.0,<1.5.0` version lock all confirm Flows merged into core `pipecat.flows` starting in `pipecat-ai 1.5.0`, adding declarative YAML/JSON flows. New projects should import from `pipecat` directly. ([pipecat-flows](04-projects/frameworks/pipecat-flows.md), commit `96223f4`)
2. **`livekit-agents` deprecated its text-based `livekit-plugins-turn-detector` in favor of audio-native EOT — with a restrictive weight license.** The replacement `inference/eot/detector.py:TurnDetector` inspects only the final 1.2 s of 16 kHz audio (`transports.py:_CLIENT_BUFFER_SECONDS`, Chinese threshold `0.355` in `languages.py:LOCAL_LANGUAGES`, ~108 MB resident RAM), but its weights prohibit use outside LiveKit Agents. For open-source or self-hosted deployments, `pipecat-ai/smart-turn` v3.2 (BSD-2-Clause, 8 MB int8 CPU, 85.79% accuracy on n=929 Chinese test utterances) is the primary fine-tunable baseline. ([turn-detection](03-mechanisms/turn-detection.md), commit `e7e7783`)
3. **Among 6 open-source TTS engines, only CosyVoice 2/3 supports incremental text-stream input (`bistream`), and it cannot run on vLLM.** `Qwen2LM.inference_bistream` interleaves text and speech tokens at a 5:15 ratio, but `cosyvoice/cli/model.py` explicitly asserts `bistream` is incompatible with vLLM, and the Triton runtime omits it. High-throughput production deployments must use phrase-chunked requests with streaming audio output instead. ([cosyvoice](04-projects/tts/cosyvoice.md), commit `074ca6d`)
4. **Open-weight `Qwen3-Omni` and `Step-Audio2 mini` repos only accept full-utterance audio; true streaming S2S is cloud-only.** Local `Qwen3-Omni` demos require recording to completion before clicking Submit, and `vllm serve` only serves the text Thinker; `Ultravox` outputs text only (`ultravox/inference/infer.py:LocalInference.infer_stream`) and requires external TTS. ([model-matrix](05-comparison/model-matrix.md))
5. **TEN Framework's Apache-2.0 license adds commercial and device restrictions, while `Spark-TTS` and `fish-speech` weights are non-commercial.** TEN's root `LICENSE` Clause 1 forbids deployment on end-user/mobile devices and competing with Agora (note: the standalone `ten-vad` repo removed the end-device ban while retaining the non-compete clause). Model weights for `Spark-TTS-0.5B` (`CC-BY-NC-SA-4.0`) and `fish-speech` (`CC-BY-NC-SA-4.0`) prohibit commercial use. ([ten-framework](04-projects/frameworks/ten-framework.md), [model-matrix](05-comparison/model-matrix.md))
6. **Every S2S tool call must be closed — especially on barge-in.** When a user interrupts while a tool result is being spoken, appending a minimal `{"interrupted": true}` output recovered clean speech on **20/20** trials vs. **15/20** without it (0 hangs, 0 duplicate calls across 40 interruptions). ([tool-calls](03-mechanisms/tool-calls.md))
7. **Delegating fast tools to a background LLM makes them slower, not faster.** In `qwen-audio-agent`'s smart-cockpit benchmark (92 tool turns), direct foreground execution averaged **1.317 s** from speech end to tool start vs. **3.363 s** when delegated (`voice-surface-short-20260911.json.md`). Single-step tools under a 2 s budget belong in the foreground. ([tool-calls](03-mechanisms/tool-calls.md), commit `f6dd0e3`)
8. **Unmute's `unmute.interrupted_by_vad` event uses zero VAD models.** Both interruption triggers come from streaming STT (`_stt_loop` emitting new words while speaking, or STT pause probability dropping below `0.4` after 3 s in `unmute_handler.py:UnmuteHandler.receive`). Never infer architecture from event names. ([unmute](04-projects/full-duplex/unmute.md), commit `e348e56`)
9. **Silent tool closure works by omission on OpenAI Realtime GA and DashScope Qwen-Omni, but requires `"scheduling": "SILENT"` on Gemini Live.** Sending `conversation.item.create(function_call_output)` without `response.create` keeps OpenAI Realtime and Qwen-Omni silent; Gemini Live auto-generates after `send_tool_response` unless `scheduling: "SILENT"` (available on native-audio models) is set. ([tool-calls](03-mechanisms/tool-calls.md))
10. **Mid-session history injection on S2S WebSockets is unreliable; seed history at session creation.** In 6-trial reconnect recall tests ("What did I say my name was?"), seeding Q&A pairs at session setup scored **6/6**, session resumption scored **1/6**, and mid-session item insertion scored **0/6**. Pipecat's OpenAI Realtime adapter leaves `_handle_messages_append` as a `NEED TO IMPLEMENT` log line (`services/openai/realtime/llm.py`). ([session-recovery](03-mechanisms/session-recovery.md), commit `422ad13`)
11. **`xiaozhi-esp32` has no `turn_id` on the wire and does not truncate interrupted history.** Downlink audio is gated solely by client `Speaking` state (`application.cc:OnIncomingAudio`), and on barge-in `xiaozhi-esp32-server` commits the full unplayed LLM text to history (`core/connection.py`), causing model memory to diverge from what the user actually heard. ([interruption](03-mechanisms/interruption.md), commits `8ce50d2` & `87c6df77`)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/project-landscape-dark.svg">
  <img alt="28 open-source voice projects mapped across the voice pipeline" src="./assets/project-landscape-light.svg" width="100%">
</picture>

---

## Companion Runtime: `voice-agent-kit`

[voice-agent-kit](https://github.com/wananing/voice-agent-kit) turns the handbook's specifications into a runnable Python runtime (`vak`):

<a href="https://wananing.github.io/voice-agent-kit/?demo=1">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/live-demo-dark.svg">
    <img alt="voice-agent-kit live turn replay: T0 per-stage latency waterfall, generation-fenced barge-in (#2 -> #3, 0 leaks), and playback-receipt history truncation" src="./assets/live-demo-light.svg" width="100%">
  </picture>
</a>

- **Zero API keys needed to explore**: Run `uv run vak run examples/playground/agent.yaml` and open `http://localhost:8765/` to inspect live millisecond stage waterfalls (`VAD → LLM → Split → TTS → Tool`), generation-fenced barge-in flushing, and `text_generated` vs. `text_presented` context truncation.
- **Standalone latency benchmarking (`vak bench`)**: Measure real-network STT, LLM (first speakable segment with tool definitions), and streaming TTS P50/P90 across OpenAI, DashScope, Volcengine, Deepgram, FunASR, and CosyVoice.
- **Protocol capability probing (`vak probe`)**: Empirically probe S2S upstreams (`turn_detection: null`, silent tool close, minimum commit duration, single response slot) and write verified flags back into capability declarations.

---

## Repositories Analyzed (28)

| Category | Projects (pinned commit) |
|---|---|
| **Orchestration Frameworks (6)** | [pipecat](04-projects/frameworks/pipecat.md) (`422ad13`) · [pipecat-flows](04-projects/frameworks/pipecat-flows.md) (`96223f4`) · [livekit-agents](04-projects/frameworks/livekit-agents.md) (`e7e7783`) · [TEN Framework](04-projects/frameworks/ten-framework.md) (`ca00160c`) · [openai-realtime-agents](04-projects/frameworks/openai-realtime-agents.md) (`94c9e91`) · [qwen-audio-agent](04-projects/frameworks/qwen-audio-agent.md) (`f6dd0e3`) |
| **Open Full-Duplex (2)** | [Unmute](04-projects/full-duplex/unmute.md) (`e348e56`) · [Moshi](04-projects/full-duplex/moshi.md) (`e6a55d2`) |
| **End-to-End Audio Models (3)** | [Qwen3-Omni](04-projects/e2e-models/qwen3-omni.md) (`e423585`) · [Step-Audio2](04-projects/e2e-models/step-audio2.md) (`76e272b`) · [Ultravox](04-projects/e2e-models/ultravox.md) (`69ddc63`) |
| **ASR (4)** | [FunASR](04-projects/asr/funasr.md) (`12e417f`) · [SenseVoice](04-projects/asr/sensevoice.md) (`ea15219`) · [FireRedASR](04-projects/asr/fireredasr.md) (`834635e`) · [sherpa-onnx](04-projects/asr/sherpa-onnx.md) (`040afe3`) |
| **TTS (6)** | [CosyVoice](04-projects/tts/cosyvoice.md) (`074ca6d`) · [fish-speech](04-projects/tts/fish-speech.md) (`214da3c`) · [IndexTTS](04-projects/tts/index-tts.md) (`ee40fa7`) · [Spark-TTS](04-projects/tts/spark-tts.md) (`2f1ea90`) · [FireRedTTS-2](04-projects/tts/fireredtts2.md) (`404f3f6`) · [VoxCPM](04-projects/tts/voxcpm.md) (`f772e49`) |
| **Turn Detection & VAD (2)** | [smart-turn](04-projects/turn-vad/smart-turn.md) (`4786657`) · [TEN VAD](04-projects/turn-vad/ten-vad.md) (`22a3bcd`) |
| **Audio Processing & Transport (3)** | [RNNoise](04-projects/audio-processing/rnnoise.md) (`70f1d25`) · [webrtc-audio-processing](04-projects/audio-processing/webrtc-audio-processing.md) (`d0569cf`) · [aiortc](04-projects/audio-processing/aiortc.md) (`8a28646`) |
| **Edge & Hardware Clients (2)** | [xiaozhi-esp32](04-projects/devices/xiaozhi-esp32.md) (`8ce50d2`) · [xiaozhi-esp32-server](04-projects/devices/xiaozhi-esp32-server.md) (`87c6df77`) |

## License

Handbook prose and SVG diagrams are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Code and model weights of analyzed projects remain governed by their respective upstream licenses; see [model-matrix](05-comparison/model-matrix.md) for verified commercial weight terms.
