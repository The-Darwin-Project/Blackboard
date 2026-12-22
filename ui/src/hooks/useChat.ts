// BlackBoard/ui/src/hooks/useChat.ts
// @ai-rules:
// 1. [Constraint]: <= 100 lines. Dual-transport chat hook (WS when connected, REST createChatEvent fallback).
// 2. [Contract]: Preserve exact 3-arg createChatEvent call arity when image & attachments are both absent/empty.
// 3. [Pattern]: REST `followup_created` (reply to a CLOSED event) -> onEventCreated(new id) so callers navigate.
/**
 * Chat hook -- sends messages via WebSocket for real-time processing.
 * Falls back to HTTP POST if WebSocket is not available.
 */
import { useCallback } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { createChatEvent } from '../api/client';
import type { TurnAttachment } from '../api/types';

interface ChatParams {
  message: string;
  service?: string;
  image?: string;
  eventId?: string;
  attachments?: TurnAttachment[];
}

export function useChat(wsSend?: (data: object) => void, onEventCreated?: (eventId: string) => void) {
  const queryClient = useQueryClient();

  const httpMutation = useMutation({
    mutationFn: (params: ChatParams) => {
      const hasAtts = Boolean(params.attachments && params.attachments.length > 0);
      if (!params.image && !hasAtts) {
        return createChatEvent(params.message, params.service, params.eventId);
      }
      return createChatEvent(params.message, params.service, params.eventId, {
        ...(params.image ? { image: params.image } : {}),
        ...(hasAtts ? { attachments: params.attachments } : {}),
      });
    },
    onSuccess: (data, params) => {
      queryClient.invalidateQueries({ queryKey: ['activeEvents'] });
      if (data?.status === 'followup_created' && data.event_id) onEventCreated?.(data.event_id);
      if (params.eventId) {
        queryClient.invalidateQueries({ queryKey: ['eventDocument', params.eventId] });
      }
    },
  });

  const sendMessage = useCallback(
    (
      message: string,
      service?: string,
      image?: string,
      eventId?: string,
      attachments?: TurnAttachment[],
    ) => {
      const hasAtts = Boolean(attachments && attachments.length > 0);
      if (wsSend) {
        wsSend({
          type: 'chat',
          message,
          service: service || 'general',
          ...(image ? { image } : {}),
          ...(hasAtts ? { attachments } : {}),
        });
      } else {
        httpMutation.mutate({ message, service, image, eventId, attachments });
      }
    },
    [wsSend, httpMutation],
  );

  return { sendMessage, isPending: httpMutation.isPending };
}
