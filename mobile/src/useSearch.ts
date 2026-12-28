import AsyncStorage from '@react-native-async-storage/async-storage';
import { useCallback, useEffect, useState } from 'react';

import { ApiError, createSearch, getSearch, type Search, type SearchRequest } from './api';

const KEY = 'current-search-id';

const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Something went wrong. Please try again.';

/** Submits a search and polls until it finishes, including after the app is reopened. */
export function useSearch() {
  const [id, setId] = useState<string | null>(null);
  const [search, setSearch] = useState<Search | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const reset = useCallback(() => {
    setId(null);
    setSearch(null);
    setOffline(false);
    AsyncStorage.removeItem(KEY).catch(() => {});
  }, []);

  useEffect(() => {
    AsyncStorage.getItem(KEY)
      .then((saved) => saved && setId((current) => current ?? saved))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!id) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const poll = async () => {
      let wait = 5;
      try {
        const reply = await getSearch(id);
        if (stopped) return;
        setOffline(false);
        if (reply.search.status === 'failed') {
          setError("We couldn't finish that search. Please try again.");
          reset();
          return;
        }
        setSearch(reply.search);
        if (reply.search.status === 'succeeded') return;
        wait = reply.retryAfter;
      } catch (caught) {
        if (stopped) return;
        if (!(caught instanceof ApiError && caught.temporary)) {
          setError(messageOf(caught));
          reset();
          return;
        }
        setOffline(true); // the search carries on at the server, so keep trying
        wait = caught.retryAfter;
      }
      timer = setTimeout(poll, wait * 1000);
    };

    poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id, reset]);

  const submit = useCallback(async (query: SearchRequest) => {
    setSubmitting(true);
    setError(null);
    try {
      const { search: created } = await createSearch(query);
      setSearch(created);
      setId(created.id);
      AsyncStorage.setItem(KEY, created.id).catch(() => {});
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setSubmitting(false);
    }
  }, []);

  return { active: id !== null, search, error, offline, submitting, submit, reset };
}
