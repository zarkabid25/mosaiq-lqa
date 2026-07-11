import { useState, useRef, useCallback } from "react";
import { getLanguages, Language } from "@/services/langService";

export function useLanguageSelection(
  initialSourceId?: number,
  initialTargetId?: number
) {
  const [sourceLanguages, setSourceLanguages] = useState<Language[]>([]);
  const [targetLanguages, setTargetLanguages] = useState<Language[]>([]);

  const [loadingLangs, setLoadingLangs] = useState(false);
  const [langError, setLangError] = useState<string | null>(null);

  const [sourceOpen, setSourceOpen] = useState(false);
  const [targetOpen, setTargetOpen] = useState(false);
  const [sourceSel, setSourceSel] = useState<number | undefined>(
    initialSourceId as number | undefined
  );
  const [targetSel, setTargetSel] = useState<number | undefined>(
    initialTargetId as number | undefined
  );

  // Search states
  const [sourceSearch, setSourceSearch] = useState("");
  const [targetSearch, setTargetSearch] = useState("");
  const [searchTimeout, setSearchTimeout] = useState<NodeJS.Timeout | null>(null);
  const [isSearching, setIsSearching] = useState(false);

  // Pagination states
  const [sourcePage, setSourcePage] = useState(1);
  const [targetPage, setTargetPage] = useState(1);
  const [hasMoreSource, setHasMoreSource] = useState(true);
  const [hasMoreTarget, setHasMoreTarget] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);

  // Refs for infinite scroll
  const sourceScrollRef = useRef<HTMLDivElement>(null);
  const targetScrollRef = useRef<HTMLDivElement>(null);

  // Fetch languages
  const fetchLanguages = async (
    searchQuery = "",
    type: 'source' | 'target' = 'source',
    page = 1,
    append = false
  ) => {
    try {
      if (!append) {
        setIsSearching(true);
      } else {
        setIsLoadingMore(true);
      }

      const langData = await getLanguages(searchQuery, page, 20);
      const items = langData?.data || [];
      const hasNext = langData?.pagination?.has_next || false;

      if (type === 'source') {
        if (append) {
          setSourceLanguages(prev => {
            const existingIds = new Set(prev.map(l => l.id));
            const newItems = items.filter(l => !existingIds.has(l.id));
            return [...prev, ...newItems];
          });
        } else {
          setSourceLanguages(items);
        }
        setHasMoreSource(hasNext);
      } else {
        if (append) {
          setTargetLanguages(prev => {
            const existingIds = new Set(prev.map(l => l.id));
            const newItems = items.filter(l => !existingIds.has(l.id));
            return [...prev, ...newItems];
          });
        } else {
          setTargetLanguages(items);
        }
        setHasMoreTarget(hasNext);
      }
    } catch (error) {
      console.error("Error fetching languages:", error);
      setLangError("Failed to load languages");
      if (!append) {
        if (type === 'source') setSourceLanguages([]);
        else setTargetLanguages([]);
      }
    } finally {
      setIsSearching(false);
      setIsLoadingMore(false);
      setLoadingLangs(false);
    }
  };

  const searchLanguages = (searchQuery: string, type: 'source' | 'target') => {
    if (type === 'source') {
      setSourceSearch(searchQuery);
      setSourcePage(1);
    } else {
      setTargetSearch(searchQuery);
      setTargetPage(1);
    }

    if (searchTimeout) clearTimeout(searchTimeout);

    const timeout = setTimeout(() => {
      fetchLanguages(searchQuery, type, 1, false);
    }, 300);

    setSearchTimeout(timeout);
  };

  const handleScroll = useCallback((
    e: React.UIEvent<HTMLDivElement>,
    type: 'source' | 'target'
  ) => {
    const target = e.currentTarget;
    const scrollPercentage = (target.scrollTop + target.clientHeight) / target.scrollHeight;

    if (scrollPercentage > 0.8 && !isLoadingMore) {
      if (type === 'source' && hasMoreSource) {
        const nextPage = sourcePage + 1;
        setSourcePage(nextPage);
        fetchLanguages(sourceSearch, 'source', nextPage, true);
      } else if (type === 'target' && hasMoreTarget) {
        const nextPage = targetPage + 1;
        setTargetPage(nextPage);
        fetchLanguages(targetSearch, 'target', nextPage, true);
      }
    }
  }, [isLoadingMore, hasMoreSource, hasMoreTarget, sourcePage, targetPage, sourceSearch, targetSearch]);

  const reset = () => {
    setSourceSearch("");
    setTargetSearch("");
    setSourceOpen(false);
    setTargetOpen(false);
  };

  // Add a language to the list if it doesn't exist
  const ensureLanguageInList = (language: Language, type: 'source' | 'target') => {
    if (type === 'source') {
      setSourceLanguages(prev => {
        const exists = prev.some(l => l.id === language.id);
        if (exists) return prev;
        return [language, ...prev];
      });
    } else {
      setTargetLanguages(prev => {
        const exists = prev.some(l => l.id === language.id);
        if (exists) return prev;
        return [language, ...prev];
      });
    }
  };

  return {
    // Source language
    sourceLanguages,
    sourceOpen,
    setSourceOpen,
    sourceSel,
    setSourceSel,
    sourceSearch,
    sourceScrollRef,
    
    // Target language
    targetLanguages,
    targetOpen,
    setTargetOpen,
    targetSel,
    setTargetSel,
    targetSearch,
    targetScrollRef,
    
    // Common
    loadingLangs,
    langError,
    isSearching,
    isLoadingMore,
    hasMoreSource,
    hasMoreTarget,
    
    // Methods
    fetchLanguages,
    searchLanguages,
    handleScroll,
    reset,
    ensureLanguageInList,
  };
}

