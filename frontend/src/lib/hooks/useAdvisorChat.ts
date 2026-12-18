import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiSlow } from "@/lib/api/client";
import type { Provider } from "./useTrading";

export interface ChatRequest {
  message: string;
  session_id?: string;
  provider?: Provider;
}

export interface ChatResponse {
  content: string;
  session_id: string;
  provider: Provider;
  tool_calls: string[];
  input_tokens: number;
  output_tokens: number;
}

export interface AdvisorSession {
  id: string;
  title: string | null;
  provider: Provider;
  last_active_at: string;
  total_input_tokens: number;
  total_output_tokens: number;
  message_count: number;
}

export interface AdvisorMessage {
  role: "user" | "assistant";
  content: string;
  created_at?: string | null;
}

export interface AdvisorMessagesResponse {
  session_id: string;
  provider: Provider;
  messages: AdvisorMessage[];
}

export const advisorKeys = {
  sessions: ["advisor", "sessions"] as const,
  messages: (sessionId: string) => ["advisor", "sessions", sessionId, "messages"] as const,
};

export function useAdvisorSessions() {
  return useQuery<AdvisorSession[]>({
    queryKey: advisorKeys.sessions,
    queryFn: () => api.get("/advisor/sessions").then((r) => r.data),
  });
}

export function useAdvisorMessages(sessionId: string | undefined) {
  return useQuery<AdvisorMessagesResponse>({
    queryKey: advisorKeys.messages(sessionId ?? ""),
    queryFn: () => api.get(`/advisor/sessions/${sessionId!}/messages`).then((r) => r.data),
    enabled: Boolean(sessionId),
  });
}

export function useAdvisorChat() {
  const queryClient = useQueryClient();
  const mutation = useMutation<
    ChatResponse,
    Error,
    ChatRequest,
    { key: readonly unknown[]; previous: AdvisorMessagesResponse | undefined } | null
  >({
    mutationFn: (req) =>
      apiSlow.post("/advisor/chat", req).then((r) => r.data),
    onMutate: async (request) => {
      if (!request.session_id) return null;
      const key = advisorKeys.messages(request.session_id);
      await queryClient.cancelQueries({ queryKey: key });
      const previous = queryClient.getQueryData<AdvisorMessagesResponse>(key);
      if (previous) {
        queryClient.setQueryData<AdvisorMessagesResponse>(key, {
          ...previous,
          messages: [
            ...previous.messages,
            { role: "user", content: request.message, created_at: null },
          ],
        });
      }
      return { key, previous };
    },
    onSuccess: async (response, request) => {
      const messagesKey = advisorKeys.messages(response.session_id);
      // A focus refetch may still be returning pre-turn history; do not let it
      // overwrite the completed exchange after it is seeded below.
      await queryClient.cancelQueries({ queryKey: messagesKey });
      queryClient.setQueryData<AdvisorMessagesResponse>(messagesKey, (current) => {
        // Do not replace an unloaded existing history with only the new turn.
        if (!current && request.session_id) return current;
        const messages = current?.messages ?? [];
        const lastMessage = messages[messages.length - 1];
        const hasOptimisticUser = Boolean(
          request.session_id &&
          lastMessage?.role === "user" &&
          lastMessage.created_at == null &&
          lastMessage.content === request.message
        );
        return {
          session_id: response.session_id,
          provider: response.provider,
          messages: [
            ...messages,
            ...(!request.session_id || !hasOptimisticUser
              ? [{ role: "user" as const, content: request.message, created_at: null }]
              : []),
            { role: "assistant", content: response.content, created_at: null },
          ],
        };
      });
      void queryClient.invalidateQueries({ queryKey: advisorKeys.sessions, exact: true });
      void queryClient.invalidateQueries({ queryKey: messagesKey });
    },
    onError: (_error, _request, context) => {
      if (!context) return;
      if (context.previous) {
        queryClient.setQueryData(context.key, context.previous);
      }
      void queryClient.invalidateQueries({ queryKey: context.key });
    },
  });

  return {
    chat: mutation.mutateAsync,
    isLoading: mutation.isPending,
    error: mutation.error,
  };
}

export function useDeleteAdvisorSession() {
  const queryClient = useQueryClient();
  const mutation = useMutation<void, Error, string>({
    mutationFn: (sessionId) => api.delete(`/advisor/sessions/${sessionId}`).then(() => undefined),
    onSuccess: async (_data, sessionId) => {
      queryClient.removeQueries({ queryKey: advisorKeys.messages(sessionId), exact: true });
      await queryClient.invalidateQueries({ queryKey: advisorKeys.sessions, exact: true });
    },
  });

  return {
    deleteSession: mutation.mutateAsync,
    isDeleting: mutation.isPending,
    error: mutation.error,
  };
}
