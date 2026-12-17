// Pure first-audio latency budget model mirroring skills/voice-agent-handbook/scripts/latency_budget.py

export const PRESETS = {
  "cascade-naive": {
    label: "级联 · 朴素实现（开放麦）",
    link: "cascade",
    endpoint: 0.8,
    asr: 0.4,
    llm: 0.8,
    chunk: 0.5,
    tts: 0.8,
    net: 0.3,
    tool_decide: 0.85,
    tool_exec: 0.08,
    regen: 0.9,
    cue: 0.0,
    local_tts: 0.8,
    note: "固定静音超时 800ms、等整句转写、等整句切分、TTS 整句合成且无预热（手册推算 3.60 s）",
  },
  "cascade-optimized": {
    label: "级联 · 全链路优化（开放麦）",
    link: "cascade",
    endpoint: 0.35,
    asr: 0.0,
    llm: 0.3,
    chunk: 0.1,
    tts: 0.25,
    net: 0.08,
    tool_decide: 0.35,
    tool_exec: 0.05,
    regen: 0.35,
    cue: 0.08,
    local_tts: 0.25,
    note: "语义判停 + 流式 STT 预热 + 关闭思考模式 + 短首段 + 双向流式 TTS 预热（手册推算 1.08 s）",
  },
  "cascade-button": {
    label: "级联 · 按键说话（PTT 实测基线）",
    link: "cascade",
    endpoint: 0.0,
    asr: 0.37,
    llm: 0.5,
    chunk: 0.1,
    tts: 0.25,
    net: 0.1,
    tool_decide: 0.48,
    tool_exec: 0.05,
    regen: 0.55,
    cue: 0.08,
    local_tts: 0.25,
    note: "按键松开起算（endpoint=0），实践笔记有内容首音 P50 约 1.32–1.40 s",
  },
  "half-cascade-button": {
    label: "半级联 · 音频理解直出文本 + TTS",
    link: "half-cascade",
    endpoint: 0.0,
    asr: 0.0,
    llm: 0.56,
    chunk: 0.05,
    tts: 0.25,
    net: 0.1,
    tool_decide: 0.52,
    tool_exec: 0.05,
    regen: 0.45,
    cue: 0.08,
    local_tts: 0.25,
    note: "省去独立 ASR 定稿等待，保留出声前文本护栏；目标首音 ≤ 1.10 s（0.96 s）",
  },
  "s2s-button": {
    label: "端到端 S2S · 按键实测（普通快 / 工具慢）",
    link: "s2s",
    endpoint: 0.0,
    asr: 0.37,
    llm: 0.33,
    chunk: 0.0,
    tts: 0.0,
    net: 0.22,
    tool_decide: 0.43,
    tool_exec: 0.05,
    regen: 1.03,
    cue: 0.07,
    local_tts: 0.25,
    note: "实践笔记实测：普通回合 0.92 s，但工具回合回传再生成高达 2.10 s；开启「本地直念收口」可立省约 0.78 s",
  },
};

const round3 = (n) => Math.round(n * 1000) / 1000;

/**
 * Compute first-audio budget for normal and tool turns.
 * Matches latency_budget.py `budget(p)` when `skipRegen` is false.
 */
export function computeBudget(p, { skipRegen = false } = {}) {
  const link = p.link || "cascade";
  const endpoint = Number(p.endpoint ?? 0);
  const asr = Number(p.asr ?? 0);
  const llm = Number(p.llm ?? 0);
  const chunk = Number(p.chunk ?? 0);
  const tts = Number(p.tts ?? 0);
  const net = Number(p.net ?? 0);

  const rows = [];
  let t = 0;
  t = round3(t + endpoint);
  rows.push({ key: "endpoint", label: "判停 (endpoint)", duration: endpoint, cumulative: t, color: "#64748b" });

  t = round3(t + asr);
  rows.push({ key: "asr", label: "ASR 定稿残余", duration: asr, cumulative: t, color: "#0891b2" });

  const listenEnd = t;
  t = round3(t + llm);
  rows.push({
    key: "llm",
    label: link === "s2s" ? "模型首个音频块" : "LLM 首 token",
    duration: llm,
    cumulative: t,
    color: "#2563eb",
  });

  if (link !== "s2s") {
    t = round3(t + chunk);
    rows.push({ key: "chunk", label: "攒首段 (切句)", duration: chunk, cumulative: t, color: "#4f46e5" });
    t = round3(t + tts);
    rows.push({ key: "tts", label: "TTS 首包", duration: tts, cumulative: t, color: "#7c3aed" });
  }

  t = round3(t + net);
  rows.push({ key: "net", label: "下行 + 播放启动", duration: net, cumulative: t, color: "#059669" });

  const normalContent = t;
  const normalSound = t;

  let toolRows = null;
  let toolSound = null;
  let toolContent = null;

  const hasTool =
    p.tool_decide !== undefined || p.tool_exec !== undefined || p.regen !== undefined;

  if (hasTool) {
    const td = Number(p.tool_decide ?? 0);
    const te = Number(p.tool_exec ?? 0);
    const rg = Number(p.regen ?? 0);
    const cue = Number(p.cue ?? 0);
    const localTts = Number(p.local_tts ?? (tts > 0 ? tts : 0.25));

    const decideAt = round3(listenEnd + td);
    const execEnd = round3(decideAt + te);

    let postExecDuration;
    let postExecLabel;
    if (skipRegen) {
      postExecDuration = localTts;
      postExecLabel = "静默收口 + 本地模板 TTS 直念";
    } else {
      postExecDuration = round3(rg + (link === "s2s" ? 0 : tts));
      postExecLabel = link === "s2s" ? "结果回传 → S2S 再生成" : "结果回传 → 再生成 → TTS";
    }

    const beforeNet = round3(execEnd + postExecDuration);
    toolContent = round3(beforeNet + net);
    toolSound = cue > 0 ? round3(decideAt + cue) : toolContent;

    toolRows = [
      { key: "listen", label: "判停 + ASR 残余", duration: listenEnd, cumulative: listenEnd, color: "#64748b" },
      { key: "tool_decide", label: "模型决定调工具", duration: td, cumulative: decideAt, color: "#2563eb" },
      { key: "tool_exec", label: "工具执行", duration: te, cumulative: execEnd, color: "#d97706" },
      { key: "post_exec", label: postExecLabel, duration: postExecDuration, cumulative: beforeNet, color: "#7c3aed" },
      { key: "net", label: "下行 + 播放启动", duration: net, cumulative: toolContent, color: "#059669" },
    ];
  }

  return {
    normalSound,
    normalContent,
    toolSound,
    toolContent,
    rows,
    toolRows,
  };
}

export function buildCliCommand(p) {
  const parts = [
    "python3 skills/voice-agent-handbook/scripts/latency_budget.py",
    `--link ${p.link}`,
    `--endpoint ${Number(p.endpoint ?? 0).toFixed(2)}`,
    `--asr ${Number(p.asr ?? 0).toFixed(2)}`,
    `--llm ${Number(p.llm ?? 0).toFixed(2)}`,
  ];
  if (p.link !== "s2s") {
    parts.push(`--chunk ${Number(p.chunk ?? 0).toFixed(2)}`);
    parts.push(`--tts ${Number(p.tts ?? 0).toFixed(2)}`);
  }
  parts.push(`--net ${Number(p.net ?? 0).toFixed(2)}`);
  if (p.tool_decide !== undefined) {
    parts.push(`--tool-decide ${Number(p.tool_decide ?? 0).toFixed(2)}`);
    parts.push(`--tool-exec ${Number(p.tool_exec ?? 0).toFixed(2)}`);
    parts.push(`--regen ${Number(p.regen ?? 0).toFixed(2)}`);
    parts.push(`--cue ${Number(p.cue ?? 0).toFixed(2)}`);
  }
  return parts.join(" ");
}
