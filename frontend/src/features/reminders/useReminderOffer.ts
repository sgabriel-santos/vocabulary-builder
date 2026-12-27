import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useEffectEvent, useRef, useState, type MouseEvent } from "react";

import { $api, meQueryOptions } from "@/api/client";
import type { components } from "@/api/schema";
import { progressQueryOptions } from "@/features/progress/queries";

import { cancelActivation } from "./device";
import { markOffered, wasOffered } from "./marker";
import { remindersQueryOptions } from "./queries";
import { useDevice } from "./useDevice";

const CELEBRATION_DELAY_MS = 3_000;
const DELAY_MS = 1_500;

export type ReminderOfferKind = components["schemas"]["OfferKind"] | "other_device";

export type Destination =
  { to: "/" } | { to: "/practice" } | { to: "/review"; search: { extend: true } };

interface Offer {
  kind: ReminderOfferKind;
  publicKey: string;
  time: string;
  streak: number;
}

function delayFor(celebrated: boolean): number {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return celebrated && !still ? CELEBRATION_DELAY_MS : DELAY_MS;
}

/** A oferta de lembretes no fim da sessão: quando abrir e o que fazer com a resposta (§6.9). */
export function useReminderOffer({ celebrated, paused }: { celebrated: boolean; paused: boolean }) {
  const navigate = useNavigate();
  const reminders = useQuery({ ...remindersQueryOptions(), refetchOnMount: "always" });
  const progress = useQuery({ ...progressQueryOptions(), refetchOnMount: "always" });
  const userId = useQuery({ ...meQueryOptions(), staleTime: "static" }).data?.id;
  const device = useDevice();
  const record = $api.useMutation("post", "/api/v1/reminders/offers");

  const [due, setDue] = useState(false);
  const [tapped, setTapped] = useState(false);
  const [offer, setOffer] = useState<Offer | null>(null);
  const [closed, setClosed] = useState(false);
  const [phase, setPhase] = useState<"idle" | "waiting" | "failed">("idle");
  const [confirmed, setConfirmed] = useState(false);
  const answered = useRef(false);
  const recorded = useRef(false);
  const destination = useRef<Destination | null>(null);

  function available(): Offer | null {
    const data = reminders.isFetchedAfterMount && !reminders.isError ? reminders.data : undefined;
    const publicKey = data?.vapid_public_key;
    if (!data || !publicKey || userId === undefined || device.status !== "inactive") return null;
    const kind =
      data.offer ?? (data.status === "on" && !wasOffered(userId) ? "other_device" : null);
    if (!kind) return null;
    // O título da segunda oferta leva o número da ofensiva de agora, não o do cache.
    const fresh = progress.isFetchedAfterMount && !progress.isError;
    const streak = fresh ? (progress.data?.current_streak ?? 0) : 0;
    if (kind === "second" && streak === 0) return null;
    return { kind, publicKey, time: data.reminder_time, streak };
  }

  // Fixada na abertura: registrar a oferta muda a resposta da API com o painel aberto.
  const next = offer ? null : available();
  if (next && !paused && (due || tapped)) setOffer(next);
  const open = offer !== null && !closed;

  useEffect(() => {
    const timer = setTimeout(() => {
      setDue(true);
    }, delayFor(celebrated));
    return () => {
      clearTimeout(timer);
    };
  }, [celebrated]);

  const { mutate } = record;
  useEffect(() => {
    if (!offer || recorded.current) return;
    recorded.current = true;
    if (offer.kind !== "other_device") mutate({ body: { offer: offer.kind } });
    else if (userId !== undefined) markOffered(userId);
  }, [offer, userId, mutate]);

  function close() {
    answered.current = true;
    setClosed(true);
    if (destination.current) void navigate(destination.current);
  }

  function dismiss() {
    if (answered.current) return;
    cancelActivation();
    close();
  }

  // O voltar do Android fecha o painel em vez de sair da tela.
  const onBack = useEffectEvent(dismiss);
  useEffect(() => {
    if (!open || !("CloseWatcher" in window)) return;
    const watcher = new CloseWatcher();
    watcher.onclose = () => {
      onBack();
    };
    return () => {
      watcher.destroy();
    };
  }, [open]);

  return {
    open,
    offer,
    waiting: phase === "waiting",
    failed: phase === "failed",
    confirmedTime: confirmed ? offer?.time : undefined,
    dismiss,
    /** Chamar direto no toque: o pedido do sistema não aceita um `await` antes. */
    accept() {
      if (!offer) return;
      setPhase("waiting");
      void device.activate(offer.publicKey).then((result) => {
        if (answered.current) return;
        if (result === "failed") {
          setPhase("failed");
          return;
        }
        if (result === "active") setConfirmed(true);
        close();
      });
    },
    /** Toque num botão da tela antes da hora: a oferta vem primeiro, o destino depois. */
    intercept(to: Destination) {
      return (event: MouseEvent) => {
        if (offer || paused || !available()) return;
        event.preventDefault();
        destination.current = to;
        setTapped(true);
      };
    },
  };
}
