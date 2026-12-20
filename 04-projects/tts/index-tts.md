# IndexTTS

> 仓库：https://github.com/index-tts/index-tts
> 许可：IndexTTS-1.5 为 Apache-2.0；IndexTTS-2 / 2.5 代码与模型权重适用 bilibili Model Use License（关联主体上一月月活 ≤ 1 亿且上一年营收 ≤ 10 亿元人民币可免费商用，超限须另行申请，且禁止用于训练或改进其他 AI 模型）
> 分析基于：commit ee40fa7
> 状态：草稿
> 最后更新：2026-12-19

## 定位

IndexTTS 是哔哩哔哩 Index 团队开源的可控零样本语音合成系列模型。当前主干版本为 **IndexTTS-2.5**（0.8B 参数），同仓库保留 **IndexTTS-2**（1.5B 参数）及早期版本推理支持。项目核心聚焦于高表现力与精细发音控制：**音色与情感解耦**（情感特征可独立取自另一段参考音频、8 维显式情感权重向量或由文本语义自动推断）、全局语速缩放因子 `duration_factor`，以及中文拼音、英文 CMU 音素与日文假名混合纠音标注（`README.md:17-45`）。IndexTTS-2.5 原生覆盖中、英、日、西、阿 5 种语言。

相较于前代 IndexTTS-2，**IndexTTS-2.5 在架构上将语义 codec 帧率由 50 Hz 压缩至 25 Hz**，使每秒音频所需的自回归生成步数减半，并将总参数规模由 1.5B 精简至 0.8B。然而在流式实时性方面，官方 PyTorch 主路径仍未实现句内分块流式输出；具备句内分块流式能力的 TensorRT + Triton 后端（`backends/trt/`）源自社区移植，目前仅适配 IndexTTS-2.0 权重且尚未提供 2.5 引擎构建脚本。

在语音 Agent 系统中，IndexTTS 适合对情感演绎与多音字/专名发音准确率要求极高、且能容忍短语级整句合成首包延迟的交互场景，或用于离线批量生成高表现力固定提示语音库。

## 整体架构

```
text ──► TextNormalizer(WeTextProcessing / wetext) ─► TextTokenizer ─► 超 120 token 时按标点切段
spk_audio_prompt(≤15 s) ─► w2v-BERT 特征提取 + 说话人条件编码（按音频路径驻留实例缓存）
emo: emo_audio_prompt | emo_vector[8] | emo_text(QwenEmotion)
              │
              ▼  逐文本段完整串行合成
   GPT 自回归（2.5 语义帧率 25 Hz）─► semantic codes ─► semantic_codec.decode
              ─► length_regulator(× duration_factor) ─► CFM flow matching(默认 25 步) ─► mel
              ─► BigVGAN 声码器 ─► 22.05 kHz PCM 波形 ──（stream_return=True 时按完整文本段 yield）
```

**模型结构**：采用“GPT 自回归语义 token 生成 + `s2mel`（长度规整器 + 条件流匹配 CFM，默认 `diffusion_steps=25`、`inference_cfg_rate=0.7`）+ BigVGAN 声码器”三阶段级联架构，输出音频采样率为 22.05 kHz（`indextts/infer_v2_5.py:741, 826-866`）。

**进程与并发模型**：本地 PyTorch 推理为单进程单请求同步 generator，无内置异步批处理队列；说话人参考条件直接按音频文件路径缓存在模型实例属性上（`infer_v2_5.py:620-630`，路径变化时覆盖重算），因此在多音色交替请求场景下不支持单实例并发共享。

**流式能力分析**：

- **PyTorch 官方路径（仅文本分段级输出，无句内流式）**：设 `stream_return=True` 时仅在长文本被切分为多段后**按完整文本段依次返回**；每一段内部必须完整执行完 GPT 束搜索（默认 `num_beams=3`、`do_sample=True`）、25 步 CFM 扩散与 BigVGAN 解码后才 `yield` 一次音频（`infer_v2_5.py:732-864`）。由于 2.5 仅在输入超过 `max_text_tokens_per_segment=120` 时才触发标点切段（`split_text_by_tokens`，`infer_v2_5.py:427`），且忽略了 2.0 版本中用于首句快速切出的 `quick_streaming_tokens` 参数（`indextts/infer_v2.py:400,523`），在常规对话短句调用下首包时间即等于整句完整合成耗时。
- **TensorRT 后端（仅限 2.0 权重支持句内分块流式）**：`backends/trt/` 基于 TensorRT-LLM 与 PyTriton 实现了句内分块解码——GPT 每生成 `chunk_size=100` 个语义 code 即送入下游合成一块音频，相邻块间保留 5 个 code 重叠并做交叉淡化消除拼接杂音（`backends/trt/pipeline/streaming.py:57-68`、`backends/trt/serving/triton_server.py:324-325`）。按 2.0 版本 50 Hz 码率推算，首块仍需先完成约 2 s 音频对应的语义码生成（推断）。该后端仅在 RTX 4090、`MAX_BATCH_SIZE=1` 条件下完成验证，未公布具体首包毫秒数，且明确标注 2.5 暂未提供 TensorRT 引擎（`backends/trt/README.md:22,49-79`）。
- **文本流式输入**：不支持。
- **延迟量级推算**：仓库未公布端到端首包延迟，仅提供 RTX 4090 上 2.5 `bf16` 的整句 RTF 数据——7 字短句 RTF 为 `0.29`，16 字句 RTF 为 `0.22`（`README.md:474-483`）；按 7 字对应约 1.5 s 语音估算，单并发短句首包约为 400–450 ms 量级（推断）。2.0 TRT `fp16` 路径的整句 RTF 约为 `0.14`（`backends/trt/README.md:69-75`）。

**音色与情感解耦控制**：

- **零样本音色克隆**：输入单段参考音频（自动截断至最长 15 s，见 `infer_v2_5.py:627` `_load_and_cut_audio`），无需提供参考音频转写文本；支持中、英、西、日、阿跨语种音色迁移（`README.md` Table 2）。
- **三种独立情感注入方式**：①传入独立情感参考音频并调节混合权重 `emo_alpha`；②直接指定 8 维情感强度向量 `[happy, angry, sad, afraid, disgusted, melancholic, surprised, calm]`；③开启 `use_emo_text` 由辅助模块 `QwenEmotion` 根据待合成文本自动推断情感向量（2.5 需在初始化时显式开启 `use_qwen_emo=True`，见 `README.md:254-336`、`infer_v2_5.py:79-137`）。开启随机采样 `use_random=True` 会导致零样本音色相似度有所下降。
- **语速调节**：论文提及的精确目标时长控制暂未在开源代码中开放（`README.md:43`）；2.5 提供 `duration_factor`（取值 `0.5–2.0`）对 `length_regulator` 展开帧数做全局比例缩放（`infer_v2_5.py:832`）。

**中文前端与纠音能力**：

- **默认启用完整中文文本规范化（TN）**：Linux 环境优先加载 `WeTextProcessing`，其余平台回退至 `wetext`（`indextts/utils/front.py:TextNormalizer.load`、`pyproject.toml:65-67`）。
- **显式多音字与专名保护**：2.5 支持在文本中嵌入 `<行|XING2>` 格式的精细拼音/音素覆写标签（`README.md:356-370`），2.0 支持汉字与带调拼音混写；前端在执行 TN 正则替换前通过 `_protect_pronunciation_annotations`、`save_tech_terms` 及自定义 YAML 词表（`load_glossary_from_yaml`）锁定专有名词、人名与纠音标签，防止被数字或符号展开规则误改。

**推理部署选项**：

- **本地加速开关**：提供 `indextts/infer_v2_5.py:IndexTTS2.infer`（2.5 沿用类名 `IndexTTS2`）、CLI 与 Gradio WebUI；支持 `bf16` / `fp16`、DeepSpeed、定制 CUDA 算子、内置 KV cache 加速模块 `use_accel`（`indextts/accel/`）与 `use_torch_compile`。当检测到可用显存低于 10 GB 时自动切换至 low-VRAM 模式，将非流式长文本按 40 字强制切分以限制峰值显存（`infer_v2_5.py:124-131,510`）。
- **服务化后端**：2.0 权重可通过 `backends/trt/` 部署 PyTriton 服务（其中 `indextts2_stream` 为支持分块下发的 decoupled 模型）；外部社区维护的 vLLM 适配分支仅在 `README.md:201-203` 给出外链，未纳入官方仓库维护。

## 关键代码路径

| 功能 | 入口 | 说明 |
|---|---|---|
| 2.5 推理主入口 | `indextts/infer_v2_5.py:IndexTTS2.infer` | 显存水位分支控制与流式/非流式分发 |
| 三阶段合成生成器 | `indextts/infer_v2_5.py:IndexTTS2.infer_generator` | 串联参考特征缓存、切段、25 Hz GPT、CFM 与 BigVGAN |
| Token 长度切段器 | `indextts/infer_v2_5.py:IndexTTS2.split_text_by_tokens` | 超过 120 token 方按标点切分文本段 |
| 中文文本前端与标签保护 | `indextts/utils/front.py:TextNormalizer.normalize` | 封装 WeTextProcessing / wetext，保护拼音纠音与术语词表 |
| 文本驱动情感推断 | `indextts/infer_v2_5.py:QwenEmotion` | 将文本语义映射为 8 维情感控制向量 |
| 2.0 首段快速切分参数 | `indextts/infer_v2.py:infer`（`quick_streaming_tokens`） | 仅在 2.0 推理类中生效 |
| 2.0 TRT 句内分块流式 | `backends/trt/pipeline/streaming.py` | 100 code 分块解码与 5 code 重叠交叉淡化 |
| PyTriton 服务入口 | `backends/trt/serving/triton_server.py` | 暴露同步与 decoupled 流式两类 Triton 模型端点 |

## 对各机制的回答

- **判停 / 工具回合 / 会话恢复 / 音频前处理**：不涉及（跨请求仅按音频路径缓存单说话人编码特征；参考音频仅做 15 s 截断与重采样）。
- **打断与截断**：PyTorch 同步 generator 仅在**文本段边界**响应停止迭代，单段内部的 GPT 束搜索与 25 步 CFM 扩散无法中途抢占取消（推断，`indextts/infer_v2_5.py:IndexTTS2.infer_generator`）；不输出词级或字级对齐时间戳。
- **首音优化**：2.5 将语义码率降至 25 Hz 显著缩短了单句生成耗时，但由于缺乏句内分块流式，实时链路只能依赖上游编排层在 LLM 输出侧按首个逗号/短语（如 6–8 字）切短单次合成文本，并评估将默认 `num_beams=3` 降为贪心/单束采样（`num_beams=1`）对首包延迟的削减收益。
- **评测**：`README.md:410-483` 提供 CV3-Eval 多语种及跨语种 WER / 说话人相似度（SS）评测表与 RTX 4090 RTF 基准；仓内 `tests/regression_test.py` 仅用于功能回归校验。

## 取舍与局限

- **表现力与发音可控性突出，但句内流式缺失制约低延迟交互**：音色-情感正交控制与带保护的 `<字|拼音>` 纠音前端在开源中文 TTS 中完成度极高；但默认 `num_beams=3` 束搜索叠加整段 25 步 CFM 扩散，使首包延迟与输入句长线性正相关，不适合直接承接长句输出。
- **流式加速后端与最新模型版本脱节**：唯一支持句内分块流式的 TensorRT 后端停留在 2.0（50 Hz 码率，`MAX_BATCH_SIZE=1`），尚未跟进 2.5 的 25 Hz 架构。
- **商业授权边界需法务核验**：`LICENSE` 文本采用的 bilibili Model Use License 对超大规模商业主体（关联方月活 > 1 亿或年营收 > 10 亿元人民币）设有单独授权门槛，且严禁将合成音频用于蒸馏或训练其他 AI 模型；协议正文中引用的模型标识仍写为 `"bilibili indextts2"`，大规模商业落地前需确认版本适用条款。

## 相关

- 机制页：[首音优化](../../03-mechanisms/first-audio.md)、[打断与截断](../../03-mechanisms/interruption.md)、[评测](../../03-mechanisms/evaluation.md)
- 对比页：[模型对比矩阵](../../05-comparison/model-matrix.md)
