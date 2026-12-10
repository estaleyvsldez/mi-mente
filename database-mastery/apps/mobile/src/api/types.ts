export type Expression = 'neutral' | 'happy' | 'thinking' | 'concerned' | 'celebrate' | 'explain';

export type Coach = { expression: Expression; text: string; code?: string };
export type AchievementRef = { code: string; title: string; description?: string };

export type Profile = {
  user: { id: string; display_name: string; is_guest: boolean; onboarded: boolean };
  rank: { index: number; title: string; next: string; next_requirement: string };
  ranks: { title: string; requirement: string }[];
  xp: number;
  level: number;
  level_floor: number;
  level_ceil: number;
  competencies: { id: string; name: string; p: number; evidence: number; unassisted: number }[];
  mastery_threshold: number;
  achievements: { code: string; title: string; description: string; unlocked_at: string | null }[];
  stats: { lessons_completed: number; missions_passed: number; queries: number; errors: number; hints: number };
  territory_progress: Record<string, [number, number]>;
  next: { node_id: string | null; kind: string; title: string; company: string | null; why: string };
};

export type NodeState = 'locked' | 'available' | 'building' | 'completed' | 'mastered';
export type MapNode = {
  id: string;
  kind: 'lesson' | 'mission' | 'exam';
  title: string;
  minutes: number;
  company: string | null;
  state: NodeState;
  requirements: string[];
  best_grade: string | null;
  plays: number;
};
export type Territory = {
  id: string;
  name: string;
  tagline: string;
  accent: string;
  unlocked: boolean;
  stage: number;
  progress: [number, number];
  nodes: MapNode[];
  lock_reason: string | null;
};
export type GameMap = { territories: Territory[]; threshold: number };

export type Step =
  | {
      id: string;
      type: 'say';
      expression: Expression;
      text: string;
      visual?: 'store' | 'sheet' | 'select' | 'filters' | 'precedence' | 'null' | 'funnel' | 'having' | 'tables' | 'alias' | 'dml' | 'tx';
    }
  | {
      id: string;
      type: 'experiment';
      expression: Expression;
      text: string;
      variants: { id: string; label: string; sql: string; explain: string }[];
    }
  | { id: string; type: 'group'; expression: Expression; text: string; sql: string; result_sql: string }
  | {
      id: string;
      type: 'link';
      expression: Expression;
      text: string;
      left: { table: string; columns: string[] };
      right: { table: string; columns: string[] };
    }
  | { id: string; type: 'table' | 'tap_column' | 'tap_row'; expression: Expression; text: string; sql: string }
  | { id: string; type: 'choice'; expression: Expression; text: string; options: { id: string; label: string }[] }
  | {
      id: string;
      type: 'builder';
      expression: Expression;
      text: string;
      table: string;
      columns: string[];
      filter_column: string;
      filter_values: string[];
    }
  | { id: string; type: 'sql'; expression: Expression; text: string; starter: string }
  | { id: string; type: 'summary'; expression: Expression; text: string; points: string[]; next: string };

export type Lesson = { id: string; title: string; dataset: string; steps: Step[] };
export type CheckResult = { correct: boolean; expression: Expression; text: string; checks?: { dataset: string; ok: boolean }[] };

export type LabInfo = { id: string; dataset: string; engine: string; provision_ms: number };
export type Column = { name: string; type_oid: number };
export type ResultSet = { columns: Column[]; rows: unknown[][]; truncated: boolean };
export type ExecResult = {
  ok: boolean;
  result?: ResultSet | null;
  statements?: number;
  status?: string;
  rowcount?: number;
  notices?: string[];
  duration_ms: number;
  engine?: string;
  error?: { sqlstate: string | null; message: string; detail?: string | null; hint?: string | null; position?: number | null };
  coach?: Coach;
  achievement?: AchievementRef;
};
export type TableInfo = { name: string; rows: number; columns: { name: string; type: string; not_null: boolean; pk: boolean }[] };

export type MissionStart = {
  attempt_id: string;
  lab: LabInfo;
  mission: {
    id: string;
    title: string;
    company: string;
    time_limit_s: number;
    budget: number;
    people: Record<string, { name: string; role: string; initials: string }>;
    competencies: string[];
  };
  brief: {
    meeting: { from: string; text: string }[];
    decision: { text: string; options: { id: string; label: string }[] };
    objectives: string[];
    ticket: string;
  };
  hint_costs: number[];
};
export type Hint = { level: number; of: number; cost: number; expression: Expression; text: string };
export type SubmitResult =
  | { passed: false; coach: Coach; checks: { dataset: string; ok: boolean }[]; budget_penalty: number }
  | {
      passed: true;
      grade: string;
      score: number;
      xp: number;
      elapsed_s: number;
      spent: number;
      budget: number;
      time_limit_s: number;
      procedure: { label: string; ok: boolean }[];
      checks: { dataset: string; ok: boolean }[];
      mastery: Record<string, number>;
      threshold: number;
      hints_used: number;
      achievements: AchievementRef[];
      coach: Coach;
    };

export type ExamStart = {
  attempt_id: string;
  lab: LabInfo;
  exam: { id: string; title: string; time_limit_s: number; pass_mark: number; total: number };
  tasks: { id: string; title: string; text: string; competencies: string[] }[];
};
export type ExamAnswerResult = { task_id: string; correct: boolean; checks: { dataset: string; ok: boolean }[] };
export type ExamResult = {
  passed: boolean;
  correct: number;
  total: number;
  pass_mark: number;
  score: number;
  xp: number;
  elapsed_s: number;
  tasks: { id: string; title: string; correct: boolean; answered: boolean }[];
  mastery: Record<string, number>;
  threshold: number;
  rank_up: boolean;
  rank: string;
  achievements: AchievementRef[];
  coach: Coach;
};
