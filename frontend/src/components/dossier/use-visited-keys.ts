import { useCallback, useState } from "react";

export function useVisitedKeys<Key>() {
  const [visited, setVisited] = useState(() => new Set<Key>());
  const visit = useCallback((key: Key) => {
    setVisited((previous) => previous.has(key) ? previous : new Set(previous).add(key));
  }, []);
  return { visited, visit };
}
