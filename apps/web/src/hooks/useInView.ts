import { useEffect, useRef, type RefObject } from 'react';

/**
 * Ref para el sentinel de scroll infinito: llama onEnter cuando el elemento
 * entra en viewport (pre-carga con rootMargin 320px). El handler vive en un
 * ref para no re-crear el observer en cada render.
 */
export function useInView<T extends Element>(onEnter: () => void): RefObject<T> {
  const ref = useRef<T>(null as T | null);
  const handlerRef = useRef(onEnter);
  handlerRef.current = onEnter;

  useEffect(() => {
    const element = ref.current;
    if (element === null || typeof IntersectionObserver === 'undefined') {
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          handlerRef.current();
        }
      },
      { rootMargin: '320px 0px' },
    );
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, []);

  return ref;
}
