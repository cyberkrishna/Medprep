export type Role = "student" | "admin";

export interface User {
  user_id: string;
  name: string;
  email: string;
  profile_image: string;
  role: Role;
}

export type QuestionType =
  | "single_correct"
  | "multiple_correct"
  | "assertion_reason"
  | "clinical_scenario"
  | "image_based";

export type Difficulty = "easy" | "medium" | "hard";

export const EXAM_TYPES = [
  "NEET_UG",
  "NEET_PG",
  "NEXT",
  "INI_CET",
  "AIIMS",
  "USMLE",
  "PLAB",
] as const;
export type ExamType = (typeof EXAM_TYPES)[number];

export interface QuestionOption {
  key: string;
  text: string;
}

export interface QuestionPublic {
  question_id: string;
  question_text: string;
  options: QuestionOption[];
  question_type: QuestionType;
  subject: string;
  topic: string;
  difficulty: Difficulty;
  language?: string;
  year?: number | null;
  image_url?: string | null;
  assertion?: string | null;
  reason?: string | null;
}

export interface TestSession {
  test_id: string;
  exam_type: ExamType;
  duration_minutes: number;
  start_time: string;
  end_time: string;
  status: "in_progress" | "submitted" | "expired";
  questions: QuestionPublic[];
}

export interface PerQuestionResult extends QuestionPublic {
  selected: string[];
  correct_answers: string[];
  is_correct: boolean;
  skipped: boolean;
  explanation: string;
}

export interface TestResult {
  attempt_id: string;
  test_id: string;
  score: number;
  total_questions: number;
  correct_count: number;
  incorrect_count: number;
  skipped_count: number;
  accuracy: number;
  auto_submitted: boolean;
  submitted_at: string;
  results: PerQuestionResult[];
}

export interface AttemptSummary {
  attempt_id: string;
  test_id: string;
  exam_type: ExamType;
  score: number;
  total_questions: number;
  accuracy: number;
  submitted_at: string;
  auto_submitted: boolean;
}

export interface BucketAccuracy {
  name: string;
  attempted: number;
  correct: number;
  accuracy: number;
}

export interface TrendPoint {
  attempt_id: string;
  submitted_at: string;
  accuracy: number;
  score: number;
  exam_type: string;
}

export interface Analytics {
  overall_attempted: number;
  overall_correct: number;
  overall_accuracy: number;
  subject_accuracy: BucketAccuracy[];
  topic_accuracy: BucketAccuracy[];
  difficulty_accuracy: BucketAccuracy[];
  weak_topics: BucketAccuracy[];
  trend: TrendPoint[];
}

export type QuestionMeta = Record<
  string,
  { subjects: string[]; topics: string[]; languages: string[]; count: number }
>;

// ISO-639-1 code -> display name for languages present in the bank
export const LANGUAGE_NAMES: Record<string, string> = {
  en: "English",
  hi: "Hindi",
  te: "Telugu",
  ta: "Tamil",
  kn: "Kannada",
  ml: "Malayalam",
  gu: "Gujarati",
  mr: "Marathi",
  bn: "Bengali",
  or: "Odia",
  pa: "Punjabi",
  as: "Assamese",
  ur: "Urdu",
};
