<template>
  <div>
    <div class="page-head">
      <div>
        <h1>水位读</h1>
        <p>当前缓冲深度相对软硬水位与缓冲上限；上限下调后的缩容处置与抛痕同屏可核。</p>
      </div>
      <button class="secondary" @click="load">刷新</button>
    </div>
    <div class="hero-strip" v-if="w">
      <div class="stat"><b>{{ w.depth }}</b><span>当前深度</span></div>
      <div class="stat"><b>{{ w.buffer_cap }}</b><span>缓冲上限</span></div>
      <div class="stat"><b>{{ w.soft_water }}</b><span>软水位</span></div>
      <div class="stat"><b>{{ w.hard_water }}</b><span>硬水位</span></div>
      <div class="stat"><b class="mode-num">{{ w.shrink_mode || "—" }}</b><span>缩容处置听法</span></div>
    </div>
    <div class="panel" v-if="w">
      <p>
        软水位：
        <span class="tag" :class="w.over_soft ? 'warn' : 'ok'">{{ w.over_soft ? "已过" : "未过" }}</span>
        硬水位：
        <span class="tag" :class="w.over_hard ? 'bad' : 'ok'">{{ w.over_hard ? "已过" : "未过" }}</span>
        深度对缓冲上限：
        <span class="tag" :class="w.over_cap ? 'bad' : 'ok'">
          {{ w.over_cap ? `高于上限 ${w.depth - w.buffer_cap}（钉住现深可暂时超高）` : `在上限内（余位 ${w.cap_slack}）` }}
        </span>
      </p>
      <p class="msg">
        策略页上限数字：<strong class="mono">{{ w.buffer_cap }}</strong>
        与本页上限旁读同值；缓冲上限与硬水位（{{ w.hard_water }}）是两个数，改上限不动硬水位。
      </p>
    </div>

    <div class="panel" v-if="w && w.last_shrink">
      <div class="trace-head">
        <h2>最近缩容痕</h2>
        <span class="mono trace-at">{{ w.last_shrink.at }}</span>
      </div>
      <p class="trace-line">
        听法：
        <span class="tag" :class="w.last_shrink.mode === '立刻抛多余' ? 'bad' : 'warn'">{{
          w.last_shrink.mode
        }}</span>
        处置：<strong>{{ w.last_shrink.action }}</strong>
        · 旧上限 <strong class="mono">{{ w.last_shrink.old_cap }}</strong>
        → 新上限 <strong class="mono">{{ w.last_shrink.new_cap }}</strong>
        · 缩容前深度 <strong class="mono">{{ w.last_shrink.pre_depth }}</strong>
        → 缩容后深度 <strong class="mono">{{ w.last_shrink.post_depth }}</strong>
        · 抛痕 <strong :class="w.last_shrink.dropped_count ? 'trace-bad' : 'trace-ok'">{{
          w.last_shrink.dropped_count
        }}</strong>
        条
      </p>
      <div v-if="w.last_shrink.dropped_rows.length" class="trace-rows">
        <table>
          <thead>
            <tr>
              <th>被抛行序</th>
              <th>端</th>
              <th>载荷</th>
              <th>离缓态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in w.last_shrink.dropped_rows" :key="r.id">
              <td class="mono">{{ r.seq }}（id {{ r.id }}）</td>
              <td>{{ r.device_name }}</td>
              <td>{{ r.payload }}</td>
              <td><span class="tag bad">丢弃 · 缩容抛余</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="msg">本次缩容没有抛行：{{ w.last_shrink.detail }}</p>
    </div>

    <div class="panel" v-if="traces.length">
      <div class="trace-head"><h2>缩容处置记录</h2></div>
      <table>
        <thead>
          <tr>
            <th>时间</th>
            <th>听法</th>
            <th>处置</th>
            <th>旧上限→新上限</th>
            <th>缩容前→后深度</th>
            <th>抛条</th>
            <th>被抛序</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in traces" :key="t.id">
            <td class="mono">{{ t.at }}</td>
            <td>{{ t.mode }}</td>
            <td><span class="tag" :class="t.action === '抛余' ? 'bad' : t.action === '钉住' ? 'warn' : 'ok'">{{ t.action }}</span></td>
            <td class="mono">{{ t.old_cap }}→{{ t.new_cap }}</td>
            <td class="mono">{{ t.pre_depth }}→{{ t.post_depth }}</td>
            <td>{{ t.dropped_count }}</td>
            <td class="mono trace-seqs">{{ t.drop_seqs || "—" }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";
const w = ref(null);
const traces = ref([]);
async function load() {
  w.value = await api.get("/水位读");
  traces.value = await api.get("/缩容痕");
}
onMounted(load);
</script>
