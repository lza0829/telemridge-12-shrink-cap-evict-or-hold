<template>
  <div>
    <div class="page-head">
      <div>
        <h1>对读脊</h1>
        <p>投影文案与水位读实测同屏对读；缩容听法与深度/上限关系两边一致。</p>
      </div>
      <button class="secondary" @click="load">刷新</button>
    </div>
    <div class="panel" v-if="data">
      <p><strong>投影</strong></p>
      <p class="mono projection">{{ data.projection?.projection }}</p>
      <p style="margin-top: 1rem"><strong>水位实测</strong></p>
      <p class="mono">
        深度={{ data.watermark.depth }} / 上限={{ data.watermark.buffer_cap }} · 软={{
          data.watermark.soft_water
        }}
        · 硬={{ data.watermark.hard_water }} · 背压={{ data.watermark.backpressure }} · 缩容听法={{
          data.watermark.shrink_mode
        }}
      </p>
      <p>
        深度对上限：
        <span class="tag" :class="data.watermark.depth > data.watermark.buffer_cap ? 'bad' : 'ok'">
          {{
            data.watermark.depth > data.watermark.buffer_cap
              ? `深度 ${data.watermark.depth} 仍高于上限 ${data.watermark.buffer_cap}（钉住现深，未削深）`
              : `深度 ${data.watermark.depth} 已在上限 ${data.watermark.buffer_cap} 内`
          }}
        </span>
      </p>
      <p v-if="data.last_shrink" class="mono shrink-read">
        最近缩容：{{ data.last_shrink.mode }} / {{ data.last_shrink.action }} · 上限
        {{ data.last_shrink.old_cap }}→{{ data.last_shrink.new_cap }} · 深度
        {{ data.last_shrink.pre_depth }}→{{ data.last_shrink.post_depth }} · 抛
        {{ data.last_shrink.dropped_count }} 条
        <template v-if="data.last_shrink.drop_seqs"> · 序 {{ data.last_shrink.drop_seqs }}</template>
      </p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";
const data = ref(null);
async function load() {
  data.value = await api.get("/对读脊");
}
onMounted(load);
</script>

<style scoped>
.projection {
  white-space: pre-wrap;
  word-break: break-all;
  background: #eef4f0;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 0.7rem 0.8rem;
}
.shrink-read {
  font-size: 0.84rem;
  color: var(--teal-2);
}
</style>
