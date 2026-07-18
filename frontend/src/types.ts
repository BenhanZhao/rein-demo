export interface Snapshot {
  tunnel_id: string;
  server_time: string;
  device: {
    device_id: string | null;
    sequence: number | null;
    uptime_ms: number | null;
    rssi: number | null;
    age_seconds: number | null;
    online: boolean;
  };
  water: {
    level_mm: number | null;
    distance_mm: number | null;
    rise_rate_mm_min: number;
    eta_seconds: number | null;
  };
  video: {
    vehicle_count: number | null;
    track_ids: number[];
    status: string;
    age_seconds: number | null;
  };
  decision: {
    state: string;
    action: string;
    rule_code: string;
    data_quality: string;
    evidence: string[];
    version: number;
  };
  gate: { state: string };
  rules: RuleConfig;
  agent: AgentAdvice | null;
}

export interface RuleConfig {
  watch_level_mm: number;
  close_level_mm: number;
  reopen_level_mm: number;
  rapid_rise_mm_min: number;
  close_eta_seconds: number;
  sensor_stale_seconds: number;
  video_stale_seconds: number;
}

export interface AgentAdvice {
  recommended_action: string;
  summary: string;
  evidence: string[];
  uncertainties: string[];
  human_checklist: string[];
  source: string;
  model: string;
}

export interface EventItem {
  id: string;
  type: 'decision' | 'operator' | 'agent';
  title: string;
  detail: string;
  status: string;
  created_at: string;
}
