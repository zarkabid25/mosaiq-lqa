"use client";

const JOB_QUEUE_COUNT_UPDATED_EVENT = "jobQueueCountUpdated";
const JOB_QUEUE_COUNT_ADJUSTED_EVENT = "jobQueueCountAdjusted";
const JOB_QUEUE_REFRESH_REQUESTED_EVENT = "jobQueueRefreshRequested";

export function emitJobQueueCountUpdated(count: number) {
  if (typeof window === "undefined") return;

  window.dispatchEvent(
    new CustomEvent(JOB_QUEUE_COUNT_UPDATED_EVENT, {
      detail: { count },
    }),
  );
}

export function adjustJobQueueCount(delta: number) {
  if (typeof window === "undefined") return;

  window.dispatchEvent(
    new CustomEvent(JOB_QUEUE_COUNT_ADJUSTED_EVENT, {
      detail: { delta },
    }),
  );
}

export function requestJobQueueRefresh() {
  if (typeof window === "undefined") return;

  window.dispatchEvent(new CustomEvent(JOB_QUEUE_REFRESH_REQUESTED_EVENT));
}

export function addJobQueueCountUpdatedListener(
  listener: (count: number) => void,
) {
  if (typeof window === "undefined") {
    return () => {};
  }

  const handler = (event: Event) => {
    const count = Number((event as CustomEvent<{ count?: number }>).detail?.count);
    listener(Number.isFinite(count) ? count : 0);
  };

  window.addEventListener(JOB_QUEUE_COUNT_UPDATED_EVENT, handler as EventListener);
  return () =>
    window.removeEventListener(
      JOB_QUEUE_COUNT_UPDATED_EVENT,
      handler as EventListener,
    );
}

export function addJobQueueCountAdjustedListener(
  listener: (delta: number) => void,
) {
  if (typeof window === "undefined") {
    return () => {};
  }

  const handler = (event: Event) => {
    const delta = Number((event as CustomEvent<{ delta?: number }>).detail?.delta);
    listener(Number.isFinite(delta) ? delta : 0);
  };

  window.addEventListener(
    JOB_QUEUE_COUNT_ADJUSTED_EVENT,
    handler as EventListener,
  );
  return () =>
    window.removeEventListener(
      JOB_QUEUE_COUNT_ADJUSTED_EVENT,
      handler as EventListener,
    );
}

export function addJobQueueRefreshRequestedListener(listener: () => void) {
  if (typeof window === "undefined") {
    return () => {};
  }

  window.addEventListener(
    JOB_QUEUE_REFRESH_REQUESTED_EVENT,
    listener as EventListener,
  );
  return () =>
    window.removeEventListener(
      JOB_QUEUE_REFRESH_REQUESTED_EVENT,
      listener as EventListener,
    );
}
