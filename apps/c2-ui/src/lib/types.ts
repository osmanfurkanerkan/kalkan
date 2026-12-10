export interface SensorDto {
  id: string;
  code: string;
  kind: string;
  centerFreqHz: number;
  sampleRateHz: number;
  bandwidthHz: number;
  status: string;
  lat: number;
  lon: number;
}

export interface DetectionDto {
  id: string;
  sensorCode: string;
  frameId: string;
  label: string;
  tStart: string;
  tEnd: string;
  fLowHz: number;
  fHighHz: number;
  confidence: number;
  modelVersion: string;
  modulation: string | null;
  modulationConfidence: number | null;
}

export interface FrameDto {
  id: string;
  sensorCode: string;
  frameStart: string;
  durationMs: number;
  fStartHz: number;
  fEndHz: number;
  bucket: string;
  objectKey: string;
}

export interface AlertTransitionDto {
  id: string;
  fromStatus: string;
  toStatus: string;
  actor: string;
  note: string;
  at: string;
}

export interface AlertDto {
  id: string;
  ruleName: string;
  sourceEventId: string;
  sensorId: string;
  anomalyId: string;
  severity: string;
  status: string;
  title: string;
  fLowHz: number;
  fHighHz: number;
  score: number;
  createdAt: string;
  transitions: AlertTransitionDto[];
}

export interface UnitPositionDto {
  scenarioId: string;
  unitId: string;
  callsign: string;
  unitType: string;
  lat: number;
  lon: number;
  altitudeM: number;
  speedMps: number;
  recordedAt: string;
}

export interface RelaySiteDto {
  id: string;
  terrainAreaId: string;
  name: string;
  lat: number;
  lon: number;
  elevationM: number;
  maxMastHeightM: number;
  accessible: boolean;
}

export interface PlanPlacementDto {
  siteId: string;
  siteName: string;
  lat: number;
  lon: number;
  elevationM: number;
  antennaHeightM: number;
}

export interface PlanKpiDto {
  connectedRatio: number;
  avgLatencyMs: number;
  packetLossPct: number;
  relayCount: number;
  score: number;
}

export interface PlanDto {
  id: string;
  scenarioId: string;
  sagaId: string | null;
  triggerType: string;
  algorithm: string;
  status: string;
  createdAt: string;
  approvedBy: string | null;
  placements: PlanPlacementDto[];
  kpi: PlanKpiDto | null;
}
