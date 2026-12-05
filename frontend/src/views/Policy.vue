<template>
  <div>
    <div class="page-head">
      <div>
        <h1>策略页</h1>
        <p>缓冲上限、软硬水位、补传窗秒、冻结总开关，以及上限下调时的缩容处置听法。</p>
      </div>
      <button class="secondary" @click="load">刷新</button>
    </div>
    <div class="panel" v-if="form">
      <div class="row">
        <label>缓冲上限<input v-model.number="form.buffer_cap" type="number" min="1" /></label>
        <label>软水位<input v-model.number="form.soft_water" type="number" min="1" /></label>
        <label>硬水位<input v-model.number="form.hard_water" type="number" min="1" /></label>
        <label>补传窗秒<input v-model.number="form.replay_window_sec" type="number" min="0" /></label>
        <label
          >冻结
          <select v-model="form.frozen">
            <option>否</option>
            <option>是</option>
          </select>
        </label>
        <button @click="save">保存策略</button>
      </div>

      <div class="shrink-block">
        <div class="shrink-head">
          <span class="shrink-title">缩容处置听法</span>
          <span class="shrink-hint">
            缓冲上限调到低于当前深度并保存后，按这一档处置多出的行；上限数字框本身不决定缩容。
          </span>
        </div>
        <div class="shrink-switch" role="radiogroup" aria-label="缩容处置听法">
          <label
            v-for="opt in shrinkOptions"
            :key="opt.value"
            class="shrink-option"
            :class="{ active: form.shrink_mode === opt.value }"
          >
            <input
              type="radio"
              name="shrink_mode"
              :value="opt.value"
              v-model="form.shrink_mode"
            />
            <span class="shrink-option-body">
              <span class="shrink-option-label">{{ opt.label }}</span>
              <span class="shrink-option-desc">{{ opt.desc }}</span>
            </span>
          </label>
        </div>
        <p class="msg">
          当前听法：
          <span class="tag" :class="form.shrink_mode === '立刻抛多余' ? 'bad' : 'warn'">{{
            form.shrink_mode || "未设置"
          }}</span>
          <span v-if="lastShrink" class="shrink-last">
            最近缩容：{{ lastShrink.action }} · 上限 {{ lastShrink.old_cap }}→{{
              lastShrink.new_cap
            }}
            · 深度 {{ lastShrink.pre_depth }}→{{ lastShrink.post_depth }} · 抛
            {{ lastShrink.dropped_count }} 条
          </span>
        </p>
      </div>

      <p class="msg" :class="{ err }">{{ msg }}</p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "../api";

const shrinkOptions = [
  {
    value: "立刻抛多余",
    label: "立刻抛多余",
    desc: "新上限钉死后，立即把超出新上限的行标记为丢弃并留下可核序痕，深度降到新上限内；之后新入缓按新上限记账。",
  },
  {
    value: "钉住现深",
    label: "钉住现深",
    desc: "保存新上限时保留现有深度，缩容当下不抛任何行，深度可暂时高于新上限；只有回执、急抛等别的入口才能降深度。",
  },
];

const form = reactive({});
const msg = ref("");
const err = ref(false);
const lastShrink = ref(null);

async function load() {
  const pol = await api.get("/策略页");
  Object.assign(form, pol);
  if (!form.shrink_mode) form.shrink_mode = "钉住现深";
  const w = await api.get("/水位读");
  lastShrink.value = w.last_shrink || null;
}

function shrinkSummary(shrink) {
  if (!shrink) return "策略已保存";
  if (shrink.action === "抛余") {
    return `策略已保存：按「立刻抛多余」缩容，深度 ${shrink.pre_depth}→${shrink.post_depth}（新上限 ${shrink.new_cap}），抛掉 ${shrink.dropped_count} 条，序痕可在水位读/入缓条核对`;
  }
  if (shrink.action === "钉住") {
    return `策略已保存：按「钉住现深」保留深度 ${shrink.pre_depth}，当前仍高于新上限 ${shrink.new_cap}，缩容未抛行`;
  }
  return `策略已保存：新上限 ${shrink.new_cap} 不低于当前深度 ${shrink.pre_depth}，深度与成员不变`;
}

async function save() {
  err.value = false;
  msg.value = "";
  try {
    const r = await api.post("/策略页", {
      buffer_cap: form.buffer_cap,
      soft_water: form.soft_water,
      hard_water: form.hard_water,
      replay_window_sec: form.replay_window_sec,
      frozen: form.frozen,
      shrink_mode: form.shrink_mode,
    });
    Object.assign(form, r);
    msg.value = shrinkSummary(r.shrink);
    await load();
    // load() 会用服务器回读覆盖表单与最近缩容痕；成功提示保留本次处置结论
    msg.value = shrinkSummary(r.shrink);
  } catch (e) {
    err.value = true;
    msg.value = `保存失败，已恢复为服务器上的原策略：${String(e.message || e)}`;
    // 保存没成：上限数字与听法都回到调之前的持久化值，深度账不受影响
    try {
      await load();
    } catch {
      /* 忽略回读失败 */
    }
  }
}
onMounted(load);
</script>
