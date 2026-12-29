export const stages = [
  "Discovery",
  "Qualified",
  "Proposal",
  "Negotiation",
  "Won",
  "Lost",
] as const;
export const sections = [
  "Executive summary",
  "Scope of work",
  "Deliverables",
  "Approach",
  "Terms",
] as const;
export type Stage = (typeof stages)[number];
export type Section = (typeof sections)[number];
export interface GenerationUsage {
  daily_limit: number;
  remaining: number;
}
export interface User {
  name: string;
  email: string;
  workspace: { id: number; name: string; currency: string };
  model_configured: boolean;
  model: string;
  demo: boolean;
  demo_expires_at: string | null;
  generation: GenerationUsage;
}
export interface Deal {
  id: number;
  title: string;
  client: string;
  contact: string;
  requirements: string;
  stage: Stage;
  value_cents: number;
  due: string;
  updated_at: string;
}
export interface Price {
  name: string;
  quantity: number;
  unit_cents: number;
}
export interface Milestone {
  name: string;
  duration: string;
  description: string;
}
export interface Proposal {
  id: number;
  deal_id: number;
  title: string;
  status: string;
  sections: Record<Section, string>;
  pricing: Price[];
  milestones: Milestone[];
  risks: string[];
  version: number;
  total_cents: number;
  updated_at: string;
}
export interface Snapshot extends Omit<Proposal, "risks"> {
  client: string;
  company: string;
  currency: string;
  documents: { id: number; name: string }[];
}
export interface Room {
  id: number;
  proposal_id: number;
  token: string;
  status: string;
  created_at: string;
  decided_at: string | null;
  snapshot: Snapshot;
}
export interface Message {
  id: number;
  author: string;
  side: string;
  body: string;
  created_at: string;
}
export interface Doc {
  id: number;
  name: string;
  characters: number;
  share_with_client: boolean;
  created_at: string;
}
export interface Step {
  name: string;
  status: string;
  duration_ms: number;
  summary: string;
}
export interface Run {
  id: number;
  deal_id: number;
  proposal_id: number | null;
  status: string;
  section: Section | null;
  retry_of: number | null;
  error: string;
  events: Step[];
  duration_ms: number | null;
  started_at: string;
}
export interface Overview {
  generation: GenerationUsage;
  pipeline: { stage: Stage; count: number; value_cents: number }[];
  open_value_cents: number;
  won_value_cents: number;
  open_count: number;
  win_rate: number | null;
  proposal_count: number;
  awaiting_approval: number;
  upcoming: Deal[];
  activity: {
    id: number;
    deal_id: number;
    kind: string;
    detail: string;
    created_at: string;
  }[];
  runs: Record<string, number>;
  as_of: string;
}
export interface PublicRoom {
  status: string;
  snapshot: Snapshot;
  messages: Message[];
  decided_at: string | null;
}
