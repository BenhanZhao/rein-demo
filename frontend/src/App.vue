<template>
  <div class="app-shell">
    <aside class="side-rail" aria-label="主导航">
      <div class="brand-block">
        <div class="brand-mark">R</div>
        <div>
          <strong>REIN</strong>
          <span>勒马</span>
        </div>
      </div>

      <nav class="nav-list">
        <button :class="{ active: activeView === 'live' }" @click="activeView = 'live'">
          <el-icon><Monitor /></el-icon><span>实时态势</span>
        </button>
        <button :class="{ active: activeView === 'events' }" @click="openEvents">
          <el-icon><Clock /></el-icon><span>事件记录</span>
        </button>
        <button :class="{ active: activeView === 'rules' }" @click="activeView = 'rules'">
          <el-icon><Setting /></el-icon><span>规则配置</span>
        </button>
      </nav>

      <div class="rail-health">
        <span :class="['health-dot', wsConnected ? 'online' : 'offline']"></span>
        <span>{{ wsConnected ? '实时连接' : '连接中断' }}</span>
      </div>
    </aside>

    <main class="main-area">
      <header class="top-bar">
        <div>
          <p class="eyebrow">下穿隧道内涝封控决策助手</p>
          <h1>{{ snapshot.tunnel_id || 'REIN Demo Tunnel' }}</h1>
        </div>
        <div class="top-meta">
          <span><el-icon><Connection /></el-icon>{{ snapshot.device.online ? '水位设备在线' : '水位设备离线' }}</span>
          <span><el-icon><VideoCamera /></el-icon>{{ videoStatusLabel }}</span>
          <time>{{ currentClock }}</time>
        </div>
      </header>

      <div v-if="activeView === 'live'" class="view-content live-view">
        <section :class="['decision-banner', stateTone]">
          <div class="decision-state">
            <span class="banner-label">当前状态</span>
            <strong>{{ stateLabel }}</strong>
            <span>{{ actionLabel }}</span>
          </div>
          <div class="summary-metric">
            <span>当前水位</span>
            <strong>{{ numberOrDash(snapshot.water.level_mm, 1) }}<small> mm</small></strong>
          </div>
          <div class="summary-metric">
            <span>上涨速度</span>
            <strong>{{ numberOrDash(snapshot.water.rise_rate_mm_min, 1) }}<small> mm/min</small></strong>
          </div>
          <div class="summary-metric">
            <span>到达封闭线</span>
            <strong>{{ etaText }}</strong>
          </div>
          <div class="summary-metric">
            <span>剩余车辆</span>
            <strong>{{ snapshot.video.vehicle_count ?? '-' }}<small> 辆</small></strong>
          </div>
          <div class="quality-block">
            <span>数据质量</span>
            <b :class="`quality-${snapshot.decision.data_quality.toLowerCase()}`">{{ snapshot.decision.data_quality }}级</b>
          </div>
        </section>

        <div class="workspace-grid">
          <section class="panel video-panel">
            <header class="panel-header">
              <div>
                <h2>隧道实时视频</h2>
                <span>车辆跟踪 {{ snapshot.video.track_ids.length }} 个活动目标</span>
              </div>
              <span :class="['status-chip', videoReady ? 'ok' : 'muted']">
                {{ videoStatusLabel }}
              </span>
            </header>
            <div class="video-stage">
              <img
                v-if="videoReady && !videoFailed"
                :src="videoStreamUrl"
                alt="隧道实时目标检测画面"
                @error="videoFailed = true"
              />
              <div v-else class="video-placeholder">
                <el-icon><VideoCamera /></el-icon>
                <strong>{{ snapshot.video.status === 'simulated' ? '车辆数据模拟中' : videoStatusLabel }}</strong>
                <span>剩余车辆 {{ snapshot.video.vehicle_count ?? '-' }} 辆</span>
              </div>
              <div class="vehicle-counter">
                <el-icon><Van /></el-icon>
                <span>隧道内</span>
                <strong>{{ snapshot.video.vehicle_count ?? '-' }}</strong>
              </div>
            </div>
          </section>

          <section class="panel evidence-panel">
            <header class="panel-header">
              <div>
                <h2>封控证据</h2>
                <span>{{ snapshot.decision.rule_code }}</span>
              </div>
              <span :class="['gate-chip', snapshot.gate.state.toLowerCase()]">
                {{ snapshot.gate.state === 'CLOSED' ? '道闸已关闭' : '道闸开启' }}
              </span>
            </header>

            <ol class="evidence-list">
              <li v-for="item in snapshot.decision.evidence" :key="item">
                <el-icon><Aim /></el-icon><span>{{ item }}</span>
              </li>
            </ol>

            <div class="action-grid">
              <el-tooltip content="确认隧道已清空并下发落闸命令" placement="top">
                <button class="action-button danger" @click="executeAction('CONFIRM_CLOSE')">
                  <el-icon><Lock /></el-icon><span>确认封闭</span>
                </button>
              </el-tooltip>
              <button class="action-button warning" @click="executeAction('LIMIT_AND_VERIFY')">
                <el-icon><Warning /></el-icon><span>限行核查</span>
              </button>
              <button class="action-button neutral" @click="executeAction('REJECT_CLOSE')">
                <el-icon><DocumentChecked /></el-icon><span>暂不封闭</span>
              </button>
              <button class="action-button success" @click="executeAction('CONFIRM_REOPEN')">
                <el-icon><Unlock /></el-icon><span>确认解封</span>
              </button>
            </div>
          </section>
        </div>

        <section class="panel demo-console">
          <header class="panel-header compact">
            <div>
              <h2>演示控制台</h2>
              <span>软件联调输入</span>
            </div>
            <span class="status-chip demo">DEMO</span>
          </header>
          <div class="demo-controls">
            <label class="slider-field">
              <span>水位 <b>{{ demoWater }} mm</b></span>
              <el-slider v-model="demoWater" :min="0" :max="120" :step="1" />
            </label>
            <label class="stepper-field">
              <span>剩余车辆</span>
              <el-input-number v-model="demoVehicles" :min="0" :max="8" />
            </label>
            <button class="primary-command" :disabled="simulating" @click="runSimulation">
              <el-icon><Promotion /></el-icon><span>发送场景</span>
            </button>
          </div>
        </section>

        <div class="lower-grid">
          <section class="panel chart-panel">
            <header class="panel-header">
              <div>
                <h2>水位与趋势</h2>
                <span>最近 90 个采样点</span>
              </div>
              <el-icon class="header-icon"><DataLine /></el-icon>
            </header>
            <div ref="chartRef" class="water-chart"></div>
          </section>

          <section class="panel agent-panel">
            <header class="panel-header">
              <div>
                <h2>Agent 辅助研判</h2>
                <span>{{ agentSource }}</span>
              </div>
              <button class="icon-command" :disabled="analyzing" title="刷新 Agent 研判" @click="runAgent">
                <el-icon :class="{ spinning: analyzing }"><Refresh /></el-icon>
              </button>
            </header>
            <template v-if="snapshot.agent">
              <div class="agent-action">{{ actionName(snapshot.agent.recommended_action) }}</div>
              <p>{{ snapshot.agent.summary }}</p>
              <ul v-if="snapshot.agent.uncertainties.length" class="uncertainty-list">
                <li v-for="item in snapshot.agent.uncertainties" :key="item">{{ item }}</li>
              </ul>
            </template>
            <div v-else class="empty-agent">
              <el-icon><Cpu /></el-icon><span>{{ analyzing ? '正在生成研判' : '等待状态变化' }}</span>
            </div>
          </section>
        </div>
      </div>

      <div v-else-if="activeView === 'events'" class="view-content">
        <section class="panel events-panel">
          <header class="panel-header">
            <div>
              <h2>事件时间线</h2>
              <span>{{ events.length }} 条最近记录</span>
            </div>
            <button class="icon-command" title="刷新事件" @click="refreshEvents">
              <el-icon><Refresh /></el-icon>
            </button>
          </header>
          <div class="event-table-wrap">
            <table class="event-table">
              <thead><tr><th>时间</th><th>来源</th><th>事件</th><th>详情</th><th>状态</th></tr></thead>
              <tbody>
                <tr v-for="item in events" :key="item.id">
                  <td>{{ formatDateTime(item.created_at) }}</td>
                  <td><span :class="['event-type', item.type]">{{ eventTypeLabel(item.type) }}</span></td>
                  <td>{{ actionName(item.title) }}</td>
                  <td>{{ item.detail }}</td>
                  <td>{{ item.status }}</td>
                </tr>
                <tr v-if="!events.length"><td colspan="5" class="empty-row">暂无事件</td></tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <div v-else class="view-content">
        <section class="panel rules-panel">
          <header class="panel-header">
            <div>
              <h2>一隧一策规则</h2>
              <span>沙盘演示参数</span>
            </div>
            <span class="status-chip demo">DEMO RULE PACK</span>
          </header>
          <div class="rule-form">
            <label><span>关注水位</span><el-input-number v-model="ruleForm.watch_level_mm" :min="0" :max="5000" /><small>mm</small></label>
            <label><span>封闭水位</span><el-input-number v-model="ruleForm.close_level_mm" :min="0" :max="5000" /><small>mm</small></label>
            <label><span>解封水位</span><el-input-number v-model="ruleForm.reopen_level_mm" :min="0" :max="5000" /><small>mm</small></label>
            <label><span>快速上涨</span><el-input-number v-model="ruleForm.rapid_rise_mm_min" :min="0" :max="5000" /><small>mm/min</small></label>
            <label><span>提前封闭时间</span><el-input-number v-model="ruleForm.close_eta_seconds" :min="5" :max="3600" /><small>秒</small></label>
            <label><span>传感器超时</span><el-input-number v-model="ruleForm.sensor_stale_seconds" :min="1" :max="300" /><small>秒</small></label>
            <label><span>视频超时</span><el-input-number v-model="ruleForm.video_stale_seconds" :min="1" :max="300" /><small>秒</small></label>
          </div>
          <div class="rule-footer">
            <span>解封线必须低于关注线，关注线必须低于封闭线。</span>
            <button class="primary-command" :disabled="savingRules" @click="persistRules">
              <el-icon><CircleCheck /></el-icon><span>保存规则</span>
            </button>
          </div>
        </section>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import * as echarts from 'echarts';
import { ElMessage, ElMessageBox } from 'element-plus';
import {
  Aim,
  CircleCheck,
  Clock,
  Connection,
  Cpu,
  DataLine,
  DocumentChecked,
  Lock,
  Monitor,
  Promotion,
  Refresh,
  Setting,
  Unlock,
  Van,
  VideoCamera,
  Warning,
} from '@element-plus/icons-vue';
import {
  analyzeState,
  getEvents,
  getState,
  saveRules,
  sendOperatorAction,
  simulateTelemetry,
} from './api';
import type { EventItem, RuleConfig, Snapshot } from './types';

const emptyRules: RuleConfig = {
  watch_level_mm: 40,
  close_level_mm: 80,
  reopen_level_mm: 20,
  rapid_rise_mm_min: 30,
  close_eta_seconds: 60,
  sensor_stale_seconds: 5,
  video_stale_seconds: 4,
};

const snapshot = ref<Snapshot>({
  tunnel_id: 'rein-demo-tunnel',
  server_time: '',
  device: { device_id: null, sequence: null, uptime_ms: null, rssi: null, age_seconds: null, online: false },
  water: { level_mm: null, distance_mm: null, rise_rate_mm_min: 0, eta_seconds: null },
  video: { vehicle_count: null, track_ids: [], status: 'disabled', age_seconds: null },
  decision: { state: 'DATA_MISSING', action: 'CHECK_SENSOR', rule_code: 'NO_SENSOR_DATA', data_quality: 'C', evidence: [], version: 0 },
  gate: { state: 'OPEN' },
  rules: { ...emptyRules },
  agent: null,
});

const activeView = ref<'live' | 'events' | 'rules'>('live');
const wsConnected = ref(false);
const videoFailed = ref(false);
const videoStreamUrl = '/api/v1/video/stream.mjpeg';
const analyzing = ref(false);
const simulating = ref(false);
const savingRules = ref(false);
const events = ref<EventItem[]>([]);
const currentClock = ref('--:--:--');
const chartRef = ref<HTMLElement | null>(null);
const history = ref<Array<{ time: string; level: number; rate: number }>>([]);
const ruleForm = reactive<RuleConfig>({ ...emptyRules });
const demoWater = ref(10);
const demoVehicles = ref(3);

let chart: echarts.ECharts | null = null;
let socket: WebSocket | null = null;
let reconnectTimer: number | null = null;
let clockTimer: number | null = null;
let eventsTimer: number | null = null;
let lastHistorySequence: number | null = null;
let lastAnalyzedVersion = 0;
let rulesInitialized = false;

const stateLabels: Record<string, string> = {
  NORMAL: '正常通行',
  VERIFY: '限行核查',
  EVACUATE: '车辆疏散',
  CLOSE_RECOMMENDED: '建议封闭',
  CLOSED: '已封闭',
  REOPEN_CHECK: '解封核查',
  DATA_ERROR: '数据异常',
  DATA_MISSING: '等待数据',
};

const actionLabels: Record<string, string> = {
  KEEP_OPEN: '保持通行并持续监测',
  LIMIT_AND_VERIFY: '限行并派人核查',
  CLEAR_VEHICLES: '优先清空隧道内车辆',
  REQUEST_CLOSE: '请求值班人员确认封闭',
  KEEP_CLOSED: '保持封闭',
  VERIFY_REOPEN: '完成现场核查后解封',
  CHECK_SENSOR: '检查传感器与通信链路',
  CONFIRM_CLOSE: '确认封闭',
  CONFIRM_REOPEN: '确认解封',
  REJECT_CLOSE: '暂不封闭',
  decision: '系统决策',
};

const stateLabel = computed(() => stateLabels[snapshot.value.decision.state] || snapshot.value.decision.state);
const actionLabel = computed(() => actionLabels[snapshot.value.decision.action] || snapshot.value.decision.action);
const stateTone = computed(() => {
  if (['CLOSE_RECOMMENDED', 'EVACUATE', 'CLOSED'].includes(snapshot.value.decision.state)) return 'danger';
  if (['VERIFY', 'REOPEN_CHECK'].includes(snapshot.value.decision.state)) return 'warning';
  if (['DATA_ERROR', 'DATA_MISSING'].includes(snapshot.value.decision.state)) return 'muted';
  return 'normal';
});
const etaText = computed(() => snapshot.value.water.eta_seconds === null ? '--' : `${snapshot.value.water.eta_seconds} 秒`);
const videoReady = computed(() => ['online'].includes(snapshot.value.video.status));
const videoStatusLabel = computed(() => ({
  online: '视频在线',
  simulated: '视频模拟',
  disabled: '视频未启用',
  starting: '视频启动中',
  opening: '正在连接摄像头',
  model_missing: '缺少车辆模型',
  dependencies_missing: '缺少推理依赖',
  camera_error: '摄像头不可用',
  stream_error: '视频流异常',
  inference_error: '推理服务异常',
}[snapshot.value.video.status] || snapshot.value.video.status));
const agentSource = computed(() => snapshot.value.agent ? `${snapshot.value.agent.source} / ${snapshot.value.agent.model}` : '等待研判');

const numberOrDash = (value: number | null, digits = 0) => value === null ? '-' : value.toFixed(digits);
const actionName = (value: string) => actionLabels[value] || stateLabels[value] || value;
const eventTypeLabel = (type: EventItem['type']) => ({ decision: '规则', operator: '人工', agent: 'Agent' }[type]);
const formatDateTime = (value: string) => new Date(value).toLocaleString('zh-CN', { hour12: false });

const updateChart = () => {
  if (!chart) return;
  chart.setOption({
    animation: false,
    tooltip: { trigger: 'axis' },
    legend: { top: 4, right: 10, data: ['水位', '上涨速度'], textStyle: { color: '#5b6670' } },
    grid: { left: 50, right: 50, top: 46, bottom: 34 },
    xAxis: { type: 'category', boundaryGap: false, data: history.value.map((item) => item.time), axisLabel: { color: '#7a858f' } },
    yAxis: [
      { type: 'value', name: 'mm', min: 0, splitLine: { lineStyle: { color: '#e8ecee' } } },
      { type: 'value', name: 'mm/min', splitLine: { show: false } },
    ],
    series: [
      { name: '水位', type: 'line', smooth: true, showSymbol: false, data: history.value.map((item) => item.level), lineStyle: { width: 3, color: '#168a95' }, areaStyle: { color: 'rgba(22,138,149,0.10)' } },
      { name: '上涨速度', type: 'line', yAxisIndex: 1, smooth: true, showSymbol: false, data: history.value.map((item) => item.rate), lineStyle: { width: 2, color: '#d9892b' } },
    ],
  });
};

const applySnapshot = (next: Snapshot) => {
  snapshot.value = next;
  if (!rulesInitialized) {
    Object.assign(ruleForm, next.rules);
    rulesInitialized = true;
  }
  if (next.device.sequence !== null && next.device.sequence !== lastHistorySequence && next.water.level_mm !== null) {
    lastHistorySequence = next.device.sequence;
    history.value.push({
      time: new Date(next.server_time).toLocaleTimeString('zh-CN', { hour12: false }),
      level: Number(next.water.level_mm.toFixed(2)),
      rate: Number(next.water.rise_rate_mm_min.toFixed(2)),
    });
    if (history.value.length > 90) history.value.shift();
    updateChart();
  }
  if (next.video.status === 'online') videoFailed.value = false;
  if (next.decision.version > lastAnalyzedVersion && !analyzing.value) {
    lastAnalyzedVersion = next.decision.version;
    window.setTimeout(runAgent, 250);
  }
};

const connectSocket = () => {
  if (socket && socket.readyState <= WebSocket.OPEN) return;
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  socket = new WebSocket(`${protocol}//${window.location.host}/ws/live`);
  socket.onopen = () => { wsConnected.value = true; };
  socket.onmessage = (event) => applySnapshot(JSON.parse(event.data));
  socket.onerror = () => socket?.close();
  socket.onclose = () => {
    wsConnected.value = false;
    reconnectTimer = window.setTimeout(connectSocket, 1600);
  };
};

const runAgent = async () => {
  if (analyzing.value) return;
  analyzing.value = true;
  try {
    snapshot.value.agent = await analyzeState();
  } catch {
    ElMessage.error('Agent 研判请求失败');
  } finally {
    analyzing.value = false;
  }
};

const runSimulation = async () => {
  simulating.value = true;
  try {
    applySnapshot(await simulateTelemetry({
      water_level_mm: demoWater.value,
      vehicle_count: demoVehicles.value,
    }));
    ElMessage.success('场景数据已发送');
  } catch {
    ElMessage.error('场景发送失败');
  } finally {
    simulating.value = false;
  }
};

const executeAction = async (action: string) => {
  let reason = '';
  if (action === 'REJECT_CLOSE') {
    try {
      const result = await ElMessageBox.prompt('请填写暂不封闭的原因', '操作留痕', {
        confirmButtonText: '确认记录',
        cancelButtonText: '取消',
        inputValidator: (value) => Boolean(value?.trim()) || '必须填写原因',
      });
      reason = result.value;
    } catch {
      return;
    }
  }
  try {
    const result = await sendOperatorAction(action, reason);
    result.accepted ? ElMessage.success(result.message) : ElMessage.warning(result.message);
    applySnapshot(result.snapshot);
    await refreshEvents();
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '操作失败');
  }
};

const refreshEvents = async () => {
  try {
    events.value = await getEvents();
  } catch {
    ElMessage.error('事件记录加载失败');
  }
};
const openEvents = async () => { activeView.value = 'events'; await refreshEvents(); };

const persistRules = async () => {
  savingRules.value = true;
  try {
    applySnapshot(await saveRules({ ...ruleForm }));
    ElMessage.success('规则已保存');
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '规则保存失败');
  } finally {
    savingRules.value = false;
  }
};

const resizeChart = () => chart?.resize();

onMounted(async () => {
  currentClock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  clockTimer = window.setInterval(() => {
    currentClock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  }, 1000);
  try { applySnapshot(await getState()); } catch { /* WebSocket will retry. */ }
  connectSocket();
  await nextTick();
  if (chartRef.value) {
    chart = echarts.init(chartRef.value);
    updateChart();
  }
  window.addEventListener('resize', resizeChart);
  eventsTimer = window.setInterval(() => {
    if (activeView.value === 'events') refreshEvents();
  }, 5000);
});

watch(activeView, (view) => {
  if (view === 'live') nextTick(resizeChart);
});

onBeforeUnmount(() => {
  socket?.close();
  if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
  if (clockTimer !== null) window.clearInterval(clockTimer);
  if (eventsTimer !== null) window.clearInterval(eventsTimer);
  window.removeEventListener('resize', resizeChart);
  chart?.dispose();
});
</script>
