"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import type { DemoBundle, Stage } from "@/lib/demo";
import { tourSteps } from "@/lib/tour";

const HIGHLIGHT = ["ring-2", "ring-accent", "ring-offset-4", "ring-offset-[#0b0d10]", "rounded-lg"];

/** Plays the tour in a panel at the bottom of the screen and highlights what each step is about. */
export function GuidedTour({
  data,
  onStage,
  onClose,
}: {
  data: DemoBundle;
  onStage: (stage: Stage) => void;
  onClose: () => void;
}) {
  const steps = useMemo(() => tourSteps(data), [data]);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [elapsed, setElapsed] = useState(0);
  const title = useRef<HTMLHeadingElement>(null);
  const step = steps[index];
  const last = index === steps.length - 1;

  const go = (next: number) => {
    setIndex(Math.min(Math.max(next, 0), steps.length - 1));
    setElapsed(0);
  };

  useEffect(() => {
    if (step.stage) onStage(step.stage);
    title.current?.focus({ preventScroll: true });
    // Wait a frame so the stage's content is on the page before it is measured.
    const frame = requestAnimationFrame(() => {
      const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const target = document.querySelector(`[data-tour="${step.target}"]`);
      target?.classList.add(...HIGHLIGHT);
      const top = (target?.getBoundingClientRect().top ?? 0) + window.scrollY - 24;
      window.scrollTo({ top, behavior: calm ? "auto" : "smooth" });
    });
    return () => {
      cancelAnimationFrame(frame);
      document.querySelector(`[data-tour="${step.target}"]`)?.classList.remove(...HIGHLIGHT);
    };
  }, [onStage, step]);

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setElapsed((seconds) => seconds + 1), 1000);
    return () => clearInterval(timer);
  }, [playing]);

  useEffect(() => {
    if (elapsed < step.seconds) return;
    if (last) setPlaying(false);
    else {
      setIndex(index + 1);
      setElapsed(0);
    }
  }, [elapsed, index, last, step.seconds]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      else if (event.key === "ArrowRight") go(index + 1);
      else if (event.key === "ArrowLeft") go(index - 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <div
      role="region"
      aria-label="Guided tour"
      className="fixed inset-x-0 bottom-0 z-50 border-t border-accent bg-panel shadow-2xl"
    >
      <div className="h-1 bg-border" aria-hidden="true">
        <div
          className="h-1 bg-accent"
          style={{ width: `${(Math.min(elapsed, step.seconds) / step.seconds) * 100}%` }}
        />
      </div>
      <div className="mx-auto max-w-3xl space-y-3 p-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs text-muted">
              Step {index + 1} of {steps.length}
            </p>
            <h2 ref={title} tabIndex={-1} className="text-base font-semibold outline-none">
              {step.title}
            </h2>
          </div>
          <button className="btn min-h-11" onClick={onClose}>
            End tour
          </button>
        </div>
        <p className="text-sm leading-6" aria-live="polite">
          {step.body}
        </p>
        <div className="flex flex-wrap gap-2">
          <button className="btn min-h-11" onClick={() => go(index - 1)} disabled={index === 0}>
            Back
          </button>
          <button className="btn min-h-11" onClick={() => setPlaying(!playing)} disabled={last && !playing}>
            {playing ? "Pause" : "Play"}
          </button>
          <button className="btn btn-primary min-h-11" onClick={last ? onClose : () => go(index + 1)}>
            {last ? "Finish" : "Next"}
          </button>
        </div>
      </div>
    </div>
  );
}
