"use client";

import { useState, useRef, useEffect } from "react";
import {
  useAdvisorChat,
  useAdvisorSessions,
  useAdvisorMessages,
  useDeleteAdvisorSession,
  type AdvisorMessage,
  type AdvisorSession,
} from "@/lib/hooks/useAdvisorChat";
import { useOllamaStatus, useLMStudioStatus, type Provider } from "@/lib/hooks/useTrading";
import { Send, Bot, User, Loader2, Sparkles, RefreshCw, Trash2 } from "lucide-react";
import clsx from "clsx";

const SUGGESTED_PROMPTS = [
  "Analizza il rischio del mio portafoglio e suggerisci miglioramenti",
  "Qual è il mio principale rischio di concentrazione?",
  "Quali posizioni hanno il miglior e il peggior P&L non realizzato?",
  
  "Trova opportunità di compensazione delle minusvalenze (regole fiscali italiane)",
  "Quanto è diversificato il mio portafoglio tra i settori?",
  "Quali posizioni dovrei considerare di ridurre?",
  "Riassumi lo stato di salute complessivo del mio portafoglio",
    
  "Analyse my portfolio's risk and suggest improvements",
  "What's my biggest concentration risk?",
  "Which positions have the best and worst unrealised P&L?",
  "What's my exposure to crypto vs equities?",
  "Find tax-loss harvesting opportunities (Italian tax rules)",
  "How diversified is my portfolio across sectors?",
  "Which positions should I consider trimming?",
  "Summarise my overall portfolio health",
];

const PROVIDER_CONFIG: Record<Provider, { label: string; color: string; dot: string }> = {
  gemini:   { label: "Gemini",    color: "bg-blue-600",   dot: "bg-blue-400" },
  claude:   { label: "Claude",    color: "bg-amber-600",  dot: "bg-amber-400" },
  openai:   { label: "GPT-4o",    color: "bg-green-600",  dot: "bg-green-400" },
  ollama:   { label: "Ollama",    color: "bg-violet-600", dot: "bg-violet-400" },
  lmstudio: { label: "LM Studio", color: "bg-teal-600",   dot: "bg-teal-400" },
  mistral:  { label: "Mistral",   color: "bg-orange-600", dot: "bg-orange-400" },
};

function errorDetail(err: any) {
  return err?.response?.data?.detail ?? err?.message ?? "Unknown error";
}

function formatMessageTime(value?: string | null) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? null
    : date.toLocaleTimeString("it-IT", { timeStyle: "short" });
}

export default function AdvisorPage() {
  const [input, setInput] = useState("");
  const [activeSessionId, setActiveSessionId] = useState<string | undefined>();
  const [newProvider, setNewProvider] = useState<Provider>("mistral");
  const [autoSelectPending, setAutoSelectPending] = useState(true);
  const [pendingUserMessage, setPendingUserMessage] = useState<AdvisorMessage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const { chat, isLoading } = useAdvisorChat();
  const { deleteSession, isDeleting } = useDeleteAdvisorSession();
  const sessionsQuery = useAdvisorSessions();
  const messagesQuery = useAdvisorMessages(activeSessionId);
  const { data: ollamaStatus } = useOllamaStatus();
  const { data: lmStudioStatus } = useLMStudioStatus();

  const sessions = sessionsQuery.data;
  const activeSession = sessions?.find((session) => session.id === activeSessionId);
  const activeProvider = activeSessionId
    ? activeSession?.provider ?? messagesQuery.data?.provider
    : newProvider;
  const savedMessages = activeSessionId ? messagesQuery.data?.messages ?? [] : [];
  const messages = pendingUserMessage ? [...savedMessages, pendingUserMessage] : savedMessages;
  const displayError = error ?? (sessionsQuery.error
    ? errorDetail(sessionsQuery.error)
    : messagesQuery.error
    ? errorDetail(messagesQuery.error)
    : null);
  const showEmptyState = !activeSessionId && messages.length === 0 && !autoSelectPending;

  useEffect(() => {
    if (!autoSelectPending || sessions === undefined) return;
    setAutoSelectPending(false);
    setActiveSessionId(sessions[0]?.id);
  }, [autoSelectPending, sessions]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const selectSession = (sessionId: string) => {
    setAutoSelectPending(false);
    setActiveSessionId(sessionId);
    setError(null);
  };

  const startNewChat = () => {
    setAutoSelectPending(false);
    setActiveSessionId(undefined);
    setPendingUserMessage(null);
    setInput("");
    setError(null);
  };

  const sendMessage = async (text: string) => {
    const content = text.trim();
    if (!content || isLoading || isDeleting) return;
    const sessionId = activeSessionId;
    setError(null);
    setInput("");
    if (!sessionId) {
      setPendingUserMessage({
        role: "user",
        content,
        created_at: new Date().toISOString(),
      });
    }

    try {
      const response = await chat({
        message: content,
        session_id: sessionId,
        provider: sessionId ? undefined : newProvider,
      });
      setPendingUserMessage(null);
      setAutoSelectPending(false);
      setActiveSessionId(response.session_id);
    } catch (err: any) {
      setInput((current) => current || content);
      setError(errorDetail(err));
    } finally {
      setPendingUserMessage(null);
    }
  };

  const deleteChat = async (session: AdvisorSession) => {
    const title = session.title || "Untitled chat";
    if (!confirm(`Delete "${title}"? This cannot be undone.`)) return;
    setError(null);
    try {
      await deleteSession(session.id);
      if (activeSessionId === session.id) {
        setAutoSelectPending(false);
        setActiveSessionId(undefined);
        setPendingUserMessage(null);
      }
    } catch (err: any) {
      setError(errorDetail(err));
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(input); }
  };

  return (
    <div className="flex flex-col lg:flex-row gap-4 h-[calc(100vh-8rem)]">
      {/* Conversation history */}
      <aside className="w-full lg:w-64 flex-shrink-0 flex flex-col bg-gray-900 border border-gray-800 rounded-xl p-3 max-h-56 lg:max-h-none">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-gray-200">Chats</h2>
          <button
            onClick={startNewChat}
            disabled={isLoading || isDeleting}
            className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-200 border border-gray-700 hover:border-gray-600 px-2.5 py-1.5 rounded-lg transition-colors disabled:opacity-40"
          >
            <RefreshCw className="w-3.5 h-3.5" /> New Chat
          </button>
        </div>
        <div className="flex-1 overflow-y-auto space-y-1 min-h-0">
          {sessionsQuery.isLoading ? (
            <p className="p-3 text-xs text-gray-500">Loading chats…</p>
          ) : sessionsQuery.error ? (
            <p className="p-3 text-xs text-red-400">Could not load chats.</p>
          ) : !sessions?.length ? (
            <p className="p-3 text-xs text-gray-500">No saved chats yet.</p>
          ) : (
            sessions.map((session) => (
              <div
                key={session.id}
                className={clsx(
                  "flex items-start rounded-lg border transition-colors",
                  activeSessionId === session.id
                    ? "bg-blue-600/10 border-blue-600/40"
                    : "border-transparent hover:bg-gray-800/70"
                )}
              >
                <button
                  onClick={() => selectSession(session.id)}
                  disabled={isLoading || isDeleting}
                  className="flex-1 min-w-0 text-left px-3 py-2 disabled:opacity-50"
                >
                  <div className="truncate text-sm text-gray-200">{session.title || "Untitled chat"}</div>
                  <div className="text-[10px] text-gray-600 mt-1">
                    {new Date(session.last_active_at).toLocaleDateString("it-IT", { day: "2-digit", month: "short" })}
                    {" · "}{session.message_count} messages
                  </div>
                </button>
                <button
                  onClick={() => deleteChat(session)}
                  disabled={isLoading || isDeleting}
                  title={`Delete ${session.title || "Untitled chat"}`}
                  className="p-2 text-gray-600 hover:text-red-400 disabled:opacity-40"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      <div className="flex flex-col flex-1 min-w-0 min-h-0">
      {/* Header */}
      <div className="flex items-center gap-3 mb-4">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center">
          <Sparkles className="w-5 h-5 text-white" />
        </div>
        <div>
          <h1 className="text-xl font-bold text-gray-100">AI Portfolio Advisor</h1>
          <p className="text-xs text-gray-400">Analyses your live holdings · saved history</p>
        </div>
      </div>

      {/* Provider selector */}
      <div className="flex items-center gap-2 mb-4 flex-wrap">
        <span className="text-xs text-gray-500 uppercase tracking-wider">AI Provider:</span>
        {activeSessionId && (
          <span className="text-[10px] text-gray-600">Fixed for this chat · New Chat to change</span>
        )}
        {(Object.entries(PROVIDER_CONFIG) as [Provider, typeof PROVIDER_CONFIG[Provider]][]).map(([p, cfg]) => {
          const isLocal = p === "ollama" || p === "lmstudio";
          const localAvailable = p === "ollama" ? ollamaStatus?.available : lmStudioStatus?.available;
          const disabled = Boolean(activeSessionId) || isLoading || isDeleting || (isLocal && !localAvailable);
          const activeModel = p === "lmstudio" ? lmStudioStatus?.active_model : null;
          const title = activeSessionId
            ? `${cfg.label} · fixed for this conversation`
            : p === "ollama"
            ? (ollamaStatus?.available ? `Ollama · ${ollamaStatus.models.join(", ")}` : "Ollama not running — start with: ollama serve")
            : p === "lmstudio"
            ? (lmStudioStatus?.available ? `LM Studio · ${activeModel ?? lmStudioStatus?.models[0]}` : "LM Studio server not running — enable in Local Server tab")
            : cfg.label;

          return (
            <button
              key={p}
              onClick={() => !disabled && setNewProvider(p)}
              disabled={disabled}
              title={title}
              className={clsx(
                "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors",
                activeProvider === p
                  ? `${cfg.color} text-white border-transparent`
                  : disabled
                  ? "text-gray-700 border-gray-800 cursor-not-allowed"
                  : "text-gray-400 border-gray-700 hover:border-gray-600 hover:text-gray-200"
              )}>
              <span className={clsx("w-1.5 h-1.5 rounded-full", isLocal ? (localAvailable ? cfg.dot : "bg-gray-700") : cfg.dot)} />
              {cfg.label}
              {p === "lmstudio" && lmStudioStatus?.available && activeModel && (
                <span className="text-[10px] opacity-70 ml-0.5">{activeModel.split("/").pop()?.split("-").slice(0,2).join("-")}</span>
              )}
            </button>
          );
        })}
      </div>

      {/* Error banner */}
      {displayError && (
        <div className="mb-3 text-sm text-red-400 bg-red-400/5 border border-red-400/20 rounded-lg px-4 py-3">
          {displayError}
        </div>
      )}

      {/* Chat Area */}
      <div className="flex-1 overflow-y-auto space-y-4 mb-4 min-h-0">
        {sessionsQuery.isLoading || (activeSessionId && messagesQuery.isLoading && messages.length === 0) ? (
          <div className="flex items-center justify-center h-full gap-2 text-gray-400">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span className="text-sm">{activeSessionId ? "Loading conversation…" : "Loading chats…"}</span>
          </div>
        ) : activeSessionId && messagesQuery.error ? (
          <div className="flex items-center justify-center h-full text-sm text-red-400">
            Could not load this conversation.
          </div>
        ) : showEmptyState ? (
          <div className="flex flex-col items-center justify-center h-full gap-6">
            <div className="text-center">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-500/20 to-purple-500/20 border border-blue-500/30 flex items-center justify-center mx-auto mb-4">
                <Bot className="w-8 h-8 text-blue-400" />
              </div>
              <h2 className="text-lg font-semibold text-gray-200 mb-2">Ask about your portfolio</h2>
              <p className="text-sm text-gray-400 max-w-md">
                Your holdings are automatically loaded. Ask anything about positions, risk, P&L, or tax.
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full max-w-xl">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button key={prompt} onClick={() => sendMessage(prompt)}
                  className="text-left text-sm text-gray-300 bg-gray-800/60 hover:bg-gray-800 border border-gray-700 hover:border-gray-600 rounded-lg p-3 transition-all">
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {messages.map((msg, i) => (
              <MessageBubble
                key={`${msg.role}-${msg.created_at ?? i}`}
                message={msg}
                provider={activeProvider}
              />
            ))}
            {isLoading && (
              <div className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center flex-shrink-0">
                  <Bot className="w-4 h-4 text-white" />
                </div>
                <div className="bg-gray-900 border border-gray-800 p-4 rounded-2xl rounded-tl-sm">
                  <div className="flex items-center gap-2 text-gray-400">
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span className="text-sm">Analysing your portfolio…</span>
                  </div>
                </div>
              </div>
            )}
          </>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
        <div className="flex items-end gap-3">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about your portfolio…"
            rows={1}
            disabled={isLoading || isDeleting}
            className="flex-1 bg-transparent text-gray-100 placeholder-gray-500 resize-none outline-none text-sm leading-relaxed disabled:opacity-60"
            style={{ maxHeight: "120px" }}
            onInput={(e) => {
              const t = e.target as HTMLTextAreaElement;
              t.style.height = "auto";
              t.style.height = Math.min(t.scrollHeight, 120) + "px";
            }}
          />
          <button onClick={() => sendMessage(input)} disabled={isLoading || isDeleting || !input.trim()}
            className={clsx(
              "w-9 h-9 rounded-lg flex items-center justify-center flex-shrink-0 transition-all",
              input.trim() && !isLoading && !isDeleting ? "bg-blue-600 hover:bg-blue-700 text-white" : "bg-gray-800 text-gray-600 cursor-not-allowed"
            )}>
            <Send className="w-4 h-4" />
          </button>
        </div>
        <p className="text-xs text-gray-600 mt-2">
          ⚠️ Not financial advice. Consult a licensed advisor for investment decisions.
        </p>
      </div>
      </div>
    </div>
  );
}

function MessageBubble({ message, provider }: { message: AdvisorMessage; provider?: Provider }) {
  const isUser = message.role === "user";
  const providerCfg = provider ? PROVIDER_CONFIG[provider] : null;
  const time = formatMessageTime(message.created_at);

  return (
    <div className={clsx("flex items-start gap-3", isUser && "flex-row-reverse")}>
      <div className={clsx(
        "w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0",
        isUser ? "bg-gray-700" : "bg-gradient-to-br from-blue-500 to-purple-600"
      )}>
        {isUser ? <User className="w-4 h-4 text-gray-300" /> : <Bot className="w-4 h-4 text-white" />}
      </div>
      <div className={clsx("max-w-[80%]", isUser && "items-end flex flex-col")}>
        <div className={clsx(
          "rounded-2xl p-4 text-sm leading-relaxed",
          isUser ? "bg-blue-600 text-white rounded-tr-sm" : "bg-gray-900 border border-gray-800 text-gray-200 rounded-tl-sm"
        )}>
          <FormattedContent content={message.content} />
        </div>
        {(time || (!isUser && providerCfg)) && (
          <div className="flex items-center gap-2 mt-1 px-1">
            {time && <span className="text-xs text-gray-600">{time}</span>}
            {!isUser && providerCfg && (
              <span className="text-[10px] text-gray-600">{providerCfg.label}</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function FormattedContent({ content }: { content: string }) {
  const lines = content.split("\n");
  return (
    <div className="space-y-1">
      {lines.map((line, i) => {
        if (line.startsWith("### ")) return <h4 key={i} className="font-semibold text-sm mt-2 text-gray-100">{line.slice(4)}</h4>;
        if (line.startsWith("## "))  return <h3 key={i} className="font-semibold text-base mt-3 text-gray-100">{line.slice(3)}</h3>;
        if (line.startsWith("# "))   return <h2 key={i} className="font-bold text-lg mt-3 text-gray-100">{line.slice(2)}</h2>;
        if (line.startsWith("- ") || line.startsWith("• ")) return <p key={i} className="pl-3">• {line.slice(2)}</p>;
        if (line.startsWith("⚠️") || line.startsWith("_This analysis"))
          return <p key={i} className="text-xs text-yellow-600/80 mt-3 italic">{line.replace(/^_|_$/g, "")}</p>;
        if (line.startsWith("**") && line.endsWith("**"))
          return <p key={i} className="font-semibold text-gray-100">{line.slice(2, -2)}</p>;
        if (!line.trim()) return <div key={i} className="h-1" />;
        // Inline bold
        const parts = line.split(/(\*\*[^*]+\*\*)/g);
        return (
          <p key={i}>
            {parts.map((part, j) =>
              part.startsWith("**") && part.endsWith("**")
                ? <strong key={j} className="text-gray-100 font-semibold">{part.slice(2, -2)}</strong>
                : part
            )}
          </p>
        );
      })}
    </div>
  );
}
