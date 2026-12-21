import { useEffect, useRef, useState, type ChangeEvent, type FormEvent, type KeyboardEvent } from 'react';
import {
  AlertCircle,
  Brain,
  Check,
  Copy,
  Edit3,
  EyeOff,
  FileText,
  History,
  Mic,
  Paperclip,
  Plus,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Square,
  Trash2,
  Volume2,
  X,
  Zap,
} from 'lucide-react';
import type {
  AttachmentContext,
  AutonomousActionItem,
  ConversationDetail,
  ConversationSummary,
  MessageRecord,
  ModelCatalogItem,
  NavModuleId,
  NovaCoreState,
  ReadinessState,
  RecalledMemoryItem,
  RoutingMode,
  UserPreferences,
} from '../types/nova';
import {
  NovaApiError,
  novaApi,
  streamChat,
  streamRegenerate,
  type StreamStatusEvent,
} from '../services/api';
import { MarkdownContent } from '../components/chat/MarkdownContent';
import { NovaCore } from '../components/core/NovaCore';
import { formatBytes, formatRelativeTime } from '../utils/navigation';

interface ChatPageProps {
  aiConfigured: boolean;
  models: ModelCatalogItem[];
  defaultModel: string;
  preferences: UserPreferences;
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  pendingPrompt: string | null;
  onConsumePendingPrompt: () => void;
  onSelectConversation: (id: string | null) => void;
  onConversationsChanged: () => Promise<void>;
  onActivityChanged: () => Promise<void>;
  onAiStatusChanged?: (liveOverride?: { status: ReadinessState; label: string } | null) => void;
  onCoreStateChange: (state: NovaCoreState) => void;
  micActive: boolean;
  interimTranscript: string;
  handsFreeActive?: boolean;
  onStartVoice: () => Promise<void>;
  onStopVoice: () => void;
  onSpeakText: (text: string) => Promise<void>;
  onNavigate?: (module: NavModuleId) => void;
  onClientCommand?: (command: string) => void;
  onGovernanceChanged?: () => void;
}

const SUGGESTED_PROMPTS = [
  'Start my morning briefing and read my pending tasks aloud.',
  'Check my PC CPU, RAM, and battery health right now.',
  'Remind me to review ISO 27001 controls tomorrow.',
  'Open Calculator via Desktop Companion.',
];

export function ChatPage({
  aiConfigured,
  models,
  defaultModel,
  preferences,
  conversations,
  activeConversationId,
  pendingPrompt,
  onConsumePendingPrompt,
  onSelectConversation,
  onConversationsChanged,
  onActivityChanged,
  onAiStatusChanged,
  onCoreStateChange,
  micActive,
  interimTranscript,
  handsFreeActive = false,
  onStartVoice,
  onStopVoice,
  onSpeakText,
  onNavigate,
  onClientCommand,
  onGovernanceChanged,
}: ChatPageProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [filteredConversations, setFilteredConversations] = useState<ConversationSummary[]>(conversations);
  const [conversationDetail, setConversationDetail] = useState<ConversationDetail | null>(null);
  const [loadingConversation, setLoadingConversation] = useState(false);

  const [selectedModel, setSelectedModel] = useState(preferences.preferred_model || defaultModel);
  const [routingMode, setRoutingMode] = useState<RoutingMode>(preferences.ai_routing_mode || 'auto');
  const [input, setInput] = useState('');
  const [attachments, setAttachments] = useState<AttachmentContext[]>([]);
  const [uploadingAttachment, setUploadingAttachment] = useState(false);

  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingText, setStreamingText] = useState('');
  const [streamingModel, setStreamingModel] = useState<string | null>(null);
  const [retryProgress, setRetryProgress] = useState<string | null>(null);
  const [fallbackNotice, setFallbackNotice] = useState<string | null>(null);
  const [lastFailedPrompt, setLastFailedPrompt] = useState<{
    text: string;
    attachments: AttachmentContext[];
    conversationId: string | null;
  } | null>(null);
  const [chatError, setChatError] = useState<{
    message: string;
    code?: string;
    setupHint?: string;
    retryable?: boolean;
    partialContent?: string;
  } | null>(null);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [historyOpenMobile, setHistoryOpenMobile] = useState(false);

  const [temporaryMode, setTemporaryMode] = useState(false);
  const [recalledMemories, setRecalledMemories] = useState<RecalledMemoryItem[]>([]);
  const [rememberSuggestion, setRememberSuggestion] = useState<string | null>(null);
  const [savingMemory, setSavingMemory] = useState(false);
  const [memorySavedNotice, setMemorySavedNotice] = useState<string | null>(null);
  const [recentActions, setRecentActions] = useState<AutonomousActionItem[]>([]);

  const abortRef = useRef<AbortController | null>(null);
  const handsFreeRef = useRef(handsFreeActive);
  useEffect(() => {
    handsFreeRef.current = handsFreeActive;
  }, [handsFreeActive]);
  const inFlightRef = useRef(false);
  const consumedPendingRef = useRef<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setSelectedModel(preferences.preferred_model || defaultModel);
  }, [preferences.preferred_model, defaultModel]);

  useEffect(() => {
    setRoutingMode(preferences.ai_routing_mode || 'auto');
  }, [preferences.ai_routing_mode]);

  // Search conversations via backend when query changes
  useEffect(() => {
    let active = true;
    const trimmed = searchQuery.trim();
    if (!trimmed) {
      setFilteredConversations(conversations);
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const results = await novaApi.listConversations(trimmed);
        if (active) setFilteredConversations(results);
      } catch {
        if (active) {
          setFilteredConversations(
            conversations.filter((c) => c.title.toLowerCase().includes(trimmed.toLowerCase())),
          );
        }
      }
    }, 220);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [searchQuery, conversations]);

  // Load selected conversation details
  useEffect(() => {
    if (!activeConversationId) {
      setConversationDetail(null);
      return;
    }
    let cancelled = false;
    setLoadingConversation(true);
    setChatError(null);
    novaApi
      .getConversation(activeConversationId)
      .then((detail) => {
        if (!cancelled) {
          setConversationDetail(detail);
          if (detail.model) setSelectedModel(detail.model);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setChatError({
            message: err instanceof Error ? err.message : 'Unable to load conversation.',
          });
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingConversation(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeConversationId]);

  // Auto-scroll on message updates
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: preferences.reduced_motion ? 'auto' : 'smooth',
    });
  }, [conversationDetail?.messages.length, streamingText, preferences.reduced_motion]);

  // Handle pending prompt launched from Command Centre or Roadmap pages (StrictMode safe)
  useEffect(() => {
    if (!pendingPrompt) {
      consumedPendingRef.current = null;
      return;
    }
    if (inFlightRef.current || consumedPendingRef.current === pendingPrompt) return;
    consumedPendingRef.current = pendingPrompt;
    const promptToRun = pendingPrompt;
    onConsumePendingPrompt();
    void sendPrompt(promptToRun);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingPrompt]);

  const handleStreamStatus = (ev: StreamStatusEvent) => {
    if (ev.state === 'retrying') {
      setRetryProgress(
        `Retrying ${ev.model || selectedModel} (attempt ${ev.attempt || 2}/${ev.max_attempts || 3}) after ${ev.reason || 'temporary overload'}...`,
      );
      onAiStatusChanged?.({ status: 'retrying', label: 'Retrying' });
    } else if (ev.state === 'fallback') {
      const notice = `Fallback Active: switched from ${ev.from_model} to ${ev.to_model} (${ev.reason || 'primary model unavailable'}).`;
      setFallbackNotice(notice);
      setRetryProgress(`Switching to authorised fallback model ${ev.to_model}...`);
      setStreamingModel(ev.to_model || null);
      onAiStatusChanged?.({ status: 'fallback_active', label: 'Fallback Active' });
    }
  };

  const sendPrompt = async (
    promptText: string,
    attachedFiles: AttachmentContext[] = attachments,
    options?: { reuseLastUserMessage?: boolean; overrideConversationId?: string | null },
  ) => {
    const trimmed = promptText.trim();
    if (!trimmed || inFlightRef.current) return;

    inFlightRef.current = true;
    const reuseUser = Boolean(options?.reuseLastUserMessage);
    const targetConvId =
      options?.overrideConversationId !== undefined
        ? options.overrideConversationId
        : activeConversationId;

    setChatError(null);
    setRetryProgress(null);
    setFallbackNotice(null);
    setLastFailedPrompt(null);
    setRememberSuggestion(null);
    setMemorySavedNotice(null);
    setRecentActions([]);
    setIsStreaming(true);
    setStreamingText('');
    setStreamingModel(selectedModel);
    onCoreStateChange('thinking');
    onAiStatusChanged?.({ status: 'processing', label: 'Processing' });

    const prevTurnsForTemp = temporaryMode
      ? (conversationDetail?.messages ?? []).map((m) => ({ role: m.role, content: m.content }))
      : [];

    const optimisticUserMsg: MessageRecord = {
      id: `temp-${Date.now()}`,
      conversation_id: temporaryMode ? 'temporary' : (targetConvId ?? 'pending'),
      role: 'user',
      content: trimmed,
      model: selectedModel,
      attachments: attachedFiles,
      token_usage: null,
      latency_ms: null,
      error: null,
      created_at: new Date().toISOString(),
    };

    if (!reuseUser) {
      setConversationDetail((prev) =>
        prev
          ? { ...prev, messages: [...prev.messages, optimisticUserMsg] }
          : {
              id: temporaryMode ? 'temporary' : 'pending',
              title: temporaryMode ? 'Temporary Session (Not Saved)' : trimmed.slice(0, 50),
              model: selectedModel,
              created_at: optimisticUserMsg.created_at,
              updated_at: optimisticUserMsg.created_at,
              messages: [optimisticUserMsg],
            },
      );
    }

    const controller = new AbortController();
    abortRef.current = controller;
    let resolvedConvId = targetConvId;
    let accumulatedPartial = '';

    await streamChat(
      {
        conversation_id: temporaryMode ? null : targetConvId,
        message: trimmed,
        model: selectedModel,
        routing_mode: routingMode,
        attachments: attachedFiles,
        temporary: temporaryMode,
        reuse_last_user_message: reuseUser,
        history: prevTurnsForTemp,
      },
      {
        onMeta: (meta) => {
          setRecalledMemories(meta.recalled_memories ?? []);
          setRememberSuggestion(meta.remember_suggestion ?? null);
          if (!meta.temporary) {
            resolvedConvId = meta.conversation_id;
            if (!activeConversationId) {
              onSelectConversation(meta.conversation_id);
            }
          }
          setConversationDetail((prev) => {
            const existing = prev?.messages.filter((m) => m.id !== optimisticUserMsg.id) ?? [];
            const realUser = meta.user_message ?? optimisticUserMsg;
            const alreadyPresent = existing.some((m) => m.id === realUser.id);
            return {
              id: meta.conversation_id,
              title: meta.conversation_title,
              model: meta.model,
              created_at: prev?.created_at ?? realUser.created_at,
              updated_at: realUser.created_at,
              messages: alreadyPresent ? existing : [...existing, realUser],
            };
          });
        },
        onStatus: handleStreamStatus,
        onAction: (actionEv) => {
          if (actionEv.actions?.length) {
            setRecentActions(actionEv.actions);
          }
          if (actionEv.client_command) {
            onClientCommand?.(actionEv.client_command);
          }
          if (
            actionEv.actions?.some(
              (a) => a.status === 'queued_approval' || a.tool === 'emergency_stop',
            )
          ) {
            onGovernanceChanged?.();
          }
        },
        onDelta: (delta, modelUsed) => {
          onCoreStateChange('speaking');
          setRetryProgress(null);
          if (modelUsed) setStreamingModel(modelUsed);
          accumulatedPartial += delta;
          setStreamingText((prev) => prev + delta);
        },
        onDone: async (done) => {
          inFlightRef.current = false;
          setIsStreaming(false);
          setStreamingText('');
          setRetryProgress(null);
          abortRef.current = null;
          if (done.fallback_used && done.model_used) {
            setFallbackNotice(
              `Response generated via authorised fallback model ${done.model_used}` +
                (done.fallback_reason ? ` (${done.fallback_reason})` : '.'),
            );
          }
          if (done.assistant_message) {
            setConversationDetail((prev) =>
              prev
                ? {
                    ...prev,
                    id: done.conversation_id,
                    title: done.conversation_title,
                    messages: [...prev.messages, done.assistant_message!],
                  }
                : prev,
            );
            onCoreStateChange('success');
            window.setTimeout(() => onCoreStateChange('standby'), 1400);
          } else {
            onCoreStateChange('standby');
          }
          onAiStatusChanged?.(null);
          await Promise.all([onConversationsChanged(), onActivityChanged()]);
          const shouldNavigate =
            done.navigate_to && done.navigate_to !== 'ai-chat' ? done.navigate_to : null;
          if (shouldNavigate) {
            onNavigate?.(shouldNavigate);
          }
          const speakable = done.spoken_reply || done.assistant_message?.content || '';
          if (
            speakable &&
            preferences.voice_enabled &&
            preferences.voice_auto_speak &&
            !preferences.voice_muted &&
            done.client_command !== 'mute_voice'
          ) {
            await onSpeakText(speakable);
            if (
              (handsFreeRef.current || preferences.voice_continuous_mode) &&
              done.client_command !== 'stop_listening' &&
              preferences.voice_enabled
            ) {
              void onStartVoice();
            }
          }
        },
        onError: async (err: NovaApiError) => {
          inFlightRef.current = false;
          setIsStreaming(false);
          setStreamingText('');
          setRetryProgress(null);
          abortRef.current = null;
          setLastFailedPrompt({
            text: trimmed,
            attachments: attachedFiles,
            conversationId: resolvedConvId,
          });
          setChatError({
            message: err.message,
            code: err.code,
            setupHint: err.setupHint,
            retryable: err.retryable ?? true,
            partialContent: accumulatedPartial.trim() || undefined,
          });
          onCoreStateChange('error');
          onAiStatusChanged?.(null);
          if (resolvedConvId) {
            await onConversationsChanged();
          }
          await onActivityChanged();
        },
      },
      controller.signal,
    );
  };

  const handleRetryFailed = () => {
    if (!lastFailedPrompt || inFlightRef.current) return;
    void sendPrompt(lastFailedPrompt.text, lastFailedPrompt.attachments, {
      reuseLastUserMessage: !temporaryMode && Boolean(lastFailedPrompt.conversationId),
      overrideConversationId: lastFailedPrompt.conversationId,
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isStreaming) return;
    const textToSend = input;
    const filesToSend = attachments;
    setInput('');
    setAttachments([]);
    void sendPrompt(textToSend, filesToSend);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (input.trim() && !isStreaming) {
        const textToSend = input;
        const filesToSend = attachments;
        setInput('');
        setAttachments([]);
        void sendPrompt(textToSend, filesToSend);
      }
    }
  };

  const handleStopStreaming = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    inFlightRef.current = false;
    setIsStreaming(false);
    setStreamingText('');
    setRetryProgress(null);
    onCoreStateChange('standby');
    onAiStatusChanged?.(null);
  };

  const handleRegenerate = async () => {
    if (!conversationDetail || conversationDetail.id === 'pending' || inFlightRef.current) return;
    inFlightRef.current = true;
    setChatError(null);
    setRetryProgress(null);
    setFallbackNotice(null);
    setIsStreaming(true);
    setStreamingText('');
    setStreamingModel(selectedModel);
    onCoreStateChange('thinking');
    onAiStatusChanged?.({ status: 'processing', label: 'Processing' });

    // Optimistically remove last assistant message from UI
    setConversationDetail((prev) => {
      if (!prev) return prev;
      const msgs = [...prev.messages];
      if (msgs.length > 0 && msgs[msgs.length - 1].role === 'assistant') {
        msgs.pop();
      }
      return { ...prev, messages: msgs };
    });

    const controller = new AbortController();
    abortRef.current = controller;

    await streamRegenerate(
      conversationDetail.id,
      selectedModel,
      {
        onStatus: handleStreamStatus,
        onDelta: (delta, modelUsed) => {
          onCoreStateChange('speaking');
          setRetryProgress(null);
          if (modelUsed) setStreamingModel(modelUsed);
          setStreamingText((prev) => prev + delta);
        },
        onDone: async (done) => {
          inFlightRef.current = false;
          setIsStreaming(false);
          setStreamingText('');
          setRetryProgress(null);
          abortRef.current = null;
          if (done.fallback_used && done.model_used) {
            setFallbackNotice(
              `Regenerated via authorised fallback model ${done.model_used}` +
                (done.fallback_reason ? ` (${done.fallback_reason})` : '.'),
            );
          }
          if (done.assistant_message) {
            setConversationDetail((prev) =>
              prev ? { ...prev, messages: [...prev.messages, done.assistant_message!] } : prev,
            );
            onCoreStateChange('success');
            window.setTimeout(() => onCoreStateChange('standby'), 1200);
          } else {
            onCoreStateChange('standby');
          }
          onAiStatusChanged?.(null);
          await Promise.all([onConversationsChanged(), onActivityChanged()]);
          if (
            done.assistant_message?.content &&
            preferences.voice_enabled &&
            preferences.voice_auto_speak &&
            !preferences.voice_muted
          ) {
            await onSpeakText(done.assistant_message.content);
          }
        },
        onError: async (err) => {
          inFlightRef.current = false;
          setIsStreaming(false);
          setStreamingText('');
          setRetryProgress(null);
          abortRef.current = null;
          setChatError({
            message: err.message,
            code: err.code,
            setupHint: err.setupHint,
            retryable: err.retryable ?? true,
          });
          onCoreStateChange('error');
          onAiStatusChanged?.(null);
          await onActivityChanged();
        },
      },
      controller.signal,
    );
  };

  const handleFileSelect = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setUploadingAttachment(true);
    setChatError(null);
    try {
      const ctx = await novaApi.previewAttachment(file);
      setAttachments((prev) => [...prev.slice(0, 4), ctx]);
    } catch (err) {
      setChatError({
        message: err instanceof Error ? err.message : 'Unable to attach file.',
      });
    } finally {
      setUploadingAttachment(false);
    }
  };

  const handleNewConversation = () => {
    if (isStreaming) handleStopStreaming();
    onSelectConversation(null);
    setConversationDetail(null);
    setChatError(null);
    setAttachments([]);
    setRecalledMemories([]);
    setRememberSuggestion(null);
    setMemorySavedNotice(null);
    setHistoryOpenMobile(false);
  };

  const handleToggleTemporary = () => {
    if (isStreaming) handleStopStreaming();
    setTemporaryMode((prev) => {
      const next = !prev;
      onSelectConversation(null);
      setConversationDetail(null);
      setRecalledMemories([]);
      setRememberSuggestion(null);
      return next;
    });
  };

  const handleApproveRemember = async () => {
    if (!rememberSuggestion || savingMemory) return;
    setSavingMemory(true);
    try {
      await novaApi.createMemory({
        content: rememberSuggestion,
        category: 'preference',
        source: 'chat_approved',
        source_conversation_id:
          conversationDetail && conversationDetail.id !== 'temporary'
            ? conversationDetail.id
            : null,
      });
      setMemorySavedNotice(`Saved to NOVA Memory: "${rememberSuggestion}"`);
      setRememberSuggestion(null);
      await onActivityChanged();
    } catch (err) {
      setChatError({
        message: err instanceof Error ? err.message : 'Unable to save memory.',
      });
    } finally {
      setSavingMemory(false);
    }
  };

  const handleRenameSubmit = async (id: string) => {
    const clean = renameValue.trim();
    if (!clean) {
      setRenamingId(null);
      return;
    }
    try {
      await novaApi.updateConversation(id, { title: clean });
      if (conversationDetail?.id === id) {
        setConversationDetail((prev) => (prev ? { ...prev, title: clean } : prev));
      }
      await onConversationsChanged();
    } catch (err) {
      setChatError({ message: err instanceof Error ? err.message : 'Rename failed.' });
    } finally {
      setRenamingId(null);
    }
  };

  const handleDeleteConversation = async (id: string) => {
    try {
      await novaApi.deleteConversation(id);
      if (activeConversationId === id) {
        onSelectConversation(null);
        setConversationDetail(null);
      }
      await Promise.all([onConversationsChanged(), onActivityChanged()]);
    } catch (err) {
      setChatError({ message: err instanceof Error ? err.message : 'Delete failed.' });
    }
  };

  const handleCopyMessage = async (msg: MessageRecord) => {
    try {
      await navigator.clipboard.writeText(msg.content);
      setCopiedMsgId(msg.id);
      window.setTimeout(() => setCopiedMsgId(null), 1600);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handleDeleteMessage = async (msg: MessageRecord) => {
    if (!conversationDetail || conversationDetail.id === 'pending') return;
    try {
      await novaApi.deleteMessage(conversationDetail.id, msg.id);
      setConversationDetail((prev) =>
        prev ? { ...prev, messages: prev.messages.filter((m) => m.id !== msg.id) } : prev,
      );
      await Promise.all([onConversationsChanged(), onActivityChanged()]);
    } catch (err) {
      setChatError({ message: err instanceof Error ? err.message : 'Unable to delete message.' });
    }
  };

  const messages = conversationDetail?.messages ?? [];
  const hasAssistantReply = messages.some((m) => m.role === 'assistant');

  const historyList = (
    <div className="flex flex-col h-full">
      <div className="p-3 border-b border-slate-800/80 space-y-2.5">
        <button
          type="button"
          onClick={handleNewConversation}
          className="w-full inline-flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-semibold transition-colors cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          New Conversation
        </button>
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search conversations..."
            aria-label="Search conversations"
            className="w-full rounded-lg bg-[#070B14]/80 border border-slate-800 focus:border-[#00D9FF]/60 pl-8 pr-3 py-1.5 text-xs text-[#E6F1FF] placeholder:text-[#94A3B8]/70"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {filteredConversations.length === 0 ? (
          <p className="text-xs text-[#94A3B8] text-center py-6 px-3">
            {searchQuery.trim() ? 'No matching conversations.' : 'No saved conversations yet.'}
          </p>
        ) : (
          filteredConversations.map((conv) => {
            const active = conv.id === activeConversationId;
            const isEditing = renamingId === conv.id;
            return (
              <div
                key={conv.id}
                className={`group rounded-xl border px-2.5 py-2 transition-colors ${
                  active
                    ? 'bg-[#00D9FF]/12 border-[#00D9FF]/35'
                    : 'bg-transparent hover:bg-[#111C2E]/70 border-transparent'
                }`}
              >
                {isEditing ? (
                  <div className="flex items-center gap-1">
                    <input
                      type="text"
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') void handleRenameSubmit(conv.id);
                        if (e.key === 'Escape') setRenamingId(null);
                      }}
                      autoFocus
                      aria-label="Rename conversation"
                      className="flex-1 min-w-0 bg-[#070B14] border border-[#00D9FF]/50 rounded px-2 py-1 text-xs text-[#E6F1FF]"
                    />
                    <button
                      type="button"
                      onClick={() => void handleRenameSubmit(conv.id)}
                      aria-label="Save title"
                      className="p-1 text-[#22C55E] hover:bg-slate-800 rounded cursor-pointer"
                    >
                      <Check className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ) : (
                  <div className="flex items-start justify-between gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        onSelectConversation(conv.id);
                        setHistoryOpenMobile(false);
                      }}
                      className="flex-1 min-w-0 text-left cursor-pointer"
                    >
                      <div className="text-xs font-medium text-[#E6F1FF] truncate">{conv.title}</div>
                      <div className="text-[10px] text-[#94A3B8] mt-0.5 flex items-center gap-1.5">
                        <span>{formatRelativeTime(conv.updated_at)}</span>
                        <span>&middot;</span>
                        <span className="truncate">{conv.message_count} msgs</span>
                      </div>
                    </button>
                    <div className="flex items-center gap-0.5 opacity-80 sm:opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity shrink-0">
                      <button
                        type="button"
                        onClick={() => {
                          setRenamingId(conv.id);
                          setRenameValue(conv.title);
                        }}
                        aria-label={`Rename ${conv.title}`}
                        className="p-1 rounded text-[#94A3B8] hover:text-[#67E8F9] hover:bg-slate-800 cursor-pointer"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDeleteConversation(conv.id)}
                        aria-label={`Delete ${conv.title}`}
                        className="p-1 rounded text-[#94A3B8] hover:text-[#EF4444] hover:bg-slate-800 cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <div className="h-[calc(100vh-5.5rem)] max-w-7xl mx-auto flex gap-4 relative">
      {/* Desktop Conversation Sidebar */}
      <aside className="hidden md:flex w-64 lg:w-72 shrink-0 nova-glass rounded-2xl overflow-hidden flex-col">
        {historyList}
      </aside>

      {/* Mobile Conversation Drawer */}
      {historyOpenMobile && (
        <div className="fixed inset-0 z-40 md:hidden flex" role="dialog" aria-modal="true" aria-label="Conversation history">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={() => setHistoryOpenMobile(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-72 max-w-[85vw] h-full bg-[#0D1525] border-r border-[#00D9FF]/20 flex flex-col">
            <div className="flex items-center justify-between px-3 py-2.5 border-b border-slate-800">
              <span className="text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
                Conversations
              </span>
              <button
                type="button"
                onClick={() => setHistoryOpenMobile(false)}
                aria-label="Close history"
                className="p-1 text-[#94A3B8] hover:text-[#E6F1FF] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="flex-1 min-h-0">{historyList}</div>
          </div>
        </div>
      )}

      {/* Main Chat Pane */}
      <section className="flex-1 min-w-0 nova-glass rounded-2xl flex flex-col overflow-hidden">
        {/* Chat Toolbar */}
        <div className="px-3.5 sm:px-5 py-3 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-2 bg-[#0D1525]/70">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setHistoryOpenMobile(true)}
              aria-label="Open conversation history"
              className="md:hidden p-1.5 rounded-lg text-[#94A3B8] hover:text-[#E6F1FF] bg-slate-800/70 cursor-pointer"
            >
              <History className="w-4 h-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-sm font-semibold text-[#E6F1FF] truncate">
                {conversationDetail?.title || 'NOVA Core Conversation'}
              </h1>
              <p className="text-[11px] text-[#94A3B8] truncate">
                Tone: {preferences.tone} &middot; Length: {preferences.response_length}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleToggleTemporary}
              disabled={isStreaming}
              title="Temporary chat is not saved to conversation history or NOVA Memory"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border cursor-pointer transition-colors ${
                temporaryMode
                  ? 'bg-[#F59E0B]/15 text-[#FDE68A] border-[#F59E0B]/45'
                  : 'bg-[#070B14] text-[#94A3B8] hover:text-[#E6F1FF] border-slate-800'
              }`}
            >
              <EyeOff className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">{temporaryMode ? 'Temporary On' : 'Temporary'}</span>
            </button>

            <label htmlFor="nova-routing-select" className="sr-only">
              Select routing mode
            </label>
            <select
              id="nova-routing-select"
              value={routingMode}
              onChange={(e) => setRoutingMode(e.target.value as RoutingMode)}
              disabled={isStreaming}
              title="Model routing mode (Auto, Local Ollama, Fast, Balanced, Advanced, Manual)"
              className="rounded-lg bg-[#070B14] border border-slate-700 text-xs text-[#67E8F9] px-2 py-1.5"
            >
              <option value="local">Local (Ollama)</option>
              <option value="auto">Auto Route</option>
              <option value="fast">Fast</option>
              <option value="balanced">Balanced</option>
              <option value="advanced">Advanced</option>
              <option value="manual">Manual</option>
            </select>

            <label htmlFor="nova-model-select" className="sr-only">
              Select AI model
            </label>
            <select
              id="nova-model-select"
              value={selectedModel}
              onChange={(e) => {
                const chosen = models.find((m) => m.id === e.target.value);
                setSelectedModel(e.target.value);
                if (chosen?.provider === 'ollama') {
                  setRoutingMode('local');
                }
              }}
              disabled={isStreaming}
              className="rounded-lg bg-[#070B14] border border-[#00D9FF]/25 text-xs text-[#E6F1FF] px-2.5 py-1.5 max-w-[230px]"
            >
              {models.length > 0 ? (
                models.map((m) => {
                  const statusSuffix =
                    m.availability_status === 'operational'
                      ? ' · Live'
                      : m.availability_status === 'degraded'
                        ? ' · Degraded'
                        : m.availability_status === 'rate_limited'
                          ? ' · Quota Limit'
                          : m.availability_status === 'unavailable'
                            ? ' · Unavailable'
                            : '';
                  return (
                    <option
                      key={m.id}
                      value={m.id}
                      disabled={m.availability_status === 'unavailable'}
                    >
                      {m.label} ({m.tier}){statusSuffix}
                    </option>
                  );
                })
              ) : (
                <option value={defaultModel}>{defaultModel}</option>
              )}
            </select>
          </div>
        </div>

        {/* Temporary Conversation Privacy Banner */}
        {temporaryMode && (
          <div className="px-4 py-2 bg-[#F59E0B]/10 border-b border-[#F59E0B]/30 text-xs text-[#FDE68A] flex items-center gap-2">
            <EyeOff className="w-3.5 h-3.5 text-[#F59E0B] shrink-0" />
            <span>
              Temporary Conversation Mode active &mdash; messages are not saved to history and NOVA
              Memory is paused for this session.
            </span>
          </div>
        )}

        {/* Recalled Memories Transparency Bar */}
        {!temporaryMode && recalledMemories.length > 0 && (
          <div className="px-4 py-2 bg-[#00D9FF]/8 border-b border-[#00D9FF]/20 text-xs text-[#67E8F9] flex flex-wrap items-center gap-2">
            <Brain className="w-3.5 h-3.5 shrink-0" />
            <span className="font-medium">NOVA Memory applied ({recalledMemories.length}):</span>
            {recalledMemories.slice(0, 2).map((m) => (
              <span
                key={m.id}
                className="px-2 py-0.5 rounded-md bg-[#070B14]/80 border border-[#00D9FF]/25 text-[11px] text-[#E6F1FF] max-w-[240px] truncate"
                title={m.content}
              >
                {m.content}
              </span>
            ))}
          </div>
        )}

        {/* User-Approved Memory Save Prompt */}
        {rememberSuggestion && (
          <div className="px-4 py-2.5 bg-[#00D9FF]/12 border-b border-[#00D9FF]/35 text-xs flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[#E6F1FF] min-w-0">
              <Brain className="w-4 h-4 text-[#00D9FF] shrink-0" />
              <span className="truncate">
                Save to NOVA Memory? <strong>&ldquo;{rememberSuggestion}&rdquo;</strong>
              </span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                disabled={savingMemory}
                onClick={() => void handleApproveRemember()}
                className="px-3 py-1 rounded-lg bg-[#00D9FF] text-[#070B14] font-semibold cursor-pointer"
              >
                {savingMemory ? 'Saving...' : 'Approve & Save'}
              </button>
              <button
                type="button"
                onClick={() => setRememberSuggestion(null)}
                className="px-2.5 py-1 rounded-lg bg-slate-800 text-[#94A3B8] hover:text-[#E6F1FF] cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}

        {memorySavedNotice && (
          <div className="px-4 py-2 bg-[#22C55E]/10 border-b border-[#22C55E]/30 text-xs text-[#86EFAC]">
            {memorySavedNotice}
          </div>
        )}

        {/* Fallback Active Notice */}
        {fallbackNotice && (
          <div className="px-4 py-2 bg-[#F59E0B]/12 border-b border-[#F59E0B]/35 text-xs text-[#FDE68A] flex items-center justify-between gap-2">
            <span className="break-words">{fallbackNotice}</span>
            <button
              type="button"
              onClick={() => setFallbackNotice(null)}
              aria-label="Dismiss fallback notice"
              className="text-[#FDE68A]/80 hover:text-[#FDE68A] shrink-0 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Executed Autonomous Actions Strip */}
        {recentActions.length > 0 && (
          <div
            data-testid="autonomous-actions-strip"
            className="px-4 py-2.5 bg-[#22C55E]/10 border-b border-[#22C55E]/30 text-xs flex flex-wrap items-center justify-between gap-2"
          >
            <div className="flex flex-wrap items-center gap-2 min-w-0">
              <Zap className="w-3.5 h-3.5 text-[#00D9FF] shrink-0" />
              <span className="font-semibold text-[#67E8F9]">Autonomous Actions:</span>
              {recentActions.map((act, idx) => (
                <span
                  key={`${act.tool}-${idx}`}
                  title={act.detail}
                  className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border text-[11px] font-medium ${
                    act.status === 'success'
                      ? 'bg-[#22C55E]/15 text-[#86EFAC] border-[#22C55E]/35'
                      : act.status === 'queued_approval'
                        ? 'bg-[#F59E0B]/15 text-[#FDE68A] border-[#F59E0B]/35'
                        : act.status === 'blocked' || act.status === 'offline'
                          ? 'bg-[#EF4444]/15 text-[#FCA5A5] border-[#EF4444]/35'
                          : 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35'
                  }`}
                >
                  {act.label}
                </span>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setRecentActions([])}
              aria-label="Dismiss action summary"
              className="text-[#94A3B8] hover:text-[#E6F1FF] shrink-0 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Unconfigured Key Notice */}
        {!aiConfigured && (
          <div className="px-4 py-2.5 bg-[#F59E0B]/10 border-b border-[#F59E0B]/30 text-xs text-[#FDE68A] flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-[#F59E0B] shrink-0" />
            <span>
              Gemini API is currently unconfigured. Set <code className="text-[#67E8F9]">GEMINI_API_KEY</code> in{' '}
              <code className="text-[#67E8F9]">backend/.env</code> and restart the backend for live responses.
            </span>
          </div>
        )}

        {/* Messages Scroll Region */}
        <div className="flex-1 overflow-y-auto px-3.5 sm:px-6 py-5 space-y-5">
          {loadingConversation ? (
            <div className="h-full flex items-center justify-center text-xs text-[#94A3B8]">
              Loading conversation history...
            </div>
          ) : messages.length === 0 && !isStreaming ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-xl mx-auto py-6">
              <NovaCore
                state={aiConfigured ? 'standby' : 'awaiting_approval'}
                size="sm"
                intensity={preferences.animation_intensity}
                reducedMotion={preferences.reduced_motion}
                label={aiConfigured ? 'NOVA Core Ready' : 'API Key Required'}
              />
              <h2 className="mt-4 text-lg font-semibold text-[#E6F1FF]">
                How can I assist you, {preferences.preferred_name}?
              </h2>
              <p className="text-xs sm:text-sm text-[#94A3B8] mt-1 leading-relaxed">
                Ask questions, debug code, analyse plain-text attachments, or plan your work.
                Conversations persist locally in SQLite during Phase 1.
              </p>

              <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full">
                {SUGGESTED_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendPrompt(prompt)}
                    className="text-left rounded-xl bg-[#070B14]/70 hover:bg-[#111C2E] border border-slate-800 hover:border-[#00D9FF]/40 p-3 text-xs text-[#94A3B8] hover:text-[#E6F1FF] transition-colors cursor-pointer"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-[#00D9FF] mb-1.5" />
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {messages.map((msg) => {
                const isUser = msg.role === 'user';
                return (
                  <article
                    key={msg.id}
                    className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                  >
                    <div
                      className={`max-w-[92%] sm:max-w-[82%] rounded-2xl px-4 py-3 ${
                        isUser
                          ? 'bg-[#00D9FF]/14 border border-[#00D9FF]/35 text-[#E6F1FF]'
                          : 'bg-[#0D1525]/95 border border-slate-800 text-[#E6F1FF]'
                      }`}
                    >
                      {msg.attachments.length > 0 && (
                        <div className="mb-2 flex flex-wrap gap-1.5">
                          {msg.attachments.map((att, idx) => (
                            <span
                              key={`${att.filename}-${idx}`}
                              className="inline-flex items-center gap-1.5 text-[11px] px-2 py-0.5 rounded-md bg-[#070B14]/80 border border-slate-700 text-[#67E8F9]"
                            >
                              <FileText className="w-3 h-3" />
                              {att.filename}
                              {att.processing_status === 'phase_6_pending' && (
                                <span className="text-[#F59E0B]">(P6 RAG pending)</span>
                              )}
                            </span>
                          ))}
                        </div>
                      )}

                      {isUser ? (
                        <p className="text-sm whitespace-pre-wrap break-words leading-relaxed">
                          {msg.content}
                        </p>
                      ) : (
                        <MarkdownContent content={msg.content} />
                      )}
                    </div>

                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8] px-1">
                      <span>{isUser ? preferences.preferred_name : 'NOVA Core'}</span>
                      <span>&middot;</span>
                      <span>
                        {new Date(msg.created_at).toLocaleTimeString(undefined, {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </span>
                      {!isUser && msg.model && (
                        <>
                          <span>&middot;</span>
                          <span className="font-mono text-[10px] text-[#38BDF8]">{msg.model}</span>
                        </>
                      )}
                      {!isUser && msg.latency_ms !== null && (
                        <>
                          <span>&middot;</span>
                          <span>{msg.latency_ms} ms</span>
                        </>
                      )}
                      {!isUser && msg.token_usage?.total_tokens && (
                        <>
                          <span>&middot;</span>
                          <span>{msg.token_usage.total_tokens} tok</span>
                        </>
                      )}
                      {!isUser && (
                        <>
                          <button
                            type="button"
                            onClick={() => void handleCopyMessage(msg)}
                            className="inline-flex items-center gap-1 hover:text-[#67E8F9] transition-colors cursor-pointer"
                          >
                            {copiedMsgId === msg.id ? (
                              <Check className="w-3 h-3 text-[#22C55E]" />
                            ) : (
                              <Copy className="w-3 h-3" />
                            )}
                            {copiedMsgId === msg.id ? 'Copied' : 'Copy'}
                          </button>
                          {preferences.voice_enabled && !preferences.voice_muted && (
                            <button
                              type="button"
                              onClick={() => void onSpeakText(msg.content)}
                              className="inline-flex items-center gap-1 hover:text-[#67E8F9] transition-colors cursor-pointer"
                            >
                              <Volume2 className="w-3 h-3" />
                              Speak
                            </button>
                          )}
                        </>
                      )}
                      {conversationDetail && conversationDetail.id !== 'pending' && (
                        <button
                          type="button"
                          onClick={() => void handleDeleteMessage(msg)}
                          aria-label="Delete message"
                          className="inline-flex items-center gap-1 hover:text-[#EF4444] transition-colors cursor-pointer"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}

              {/* Streaming Assistant Output */}
              {isStreaming && (
                <article className="flex flex-col items-start">
                  <div className="max-w-[92%] sm:max-w-[82%] min-w-0 rounded-2xl px-4 py-3 bg-[#0D1525]/95 border border-[#00D9FF]/35 text-[#E6F1FF] break-words">
                    {streamingText ? (
                      <MarkdownContent content={streamingText} />
                    ) : (
                      <div className="flex items-center gap-2 text-xs text-[#67E8F9]">
                        <span className="w-2 h-2 rounded-full bg-[#00D9FF] animate-pulse shrink-0" />
                        <span>
                          {retryProgress ||
                            `NOVA Core is generating via ${streamingModel || selectedModel}...`}
                        </span>
                      </div>
                    )}
                  </div>
                </article>
              )}

              {/* Error Recovery Banner with Retry Response */}
              {chatError && (
                <div
                  role="alert"
                  className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-3.5 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="font-semibold text-[#FCA5A5] flex items-start gap-1.5 min-w-0">
                      <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                      <span className="break-words">{chatError.message}</span>
                    </div>
                    {chatError.code && (
                      <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-[#070B14]/70 text-[#FCA5A5] shrink-0">
                        {chatError.code}
                      </span>
                    )}
                  </div>
                  {chatError.partialContent && (
                    <div className="rounded-lg bg-[#070B14]/80 border border-slate-800 p-2.5 text-[#E6F1FF]/85">
                      <div className="text-[10px] uppercase tracking-wider text-[#F59E0B] mb-1">
                        Preserved partial output before stream interruption:
                      </div>
                      <p className="whitespace-pre-wrap break-words">{chatError.partialContent}</p>
                    </div>
                  )}
                  {chatError.setupHint && (
                    <p className="text-[#E6F1FF]/85 leading-relaxed">{chatError.setupHint}</p>
                  )}
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {lastFailedPrompt && chatError.retryable !== false && (
                      <button
                        type="button"
                        onClick={handleRetryFailed}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] font-semibold text-xs cursor-pointer"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                        Retry Response
                      </button>
                    )}
                    {!lastFailedPrompt && hasAssistantReply && (
                      <button
                        type="button"
                        onClick={() => void handleRegenerate()}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] font-semibold text-xs cursor-pointer"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                        Retry Response
                      </button>
                    )}
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </>
          )}
        </div>

        {/* Composer Area */}
        <div className="p-3 sm:p-4 border-t border-slate-800/80 bg-[#0D1525]/70 space-y-2.5">
          {/* Action bar: Stop or Regenerate */}
          {(isStreaming || hasAssistantReply) && (
            <div className="flex items-center justify-end gap-2">
              {isStreaming ? (
                <button
                  type="button"
                  onClick={handleStopStreaming}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-[#EF4444]/15 hover:bg-[#EF4444]/25 text-[#FCA5A5] border border-[#EF4444]/40 text-xs font-medium cursor-pointer"
                >
                  <Square className="w-3 h-3 fill-current" />
                  Stop Generating
                </button>
              ) : (
                hasAssistantReply && (
                  <button
                    type="button"
                    onClick={() => void handleRegenerate()}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-[#111C2E] hover:bg-slate-800 text-[#94A3B8] hover:text-[#67E8F9] border border-slate-700 text-xs font-medium cursor-pointer"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Regenerate Response
                  </button>
                )
              )}
            </div>
          )}

          {/* Attached File Chips */}
          {attachments.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {attachments.map((att, idx) => (
                <div
                  key={`${att.filename}-${idx}`}
                  className="inline-flex items-center gap-2 px-2.5 py-1 rounded-lg bg-[#070B14] border border-[#00D9FF]/30 text-xs"
                >
                  <FileText className="w-3.5 h-3.5 text-[#00D9FF] shrink-0" />
                  <span className="text-[#E6F1FF] max-w-[160px] truncate">{att.filename}</span>
                  <span className="text-[#94A3B8] text-[10px]">{formatBytes(att.size_bytes)}</span>
                  {att.processing_status === 'phase_6_pending' && (
                    <span className="text-[10px] text-[#F59E0B] font-mono">Phase 6 RAG</span>
                  )}
                  <button
                    type="button"
                    onClick={() => setAttachments((prev) => prev.filter((_, i) => i !== idx))}
                    aria-label={`Remove ${att.filename}`}
                    className="text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {micActive && (
            <div className="rounded-lg bg-[#EF4444]/10 border border-[#EF4444]/35 px-3 py-1.5 text-xs text-[#FCA5A5] flex items-center justify-between gap-2">
              <span className="truncate">
                Listening{interimTranscript ? `: "${interimTranscript}"` : '...'}
              </span>
              <button
                type="button"
                onClick={onStopVoice}
                className="text-[11px] font-semibold underline shrink-0 cursor-pointer"
              >
                Stop &amp; Send
              </button>
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex items-end gap-2">
            <input
              ref={fileInputRef}
              type="file"
              onChange={(e) => void handleFileSelect(e)}
              className="hidden"
              accept=".txt,.md,.json,.csv,.py,.ts,.tsx,.js,.jsx,.yaml,.yml,.log,.pdf,.docx,.xlsx,.png,.jpg,.jpeg,.webp"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploadingAttachment || isStreaming}
              title="Attach text/code file for Phase 1 context (full PDF/DOCX RAG arrives in Phase 6)"
              aria-label="Attach file"
              className="p-2.5 rounded-xl bg-[#111C2E] hover:bg-slate-800 text-[#94A3B8] hover:text-[#67E8F9] border border-slate-700/80 disabled:opacity-50 cursor-pointer shrink-0"
            >
              <Paperclip className="w-4 h-4" />
            </button>

            {preferences.voice_enabled && (
              <button
                type="button"
                onClick={() => (micActive ? onStopVoice() : void onStartVoice())}
                disabled={isStreaming}
                title={micActive ? 'Stop listening & send' : 'Voice input (Alt+V)'}
                aria-label={micActive ? 'Stop voice input' : 'Start voice input'}
                className={`p-2.5 rounded-xl border disabled:opacity-50 cursor-pointer shrink-0 transition-colors ${
                  micActive
                    ? 'bg-[#EF4444]/20 text-[#FCA5A5] border-[#EF4444]/50'
                    : 'bg-[#111C2E] hover:bg-slate-800 text-[#67E8F9] border-[#00D9FF]/30'
                }`}
              >
                <Mic className={`w-4 h-4 ${micActive ? 'animate-pulse' : ''}`} />
              </button>
            )}

            <label htmlFor="nova-chat-input" className="sr-only">
              Message NOVA Core
            </label>
            <textarea
              id="nova-chat-input"
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={isStreaming}
              placeholder="Message NOVA Core... (Enter to send, Shift+Enter for newline)"
              className="flex-1 min-w-0 resize-none rounded-xl bg-[#070B14]/90 border border-[#00D9FF]/25 focus:border-[#00D9FF] px-3.5 py-2.5 text-sm text-[#E6F1FF] placeholder:text-[#94A3B8]/70 max-h-36"
            />

            <button
              type="submit"
              disabled={!input.trim() || isStreaming}
              aria-label="Send message"
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] disabled:opacity-45 disabled:cursor-not-allowed text-[#070B14] font-semibold text-sm transition-colors cursor-pointer shrink-0"
            >
              <Send className="w-4 h-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </div>
      </section>
    </div>
  );
}
