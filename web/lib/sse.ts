import { API_BASE, getToken } from "./api";
import type { ApiError } from "./types";

export type ChatEventHandler = (
  event: string,
  data: unknown,
  id?: number
) => void;

export async function reconnectChat(
  sessionId: string,
  lastEventId: number | undefined,
  onEvent: ChatEventHandler
): Promise<void> {
  const token = getToken();
  if (!token) return;
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    Accept: "text/event-stream",
  };
  if (lastEventId !== undefined) headers["Last-Event-ID"] = String(lastEventId);
  const response = await fetch(
    `${API_BASE}/api/chat/stream?session_id=${encodeURIComponent(sessionId)}`,
    { headers }
  );
  if (!response.ok || !response.body) return;
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      let event = "message";
      let dataText = "";
      let eventId: number | undefined;
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataText += line.slice(5).trim();
        else if (line.startsWith("id:")) eventId = Number(line.slice(3).trim());
      }
      if (dataText) onEvent(event, JSON.parse(dataText), eventId);
    }
  }
}

export async function streamChat(
  message: string,
  sessionId: string,
  onEvent: ChatEventHandler
): Promise<void> {
  const token = getToken();
  if (!token) {
    onEvent("error", {
      code: "AUTH_REQUIRED",
      message: "Please log in first.",
      next: "Go to Sign up / Log in.",
    } satisfies ApiError);
    return;
  }
  const response = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({ message, session_id: sessionId }),
  });
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => null);
    onEvent(
      "error",
      body?.code
        ? body
        : body?.detail ?? {
            code: "CONNECTION_ERROR",
            message: "Could not reach Genie.",
            next: "Check that the backend is running and retry.",
          }
    );
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      let event = "message";
      let dataText = "";
      let eventId: number | undefined;
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataText += line.slice(5).trim();
        else if (line.startsWith("id:")) eventId = Number(line.slice(3).trim());
      }
      if (!dataText) continue;
      try {
        onEvent(event, JSON.parse(dataText), eventId);
      } catch {
        onEvent("error", {
          code: "BAD_EVENT",
          message: "Could not parse a stream event.",
          next: "Retry your message.",
        } satisfies ApiError);
      }
    }
  }
}
