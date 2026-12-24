import { useEffect, useRef, useState } from "react";

/** Reveals elements subtly once they enter the viewport (instant under reduced motion). */
export function useRevealOnScroll<T extends HTMLElement>(reducedMotion = false) {
  const ref = useRef<T | null>(null);
  const [visible, setVisible] = useState<boolean>(reducedMotion);

  useEffect(() => {
    if (reducedMotion) {
      setVisible(true);
      return;
    }
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { threshold: 0.14 }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [reducedMotion]);

  return { ref, visible };
}
