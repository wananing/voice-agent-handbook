# fish-speech

> 仓库：https://github.com/fishaudio/fish-speech
> 许可：Fish Audio Research License / CC-BY-NC-SA-4.0（仅限学术研究与非商业用途；任何商业部署、付费产品集成或托管 API 服务均须另签书面商业授权）
> 分析基于：commit 214da3c；文末附 2026 Q4 云端版本与外部推理引擎生态核实
> 状态：草稿
> 最后更新：2026-12-19

## 定位

`fish-speech` 是 Fish Audio 开源的多语种高表现力语音合成系统，当前开源主干模型为 **Fish Audio S2 Pro**（4B Slow AR + 400M Fast AR 双自回归架构）。模型核心定位为高自然度与细粒度副语言表现力控制：支持在文本任意位置嵌入 `[whisper]`、`[excited]`、`[laughing]` 等超过 15,000 种自由文本情感与韵律标签，原生支持单段多说话人轮次对话生成，覆盖 80 余种语言（中文列为 Tier 1 核心语种，`README.md:76-145`）。

与同类开源 TTS 项目的核心差异在于：主观音质上限与副语言标签表现力突出（官方 `README.md:96` 报告 Seed-TTS Eval 中文 WER 为 `0.54%`），但**本开源仓库内置服务端未实现句内分块流式输出且固定单并发串行执行**（官方宣称的 H200 `~100 ms` 低首包数据产自外部推理框架 `SGLang-Omni`），同时代码与模型权重均受非商用许可证严格约束（`LICENSE` 第 III 节）。

在语音 Agent 工程实践中，该开源仓库更适合作为主观音质参照基线、研究实验环境或非商用场景下的离线高表现力语音生成；若用于商业生产实时对话链路，需另行采购官方商业授权（或云端 API）并基于 `SGLang-Omni` / `vLLM-Omni` 构建流式推理服务。

## 整体架构

```
ServeTTSRequest(text, references / reference_id, streaming)
      │
      ▼
TTSInferenceEngine.inference ──► 参考音频 → modded DAC codec 编码（支持内存缓存）
      │  input_queue
      ▼
[单线程 LLM worker，max_batch_size=1，严格串行消费]
  generate_long: 按 <|speaker:N|> 切分轮次 → 按 UTF-8 字节阈值（chunk_length）切分 batch
  每个 batch: Slow AR(4B, 沿时间轴预测主语义码本) + Fast AR(400M, 逐步补齐其余 9 个残差码本) 完整生成完毕
      │  response_queue（每完成一个完整 batch 回传一个 GenerateResponse）
      ▼
VQManager.decode_vq_tokens ──► modded DAC 整段解码 ──► 44.1 kHz PCM / WAV
```

**模型结构**：采用 Dual-AR 自回归解码器配合 10 码本残差矢量量化（RVQ）音频编解码器（帧率约 21 Hz，采样率 44.1 kHz，配置见 `fish_speech/configs/modded_dac_vq.yaml:3`）。Slow AR（4B）沿时间帧步进预测第 1 层主语义码本，Fast AR（400M）在每个时间步内沿码本深度方向自回归补齐其余 9 层声学残差码本（`README.md:118-123`），全程无需扩散或流匹配模块。

**进程与线程模型**：`launch_thread_safe_queue`（`fish_speech/models/text2semantic/inference.py:770`）在进程内启动单一后台推理工作线程，初始化静态 KV cache 时固定设置 `setup_caches(max_batch_size=1)`，从输入队列逐条串行取请求推理。HTTP 服务层（`tools/api_server.py`）若通过 `--workers N` 启动多个 uvicorn 进程，每个进程均会独立加载完整 4.4B 权重副本；受单实例 ≥ 24 GB 显存基线制约，常规单卡环境仅能承载单 worker 串行队列。

**流式能力分析**：

- **本仓库流式输出（仅批次级分段传输，无句内流式）**：当请求设置 `streaming=True` 时，HTTP 层（仅限 WAV 格式，`tools/server/views.py:165-170`）先行下发 WAV 文件头，随后每等待后台 worker 完成一个完整 `batch` 的 token 生成，便调用 `VQManager.decode_vq_tokens` 一次性解码该批次波形并写出（`fish_speech/inference_engine/__init__.py:73-116`）。而 `generate_long` 的分批逻辑为：当输入包含 `<|speaker:N|>` 多说话人标签时按轮次与 `chunk_length`（默认 200 字节）合并分批；**在常规单说话人无标签输入下，整段请求文本默认被归为单个 batch 一次性生成**（`inference.py:622-628`）。因此在本仓库内置推理路径下，单句请求的首包时间完全等同于整句完整合成时间。
- **文本流式输入**：不支持。
- **外部引擎首包数据**：`README.md:132-139` 标注的 H200 首包延迟（TTFA）约 `100 ms`、RTF `0.195`，实为外部连续批处理引擎 **`SGLang-Omni`** 接管 Dual-AR 逐帧流式解码后的基准数据，相关流式调度与增量 DAC 解码代码并不存在于本仓库中。

**音色与表现力控制**：

- **零样本与多说话人克隆**：通常需提供 10–30 s 参考音频及配套转写文本（通过请求体 `references[].text` 传入，或预置于服务端 `reference_id` 目录下的 `.lab` 文件，`README.md:161`）。服务端提供 `/v1/references/add` 接口注册持久化 `reference_id`（`tools/server/views.py:208`），配合 `use_memory_cache="on"` 可在内存中缓存参考音频的 DAC 编码特征（`fish_speech/inference_engine/reference_loader.py`）。单段参考中可通过 `<|speaker:i|>` 标记区分多位说话人以驱动多角色对话合成（`README.md:153`）。
- **句内自由文本副语言标签**：支持在句首或句中任意词间插入英文自然语言表现力标签，无需音素级预处理即可跨 80 余种语言生效（`README.md:107-116, 143-145`）。

**中文前端与发音控制缺口**：

- **推理链路无文本规范化（TN）前端**：尽管请求模型 `ServeTTSRequest` 定义了 `normalize: bool` 字段并注释“用于提升数字朗读稳定性”（`fish_speech/utils/schema.py:96-97`），但在整个在线推理与 HTTP 服务代码路径中该字段均未被读取调用；仓内 `clean_text` 函数仅在离线训练数据预处理脚本中被引用（`fish_speech/datasets/semantic.py:263`）。因此阿拉伯数字、金额、日期、计量单位与中英混排缩写完全依赖 4B 语言模型自身的隐式泛化能力，且无显式拼音多音字纠音语法。

**推理部署与 2026 Q4 生态演进**：

- **本仓库内置服务**：基于 Kui ASGI + uvicorn 构建的 `tools/api_server.py`（`POST /v1/tts` 与 `/v1/references/*`）及 WebUI（`tools/run_webui.py`），启动时经 `ModelManager.warm_up` 预热，可选开启 `--compile`（`torch.compile`），官方部署文档建议显存不少于 24 GB（`docs/zh/inference.md:3`）。
- **外部连续批处理引擎与云端新模型（2026 Q4 核实）**：自托管实时流式生产部署依赖外部 `SGLang-Omni` 或 `vLLM-Omni` 对 S2 Pro 的 Dual-AR 图执行与流式声码器适配（`README.md:64-67`）。与此同时，Fish Audio 面向实时交互推出的新一代低延迟模型 **`s3-pro`** 并未向本开源仓库下放权重，而是通过官方商业云端 WebSocket API 提供服务（已在 LiveKit Agents `v2.0` 等主流语音运行时中集成官方云插件）。

## 关键代码路径

| 功能 | 入口 | 说明 |
|---|---|---|
| HTTP 接口层 | `tools/api_server.py`、`tools/server/views.py`（`/v1/tts`） | `streaming=True` 仅支持 WAV 容器输出 |
| 请求数据结构 | `fish_speech/utils/schema.py:ServeTTSRequest` | 定义 `chunk_length`、`references`、`reference_id`、`streaming`；`normalize` 字段未接入推理链路 |
| 推理队列编排 | `fish_speech/inference_engine/__init__.py:TTSInferenceEngine.inference` | 投递请求至后台队列，按 batch 接收语义码、整批解码并 `yield` |
| 单线程推理队列 | `fish_speech/models/text2semantic/inference.py:launch_thread_safe_queue` | 固定 `max_batch_size=1` 串行消费请求 |
| 长文本分批与生成 | `fish_speech/models/text2semantic/inference.py:generate_long` | 按说话人标签与字节长度分批，将前一批语义码作为下一批上下文以维持韵律连续 |
| 参考音色加载与缓存 | `fish_speech/inference_engine/reference_loader.py:ReferenceLoader` | 管理 `reference_id` 磁盘加载与内存哈希缓存 |
| RVQ 码本解码 | `fish_speech/inference_engine/vq_manager.py:VQManager.decode_vq_tokens` | 调用 modded DAC 执行整批波形重建 |
| 模型生命周期管理 | `tools/server/model_manager.py:ModelManager` | 模型加载、可选 `torch.compile` 编译与启动预热 |

## 对各机制的回答

- **判停 / 工具回合 / 音频前处理**：不涉及。
- **打断与截断**：内置队列无在途任务取消机制；客户端在流式响应中途断开 HTTP 连接不会中止后台 LLM worker 线程内正在执行的 `generate_long` 循环，GPU 仍会将其算完后才处理队列中的下一请求（推断，`launch_thread_safe_queue`），在高打断率对话场景下极易引发队列饥饿。不输出词级或字级对齐时间戳。
- **首音优化**：本仓库原生服务无句内流式，单句首包即整句合成耗时；实时首包优化必须切换至外部 `SGLang-Omni` / `vLLM-Omni` 引擎，或由上游编排层将输出严格切分为极短短语并启用 `reference_id` 内存缓存。
- **会话恢复与上下文同步**：单次 `generate_long` 请求内部会将上一 batch 生成的语义 token 作为下一 batch 的前缀上下文以保持跨句音色韵律连贯，但服务端未暴露跨 HTTP 请求的有状态会话上下文复用接口。
- **评测**：`README.md:90-105` 披露了 Seed-TTS Eval、Audio Turing Test、EmergentTTS-Eval 等多集评测指标；仓内未包含开源评测执行脚本。

## 取舍与局限

- **高音质表现力与重资源消耗并存**：4.4B 总参数量配合 ≥ 24 GB 显存需求及原生单队列串行限制，使本仓库内置服务难以直接承担多并发低延迟语音 Agent 流量。
- **上游必须自备中文文本规范化（TN）**：由于内置 `normalize` 参数未生效，接入级联链路时必须在 LLM 后处理或业务编排层先行完成数字、日期、货币与符号的中文读法展开，否则在复杂播报文本上易出现读法不稳定。
- **商业合规红线明确**：Fish Audio Research License 明确排除任何直接或间接商业用途，企业生产立项前须优先核算商业授权采购成本，或对比 Apache-2.0 许可的 [CosyVoice](cosyvoice.md)（CV2/CV3）与 [VoxCPM](voxcpm.md)。

## 相关

- 机制页：[首音优化](../../03-mechanisms/first-audio.md)、[打断与截断](../../03-mechanisms/interruption.md)、[会话恢复与上下文同步](../../03-mechanisms/session-recovery.md)、[评测](../../03-mechanisms/evaluation.md)
- 对比页：[模型对比矩阵](../../05-comparison/model-matrix.md)
