import axios from 'axios';
import type { AgentAdvice, EventItem, RuleConfig, Snapshot } from './types';

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
});

export const getState = async () => (await api.get<Snapshot>('/state')).data;
export const getEvents = async () => (await api.get<EventItem[]>('/events?limit=80')).data;
export const analyzeState = async () => (await api.post<AgentAdvice>('/agent/analyze')).data;
export const saveRules = async (rules: RuleConfig) => (await api.put<Snapshot>('/rules', rules)).data;

export const sendOperatorAction = async (
  action: string,
  reason = '',
  operator = 'demo-operator',
) => (
  await api.post('/operator/actions', {
    operator,
    action,
    reason,
    device_id: 'rein-node-01',
  })
).data;

export const simulateTelemetry = async (payload: {
  water_level_mm: number;
  vehicle_count: number;
}) => (await api.post<Snapshot>('/demo/telemetry', payload)).data;
