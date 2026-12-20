# Voice Agent Handbook

[中文](README.md) · English · [Online documentation](https://wananing.github.io/voice-agent-handbook/)

<img src="./assets/social-preview.png" alt="Voice Agent Handbook — Real-Time Pipelines, Turn Control & 28 Codebase Audits" width="100%">

This repository documents system architectures and open-source implementations for real-time voice agents. Written for engineers designing, building, or evaluating voice interaction systems, it consists of two parts:

1. **Pipeline architectures and core mechanisms**: An analysis of the operational boundaries among four pipeline topologies—cascade (STT → LLM → TTS), half-cascade, end-to-end speech-to-speech (S2S), and native full-duplex—followed by technical breakdowns of seven core runtime mechanisms: endpointing, barge-in and context truncation, first-audio latency control, tool-call closure, session recovery, audio preprocessing, and system evaluation.
2. **Source-code comparison across 28 open-source projects**: A code-level audit of 28 repositories (spanning orchestration frameworks, full-duplex models, end-to-end audio models, ASR, TTS, endpointing/VAD, audio processing, and device firmware) against those seven mechanisms. All findings reference concrete file paths, function or class names, and pinned Git commits.

The 59 chapter files under `01-foundations/` through `05-comparison/` are written in Chinese while retaining English technical identifiers and `file:function` paths. Full-text search and an interactive [first-audio latency budget calculator](https://wananing.github.io/voice-agent-handbook/01-foundations/calculator) are available on the [online documentation site](https://wananing.github.io/voice-agent-handbook/).

## Background and Core Engineering Questions

A text agent can complete its reasoning pass before emitting tokens. A real-time voice agent must produce audible feedback within roughly one second after the user stops speaking, or the user perceives the device as unresponsive. That latency budget governs the system's layering and state-machine design; ASR and TTS are components within that constraint.

This documentation is structured around three recurring engineering problems (examined in detail under [`02-architectures/essays/`](02-architectures/essays/)):

1. **Composition of first-audio latency in cascaded pipelines**: A cascaded pipeline executes endpointing, ASR, LLM, TTS, and downlink playback in series. In a baseline push-to-talk hardware pipeline, the raw time-to-first-chunk of the three models summed to ~1.0 s, whereas end-to-end content-first audio measured 3.6 s. The additional 2.6 s was consumed by silence timeouts, waiting for full-utterance ASR finalization, full-sentence TTS synthesis, connection handshakes, and client playback buffering. Moving non-essential waiting off the critical path—via pre-opened streaming ASR, pre-warmed LLM/TTS connections, short initial phrase segmentation, and lookahead sentence synthesis—reduces theoretical first-audio latency to 1.1–1.4 s without changing models (a calculated range based on per-stage timings, not yet validated end to end). See [cascade-first-audio-optimization](02-architectures/essays/cascade-first-audio-optimization.md), [cascade](02-architectures/cascade.md), and [first-audio](03-mechanisms/first-audio.md).
2. **Preconditions for half-cascade and hybrid routing**: No single model simultaneously optimizes latency, multi-step reasoning, and vocal prosody. End-to-end S2S offers the lowest latency and most natural prosody on ordinary conversational turns, but lacks a pre-speech text inspection layer and incurs the highest latency on tool turns; text-mediated pipelines permit pre-speech filtering and faster tool execution at the cost of a TTS synthesis hop. Combining both via per-turn routing (conversational turns on S2S, factual queries and tool execution on a text path) requires four architectural invariants: a consistent voice identity, an authoritative local context record, deterministic routing rules, and pre-verified upstream protocol capabilities. See [half-cascade-hybrid-architecture](02-architectures/essays/half-cascade-hybrid-architecture.md), [half-cascade](02-architectures/half-cascade.md), and [state-and-context](02-architectures/state-and-context.md).
3. **Externalizing reasoning from end-to-end S2S models**: Current S2S models trail same-generation text models in reasoning and instruction adherence, though the gap depends on task scope. On a frozen 63-utterance single-step tool-selection benchmark, native S2S function calling achieved 81% accuracy compared with 84% for a small text LLM; the substantive gap lies in multi-step reasoning, long-context retention, and refraining from fabricating unprovided facts. Production architectures typically restrict S2S to conversational presence and prosody while externalizing state validation, execution gates, and complex reasoning to deterministic tool layers and background text models. Because each externalized operation introduces a tool turn—and S2S post-tool regeneration adds ~1.2 s over an ordinary turn—externalization must be paired with silent tool closure and local template or local TTS playback to avoid a second S2S generation pass. See [s2s-intelligence-externalization](02-architectures/essays/s2s-intelligence-externalization.md), [s2s](02-architectures/s2s.md), and [tool-calls](03-mechanisms/tool-calls.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/latency-timeline-en-dark.svg">
  <img alt="Per-stage time breakdown from end of user speech to first content audio across cascade, half-cascade, and S2S pipelines" src="./assets/latency-timeline-en-light.svg" width="100%">
</picture>

Solid boxes denote measured values; dashed boxes denote calculated estimates or design targets. Data attribution rules are detailed below.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/s2s-tool-closure-en-dark.svg">
  <img alt="S2S tool-turn closure comparison: standard upstream regeneration (~2.1 s) versus silent closure with local verbatim or TTS playout (~1.15–1.30 s) and barge-in closure invariant" src="./assets/s2s-tool-closure-en-light.svg" width="100%">
</picture>

## Navigation

The repository is organized into five layers with three primary entry paths:

- **By mechanism**: For specific design topics—such as endpointing strategies, post-interruption context truncation, or tool-turn latency—start in [03-mechanisms](03-mechanisms/). Each document concludes with a cross-reference table mapping all 28 projects to their implementation paths.
- **By project**: To inspect how a particular codebase operates—such as interruption frame propagation in `pipecat` or `RealtimeModel` context synchronization in `livekit-agents`—start in [04-projects](04-projects/). Every project document follows a uniform template addressing all seven mechanisms.
- **For architecture selection**: Start in [decision-guide](05-comparison/decision-guide.md), which provides eight scoping questions, a selection decision tree, and six reference configurations with documented constraints.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/handbook-map-en-dark.svg">
  <img alt="Five-layer repository structure and cross-references between mechanism and project pages" src="./assets/handbook-map-en-light.svg" width="100%">
</picture>

## Companion Runtime: voice-agent-kit

This repository covers architectural specifications and source-code analysis rather than executable code. The companion repository [voice-agent-kit](https://github.com/wananing/voice-agent-kit) (Python package `vak`) implements the specifications derived here, providing a client turn protocol (`va/1`), generation-fenced interruption handling, output arbitration, tool-call closure, session reconstruction, and per-stage latency tracing across all four pipeline topologies:

- Includes built-in offline simulation components so full turn lifecycles, interruptions, and tool closure can be exercised locally without external API credentials;
- Provides `vak bench` for measuring per-stage candidate latency on the target deployment network and `vak trace summarize` for aggregating turn traces;
- Ships a first-audio laboratory guide documenting controlled A/B experiments for each pipeline optimization.

## Repository Structure

- **[01-foundations](01-foundations/)**: Shared engineering definitions and metrics—sample rates and framing, first-token versus finalization latency in streaming ASR, three streaming modes in TTS, VAD versus semantic endpointing, WebSocket versus WebRTC transport trade-offs, and single-turn latency budgeting.
- **[02-architectures](02-architectures/)**: Detailed analyses of the four pipeline topologies ([cascade](02-architectures/cascade.md), [half-cascade](02-architectures/half-cascade.md), [s2s](02-architectures/s2s.md), [full-duplex](02-architectures/full-duplex.md)), three pipeline-independent invariants ([turn-model](02-architectures/turn-model.md), [floor-control](02-architectures/floor-control.md), [state-and-context](02-architectures/state-and-context.md)), and four in-depth technical monographs under `essays/` (including [OpenAI Skydive: Duplex Audio-Visual Computer-Use Architecture](02-architectures/essays/openai-skydive-live-computer-use.md)).
- **[03-mechanisms](03-mechanisms/)**: Engineering analyses of the seven core mechanisms—[turn-detection](03-mechanisms/turn-detection.md), [interruption](03-mechanisms/interruption.md), [first-audio](03-mechanisms/first-audio.md), [tool-calls](03-mechanisms/tool-calls.md), [session-recovery](03-mechanisms/session-recovery.md), [audio-preprocessing](03-mechanisms/audio-preprocessing.md), and [evaluation](03-mechanisms/evaluation.md).
- **[04-projects](04-projects/)**: Code-level audits of 28 open-source repositories grouped into eight functional categories, each pinned to a documented commit hash.
- **[05-comparison](05-comparison/)**: Side-by-side [framework-matrix](05-comparison/framework-matrix.md), [model-matrix](05-comparison/model-matrix.md) (including verified commercial licensing terms for model weights), and [decision-guide](05-comparison/decision-guide.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/four-pipelines-en-dark.svg">
  <img alt="Module topology and endpointing responsibility across cascade, half-cascade, S2S, and full-duplex pipelines" src="./assets/four-pipelines-en-light.svg" width="100%">
</picture>

## Representative Source-Analysis Findings

Each finding below is verified against upstream source code or controlled test records, with module paths and commit hashes noted:

1. **The standalone `pipecat-flows` package ceased development at 1.4.0 and merged into core `pipecat`**: Its README, import-time `DeprecationWarning`, and `pipecat-ai>=1.4.0,<1.5.0` version constraint confirm that flow orchestration moved into `pipecat.flows` in `pipecat-ai 1.5.0`, adding declarative YAML/JSON flow definitions. New projects should depend on `pipecat` directly. ([pipecat-flows](04-projects/frameworks/pipecat-flows.md), commit `96223f4`)
2. **`livekit-agents` deprecated its text-only turn detector in favor of an audio-native EOT model**: The replacement `inference/eot/detector.py:TurnDetector` evaluates the final 1.2 s of 16 kHz audio (`transports.py:_CLIENT_BUFFER_SECONDS`, Chinese threshold `0.355` in `languages.py:LOCAL_LANGUAGES`, ~108 MB resident memory), under the LiveKit Model License which restricts weight usage to LiveKit Agents. For permissively licensed open-mic Chinese endpointing that supports fine-tuning, BSD-2-Clause `smart-turn` v3.2 (85.79% accuracy on `n=929` Chinese test utterances) serves as the primary baseline. ([turn-detection](03-mechanisms/turn-detection.md), commit `e7e7783`)
3. **Among six open-source TTS repositories, only CosyVoice 2/3 implements incremental text-stream input (`bistream`), which is incompatible with vLLM**: `Qwen2LM.inference_bistream` interleaves text and speech tokens at a 5:15 ratio, whereas the other five engines require complete text segments per call. However, an explicit `assert` in `cosyvoice/cli/model.py` disables vLLM under `bistream`, and the Triton runtime omits it. High-throughput deployments must use phrase-segmented requests with streaming audio output instead. ([cosyvoice](04-projects/tts/cosyvoice.md), commit `074ca6d`)
4. **Open-source `Qwen3-Omni` and `Step-Audio2 mini` repositories accept full-utterance audio input only; bidirectional streaming S2S is limited to commercial cloud endpoints**: `Qwen3-Omni`'s local web demo requires recording completion prior to submission and `vllm serve` loads only the text-output Thinker; `Step-Audio2` streams output via SSE while chunking input in 25 s blocks. `Ultravox` produces text streams only (`ultravox/inference/infer.py:LocalInference.infer_stream`) and requires external TTS. ([model-matrix](05-comparison/model-matrix.md))
5. **TEN Framework appends terminal-device and non-compete restrictions to Apache-2.0**: Root `LICENSE` Clause 1 prohibits deployment on end-user devices (including mobile devices) and prohibits competing with Agora (the standalone `ten-vad` repository removes the end-device prohibition while retaining the non-compete clause). Verify licensing terms prior to selecting an on-device orchestration framework. ([ten-framework](04-projects/frameworks/ten-framework.md), commit `ca00160c`)
6. **S2S tool calls require explicit closure even when interrupted mid-playback**: In controlled interruption tests while a returned tool result was being spoken, sending a minimal `{"interrupted": true}` closure restored normal speech output on 20/20 subsequent turns versus 15/20 without closure (0 deadlocks and 0 duplicate invocations across 40 interruptions). Upstream tool state must be closed even when results are spoken locally. ([tool-calls](03-mechanisms/tool-calls.md))
7. **Delegating low-latency tools to a background text model increases end-to-end latency**: In `qwen-audio-agent`'s smart-cockpit benchmark measuring speech-end to tool-execution-start (92 tool turns; 90 valid foreground samples, 68 background), direct foreground execution averaged 1.317 s versus 3.363 s under background delegation (`examples/smart-cockpit/bench/results/voice-surface-short-20260911.json.md`). Single-step tools with a <2 s latency budget should remain in the foreground. ([tool-calls](03-mechanisms/tool-calls.md), commit `f6dd0e3`)
8. **`unmute` emits `unmute.interrupted_by_vad` without running a VAD model**: Both interruption triggers derive from streaming STT—new words emitted during bot speech (`_stt_loop`), or STT pause probability falling below 0.4 after 3 s (`unmute_handler.py:UnmuteHandler.receive`). Event naming alone does not reliably indicate underlying architecture. ([unmute](04-projects/full-duplex/unmute.md), commit `e348e56`)
9. **Conflicting claims across frameworks regarding silent tool closure in "GPT-Live" stem from targeting different upstream endpoints**: `livekit-agents`'s `GPTLiveModel` connects to `/live/sessions` on `gpt-live-1`, which offers no mechanism to close a tool call without triggering generation (`reply_required=False` logs `"GPT Live will answer it anyway"` in `gpt_live_model.py:_append_items`). `qwen-audio-agent`'s adapter connects to OpenAI Realtime (`wss://api.openai.com/v1/realtime`), where sending `function_call_output` without `response.create` closes the call silently. ([tool-calls](03-mechanisms/tool-calls.md))
10. **Mid-session history injection on S2S WebSocket connections fails to recall reliably; history should be seeded at session initialization**: In reconnect recall tests (6 trials per method), seeding paired Q&A items at session creation succeeded 6/6 times, resuming by session ID succeeded 1/6, and appending history items after session creation succeeded 0/6. Framework adapters reflect this constraint: `pipecat`'s OpenAI Realtime service leaves `_handle_messages_append` as a `NEED TO IMPLEMENT` log entry (`services/openai/realtime/llm.py`). ([session-recovery](03-mechanisms/session-recovery.md), commit `422ad13`)
11. **`Moshi` is suitable primarily as an architectural reference for native full-duplex**: Its `FAQ.md` notes English-only support, neither system prompts nor tool calling are supported, and the PyTorch server's `handle_chat` acquires a global `asyncio.Lock`, serializing concurrent connections on a single instance. ([moshi](04-projects/full-duplex/moshi.md), commit `e6a55d2`)
12. **`xiaozhi-esp32` omits turn identifiers on the wire, and its reference server does not truncate interrupted assistant responses**: Firmware gates incoming audio packets solely on the connection-level `session_id` and local `Speaking` state (`application.cc:OnIncomingAudio`). Upon interruption, `xiaozhi-esp32-server` appends the entire LLM-generated text to conversation history (`core/connection.py`), and the device reports no playback position, causing stored context to diverge from what was actually played. ([interruption](03-mechanisms/interruption.md), commits `8ce50d2` and `87c6df77`)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/project-landscape-en-dark.svg">
  <img alt="Functional placement of the 28 analyzed open-source repositories across the voice agent pipeline" src="./assets/project-landscape-en-light.svg" width="100%">
</picture>

## Data Sources and Attribution Rules

Quantitative figures in this repository are classified into three categories:

- **Measured values**: Collected from operational logs on push-to-talk hardware (timed from button release). Sample sizes (`n`) are reported wherever recorded; a small number of earlier trace P50 observations lack recorded sample counts and represent order of magnitude only. All measured values reflect a specific network and upstream environment.
- **Upstream-reported values**: Quoted from project READMEs, technical reports, or benchmark documentation with source citations. Because measurement start and end points vary substantially across projects (for example, the six TTS repositories use four distinct definitions of "first-chunk latency"), the comparison matrices document these baseline differences explicitly rather than normalizing incompatible metrics.
- **Code-inferred or unverified items**: Behaviors derived from static code inspection without runtime verification, or unspecified in upstream documentation, are marked as unverified (`待确认`). Across the repository, 218 items carry this marker; [decision-guide §5](05-comparison/decision-guide.md) identifies the 10 empirical measurements that directly impact architecture selection.

## Commit Baselines and Currency

Project analyses under `04-projects/` are pinned to commits from late September through early October 2026, recorded in each document header. Because these codebases change rapidly, treat project pages as audits of the cited commits; the architectural taxonomy and mechanism analyses in `02-architectures/` and `03-mechanisms/` are less sensitive to version churn.

## Claude Code Skill

[`skills/voice-agent-handbook/`](skills/voice-agent-handbook/) packages the handbook's architectural criteria into a Claude Code skill supporting three workflows: **architecture consultation** (8 scoping questions, decision tree traversal, design specification), **codebase review** (auditing an existing implementation against the seven core mechanisms), and **protocol/module scaffolding** (generating specifications and skeleton code across device protocol, output arbitration, tool closure, upstream adaptation, context management, and tracing), accompanied by `latency_budget.py` and `trace_check.py`.

To install via the Claude Code plugin marketplace:

```text
/plugin marketplace add wananing/voice-agent-handbook
/plugin install voice-agent-handbook@voice-agent-handbook
```

Alternatively, copy or symlink `skills/voice-agent-handbook/` into `~/.claude/skills/`.

In an initial benchmark evaluation (one test case per workflow, comparing responses with and without the skill enabled), the structured assertion pass rate was 96% versus 55%, with the largest gain in scaffolding mode, at approximately 2x token consumption and latency. Evaluation cases and assertions reside in `skills/voice-agent-handbook/evals/`.

## License

Documentation prose and SVG diagrams are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source code and model weights of the analyzed projects remain subject to their respective upstream licenses and model cards; see individual project headers and [model-matrix](05-comparison/model-matrix.md) (`Spark-TTS-0.5B` and `fish-speech` weights are restricted to non-commercial use, and `livekit/turn-detector` weights are restricted to LiveKit Agents).

## Open-Source Projects Analyzed (28)

| Category | Projects (pinned commit) |
|---|---|
| Orchestration frameworks (6) | [pipecat](04-projects/frameworks/pipecat.md) (`422ad13`) · [pipecat-flows](04-projects/frameworks/pipecat-flows.md) (`96223f4`) · [livekit-agents](04-projects/frameworks/livekit-agents.md) (`e7e7783`) · [TEN Framework](04-projects/frameworks/ten-framework.md) (`ca00160c`) · [openai-realtime-agents](04-projects/frameworks/openai-realtime-agents.md) (`94c9e91`) · [qwen-audio-agent](04-projects/frameworks/qwen-audio-agent.md) (`f6dd0e3`) |
| Open full-duplex (2) | [Unmute](04-projects/full-duplex/unmute.md) (`e348e56`) · [Moshi](04-projects/full-duplex/moshi.md) (`e6a55d2`) |
| End-to-end audio models (3) | [Qwen3-Omni](04-projects/e2e-models/qwen3-omni.md) (`e423585`) · [Step-Audio2](04-projects/e2e-models/step-audio2.md) (`76e272b`) · [Ultravox](04-projects/e2e-models/ultravox.md) (`69ddc63`) |
| ASR (4) | [FunASR](04-projects/asr/funasr.md) (`12e417f`) · [SenseVoice](04-projects/asr/sensevoice.md) (`ea15219`) · [FireRedASR](04-projects/asr/fireredasr.md) (`834635e`) · [sherpa-onnx](04-projects/asr/sherpa-onnx.md) (`040afe3`) |
| TTS (6) | [CosyVoice](04-projects/tts/cosyvoice.md) (`074ca6d`) · [fish-speech](04-projects/tts/fish-speech.md) (`214da3c`) · [IndexTTS](04-projects/tts/index-tts.md) (`ee40fa7`) · [Spark-TTS](04-projects/tts/spark-tts.md) (`2f1ea90`) · [FireRedTTS-2](04-projects/tts/fireredtts2.md) (`404f3f6`) · [VoxCPM](04-projects/tts/voxcpm.md) (`f772e49`) |
| Turn detection & VAD (2) | [smart-turn](04-projects/turn-vad/smart-turn.md) (`4786657`) · [TEN VAD](04-projects/turn-vad/ten-vad.md) (`22a3bcd`) |
| Audio preprocessing & transport (3) | [RNNoise](04-projects/audio-processing/rnnoise.md) (`70f1d25`) · [webrtc-audio-processing](04-projects/audio-processing/webrtc-audio-processing.md) (`d0569cf`) · [aiortc](04-projects/audio-processing/aiortc.md) (`8a28646`) |
| Edge firmware & companion server (2) | [xiaozhi-esp32](04-projects/devices/xiaozhi-esp32.md) (`8ce50d2`) · [xiaozhi-esp32-server](04-projects/devices/xiaozhi-esp32-server.md) (`87c6df77`) |
