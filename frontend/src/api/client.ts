import axios from "axios";
import type { ChatResponse } from "../types";

const BASE_URL = "http://localhost:8000";

export const api = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
});

export async function uploadPDF(file: File): Promise<{ job_id: string }> {
  const form = new FormData();
  form.append("file", file);
  const res = await api.post("/api/upload/", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}

export function createProgressStream(jobId: string): EventSource {
  return new EventSource(`${BASE_URL}/api/upload/${jobId}/progress/`);
}

export async function sendChatMessage(question: string): Promise<ChatResponse> {
  const res = await api.post("/api/chat/", { question });
  return res.data;
}