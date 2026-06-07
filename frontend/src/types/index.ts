export interface ProgressEvent {
  job_id: string;
  step: number;
  total_steps: number;
  label: string;
  percentage: number;
  status: "processing" | "complete" | "error";
}

export interface Transaction {
  date: string;
  description: string;
  amount: number;
  type: "debit" | "credit";
}

export interface ChatMeta {
  total_results: number;
  total_amount: number;
}

export interface ChatAnswer {
  reasoning: string;
  query_type: "semantic" | "analytical" | "hybrid";
}

export interface ChatResponse {
  answer: ChatAnswer;
  transactions: Transaction[];
  meta: ChatMeta;
}