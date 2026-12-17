<script setup>
import { computed, reactive, ref } from "vue";
import { PRESETS, computeBudget, buildCliCommand } from "./budget.mjs";

const activePreset = ref("cascade-naive");
const skipRegen = ref(false);
const copied = ref(false);

const form = reactive({ ...PRESETS["cascade-naive"] });

function selectPreset(key) {
  activePreset.value = key;
  Object.assign(form, PRESETS[key]);
}

const result = computed(() => computeBudget(form, { skipRegen: skipRegen.value }));
const maxScale = computed(() =>
  Math.max(3.6, result.value.normalContent || 0, result.value.toolContent || 0)
);
const cliCmd = computed(() => buildCliCommand(form));

const sliders = computed(() => {
  const base = [
    { key: "endpoint", label: "判停等待 (endpoint)", min: 0, max: 1.5, step: 0.01, hint: "开放麦静音/语义判停；按键松开=0" },
    { key: "asr", label: "ASR 定稿残余", min: 0, max: 1.0, step: 0.01, hint: "判停后等最终转写；半级联=0" },
    {
      key: "llm",
      label: form.link === "s2s" ? "S2S 首个音频块" : "LLM 首 token (TTFT)",
      min: 0.05,
      max: 1.8,
      step: 0.01,
      hint: "注意关闭推理模型 thinking 模式",
    },
  ];
  if (form.link !== "s2s") {
    base.push(
      { key: "chunk", label: "攒首段 (切句缓冲)", min: 0, max: 0.8, step: 0.01, hint: "首短语切分 vs 等完整句号" },
      { key: "tts", label: "TTS 首包延迟", min: 0.05, max: 1.2, step: 0.01, hint: "连接预热 + 流式合成首帧 PCM" }
    );
  }
  base.push(
    { key: "net", label: "下行传输 + 播放启动", min: 0.02, max: 0.6, step: 0.01, hint: "网关分帧 + 设备抖动缓冲" },
    { key: "tool_decide", label: "工具回合：决定调工具", min: 0.1, max: 1.5, step: 0.01, hint: "输出完整 function_call JSON 参数耗时" },
    { key: "tool_exec", label: "工具回合：工具执行", min: 0.01, max: 1.5, step: 0.01, hint: "本地查询或外部 HTTP 接口耗时" },
    { key: "regen", label: "工具回合：回传再生成", min: 0.1, max: 2.0, step: 0.01, hint: "S2S 再生成通常需 ~1.0s+" },
    { key: "cue", label: "本地提示语首音 (Cue)", min: 0, max: 0.5, step: 0.01, hint: "0=不播提示语；>0 先播“我查一下”" }
  );
  return base;
});

function pct(val) {
  return `${Math.min(100, Math.max(0.8, (val / maxScale.value) * 100)).toFixed(1)}%`;
}

function toneClass(sec) {
  if (sec <= 1.2) return "good";
  if (sec <= 2.0) return "warn";
  return "bad";
}

async function copyCli() {
  if (typeof navigator !== "undefined" && navigator.clipboard) {
    await navigator.clipboard.writeText(cliCmd.value);
    copied.value = true;
    setTimeout(() => {
      copied.value = false;
    }, 1500);
  }
}
</script>

<template>
  <div class="calc-card">
    <div class="preset-bar">
      <button
        v-for="(item, key) in PRESETS"
        :key="key"
        type="button"
        class="preset-btn"
        :class="{ active: activePreset === key }"
        @click="selectPreset(key)"
      >
        {{ item.label }}
      </button>
    </div>

    <p class="preset-note">{{ form.note }}</p>

    <div class="kpi-grid">
      <div class="kpi-box" :class="toneClass(result.normalSound)">
        <div class="kpi-label">普通回合 · 有声音首音</div>
        <div class="kpi-val">{{ result.normalSound.toFixed(2) }} s</div>
      </div>
      <div class="kpi-box" :class="toneClass(result.normalContent)">
        <div class="kpi-label">普通回合 · 有内容首音</div>
        <div class="kpi-val">{{ result.normalContent.toFixed(2) }} s</div>
      </div>
      <div class="kpi-box" :class="toneClass(result.toolSound ?? 0)">
        <div class="kpi-label">工具回合 · 有声音首音</div>
        <div class="kpi-val">{{ result.toolSound != null ? `${result.toolSound.toFixed(2)} s` : "-" }}</div>
      </div>
      <div class="kpi-box" :class="toneClass(result.toolContent ?? 0)">
        <div class="kpi-label">工具回合 · 有内容首音</div>
        <div class="kpi-val">{{ result.toolContent != null ? `${result.toolContent.toFixed(2)} s` : "-" }}</div>
      </div>
    </div>

    <div class="bars-section">
      <div class="bar-group">
        <div class="bar-title">
          <strong>普通回合时间拆解</strong>
          <span>累计 {{ result.normalContent.toFixed(2) }} s（标尺上限 {{ maxScale.toFixed(1) }} s）</span>
        </div>
        <div class="stacked-bar">
          <div
            v-for="r in result.rows.filter((x) => x.duration > 0)"
            :key="r.key"
            class="seg"
            :style="{ width: pct(r.duration), background: r.color }"
            :title="`${r.label}: +${r.duration.toFixed(2)}s (累计 ${r.cumulative.toFixed(2)}s)`"
          >
            <span v-if="r.duration >= 0.18">{{ r.label.split(" ")[0] }} {{ r.duration.toFixed(2) }}s</span>
          </div>
        </div>
      </div>

      <div v-if="result.toolRows" class="bar-group">
        <div class="bar-title">
          <strong>工具回合时间拆解</strong>
          <label class="toggle-regen">
            <input v-model="skipRegen" type="checkbox" />
            启用「静默收口 + 本地模板 TTS 直念」（跳过模型再生成）
          </label>
        </div>
        <div class="stacked-bar">
          <div
            v-for="r in result.toolRows.filter((x) => x.duration > 0)"
            :key="r.key"
            class="seg"
            :style="{ width: pct(r.duration), background: r.color }"
            :title="`${r.label}: +${r.duration.toFixed(2)}s (累计 ${r.cumulative.toFixed(2)}s)`"
          >
            <span v-if="r.duration >= 0.18">{{ r.label.split(" ")[0] }} {{ r.duration.toFixed(2) }}s</span>
          </div>
        </div>
      </div>
    </div>

    <div class="controls-header">
      <label>
        链路形态：
        <select v-model="form.link">
          <option value="cascade">级联 (Cascade: STT → LLM → TTS)</option>
          <option value="half-cascade">半级联 (Half-Cascade: AudioLLM → TTS)</option>
          <option value="s2s">端到端语音 (S2S Realtime)</option>
        </select>
      </label>
    </div>

    <div class="sliders-grid">
      <div v-for="s in sliders" :key="s.key" class="slider-item">
        <div class="slider-top">
          <span>{{ s.label }}</span>
          <code>{{ Number(form[s.key] ?? 0).toFixed(2) }} s</code>
        </div>
        <input
          v-model.number="form[s.key]"
          type="range"
          :min="s.min"
          :max="s.max"
          :step="s.step"
        />
        <small>{{ s.hint }}</small>
      </div>
    </div>

    <div class="cli-box">
      <code>{{ cliCmd }}</code>
      <button type="button" class="copy-btn" @click="copyCli">
        {{ copied ? "已复制" : "复制 CLI 命令" }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.calc-card {
  border: 1px solid var(--vp-c-divider);
  border-radius: 10px;
  padding: 18px;
  background: var(--vp-c-bg-soft);
  margin: 16px 0 24px;
}
.preset-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.preset-btn {
  padding: 6px 12px;
  border-radius: 6px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}
.preset-btn.active {
  background: var(--vp-c-brand-1);
  color: #fff;
  border-color: var(--vp-c-brand-1);
}
.preset-note {
  margin: 10px 0 14px;
  font-size: 13px;
  color: var(--vp-c-text-2);
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
  margin-bottom: 16px;
}
.kpi-box {
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
}
.kpi-box.good { border-left: 4px solid #10b981; }
.kpi-box.warn { border-left: 4px solid #f59e0b; }
.kpi-box.bad { border-left: 4px solid #ef4444; }
.kpi-label { font-size: 12px; color: var(--vp-c-text-2); }
.kpi-val { font-size: 22px; font-weight: 700; font-family: var(--vp-font-family-mono); margin-top: 2px; }
.bars-section { display: flex; flex-direction: column; gap: 14px; margin-bottom: 18px; }
.bar-title { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; margin-bottom: 6px; }
.toggle-regen { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; cursor: pointer; color: var(--vp-c-brand-1); font-weight: 600; }
.stacked-bar {
  display: flex;
  width: 100%;
  height: 28px;
  background: var(--vp-c-bg);
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid var(--vp-c-divider);
}
.seg {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  border-right: 1px solid rgba(255,255,255,0.25);
  transition: width 0.15s ease;
}
.controls-header { margin-bottom: 12px; font-size: 13px; }
.controls-header select {
  padding: 4px 8px;
  border-radius: 5px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
}
.sliders-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: 12px;
}
.slider-item {
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
  border-radius: 7px;
  padding: 9px 11px;
}
.slider-top { display: flex; justify-content: space-between; font-size: 12.5px; font-weight: 600; margin-bottom: 4px; }
.slider-item input[type="range"] { width: 100%; }
.slider-item small { display: block; font-size: 11.5px; color: var(--vp-c-text-2); margin-top: 2px; }
.cli-box {
  margin-top: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-radius: 6px;
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
}
.cli-box code { font-size: 11.5px; overflow-x: auto; white-space: nowrap; }
.copy-btn {
  flex-shrink: 0;
  padding: 4px 10px;
  font-size: 12px;
  border-radius: 5px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg-soft);
  cursor: pointer;
}
</style>
