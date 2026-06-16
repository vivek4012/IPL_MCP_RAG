"use client";

import { useEffect, useRef, useState } from "react";

const API_BASE = "http://localhost:8000";

interface Message {
  role: "user" | "assistant";
  content: string;
  pending?: boolean;
}

export default function ChatPage() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch(`${API_BASE}/sessions`, { method: "POST" })
      .then((r) => r.json())
      .then((data) => setSessionId(data.session_id))
      .catch(() => setError("Failed to start session. Is the backend running?"));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async () => {
    if (!input.trim() || !sessionId || sending) return;

    const userText = input.trim();
    setInput("");
    setError(null);
    setSending(true);

    console.log("[sendMessage] appending user message:", userText);
    setMessages((prev) => [...prev, { role: "user", content: userText }]);
    setMessages((prev) => [
      ...prev,
      { role: "assistant", content: "", pending: true },
    ]);
    console.log("[sendMessage] appended both messages");

    try {
      const response = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: userText, session_id: sessionId }),
      });

      if (!response.ok || !response.body) {
        throw new Error(`HTTP ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        const events = buffer.split(/\r\n\r\n|\n\n/);
        buffer = events.pop() ?? "";

        for (const block of events) {
          const lines = block.split(/\r\n|\n/);
          let eventType = "";
          let dataLine = "";

          for (const line of lines) {
            if (line.startsWith("event:")) eventType = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLine = line.slice(5).trim();
          }

          if (!eventType || !dataLine) continue;

          let payload: Record<string, unknown>;
          try {
            payload = JSON.parse(dataLine);
          } catch {
            continue;
          }

          if (eventType === "text") {
            const delta = payload.delta as string;
            console.log("[SSE] text delta:", delta);
            setMessages((prev) => {
              console.log("[setState] prev length:", prev.length, "last role:", prev[prev.length - 1]?.role);
              const updated = [...prev];
              const last = updated[updated.length - 1];
              if (last?.role === "assistant") {
                updated[updated.length - 1] = {
                  ...last,
                  content: last.content + delta,
                  pending: true,
                };
              }
              return updated;
            });
          } else if (eventType === "done") {
            setMessages((prev) => {
              const updated = [...prev];
              const last = updated[updated.length - 1];
              if (last?.role === "assistant") {
                updated[updated.length - 1] = { ...last, pending: false };
              }
              return updated;
            });
          } else if (eventType === "error") {
            const msg = (payload.message as string) ?? "Unknown error";
            setError(msg);
            setMessages((prev) => prev.filter((m) => !m.pending));
          }
        }
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg);
      setMessages((prev) => prev.filter((m) => !m.pending));
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <main className="flex flex-col h-screen max-w-3xl mx-auto px-4">
      {/* Header */}
      <div className="py-4 border-b border-gray-800 flex items-center">
        <span className="text-lg font-semibold">IPL Cricket Chatbot</span>
      </div>

      {/* Message list */}
      <div className="flex-1 overflow-y-auto py-4 space-y-4">
        {messages.length === 0 && (
          <p className="text-center text-gray-500 mt-16 text-sm">
            Ask anything about IPL cricket.
          </p>
        )}
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[80%] rounded-2xl px-4 py-2 text-sm whitespace-pre-wrap leading-relaxed ${
                msg.role === "user"
                  ? "bg-blue-600 text-white"
                  : "bg-gray-800 text-gray-100"
              }`}
            >
              {msg.content}
              {msg.pending && msg.content === "" && (
                <span className="inline-block w-2 h-4 bg-gray-400 animate-pulse ml-0.5 align-middle" />
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Error banner */}
      {error && (
        <div className="mb-2 px-4 py-2 bg-red-900/50 border border-red-700 rounded-lg text-red-300 text-sm">
          {error}
        </div>
      )}

      {/* Input */}
      <div className="py-3 flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!sessionId || sending}
          placeholder={sessionId ? "Ask about IPL..." : "Connecting..."}
          className="flex-1 rounded-xl bg-gray-800 border border-gray-700 px-4 py-2 text-sm
                     focus:outline-none focus:ring-2 focus:ring-blue-500
                     disabled:opacity-50 placeholder-gray-500"
        />
        <button
          onClick={sendMessage}
          disabled={!sessionId || sending || !input.trim()}
          className="px-5 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-40
                     rounded-xl text-sm font-medium transition-colors cursor-pointer"
        >
          Send
        </button>
      </div>
    </main>
  );
}
