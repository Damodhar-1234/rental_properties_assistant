import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { Search } from './api';
import { City, WINDOW_GROUPS } from './City';
import { Rise, Tap } from './motion';
import { colors } from './theme';

type Props = { search: Search | null; offline: boolean; onReset: () => void };

function useSeconds() {
  const [started] = useState(Date.now);
  const [now, setNow] = useState(started);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return Math.floor((now - started) / 1000);
}

export function Waiting({ search, offline, onReset }: Props) {
  const insets = useSafeAreaInsets();
  const seconds = useSeconds();
  const running = search?.status === 'running';
  const heading = running ? 'Checking every window' : 'Starting your search';
  return (
    <View style={[styles.screen, { paddingTop: insets.top + 72 }]}>
      <City lit={WINDOW_GROUPS} searching />
      <Rise key={heading}>
        <Text style={styles.heading} accessibilityLiveRegion="polite">
          {heading}
        </Text>
      </Rise>
      {search && <Text style={styles.place}>{search.query.location}</Text>}
      <Text style={styles.clock} aria-hidden>
        {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
      </Text>
      <Text style={styles.text}>
        {offline
          ? "Can't reach the server. We'll keep trying."
          : 'This can take a few minutes. You can leave the app and come back.'}
      </Text>
      <Tap onPress={onReset} accessibilityRole="button" style={styles.button}>
        <Text style={styles.buttonText}>Start over</Text>
      </Tap>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, paddingHorizontal: 22, gap: 10, backgroundColor: colors.skyTop },
  heading: { fontSize: 33, lineHeight: 38, fontWeight: '800', color: colors.onDark },
  place: { fontSize: 18, color: colors.window },
  clock: {
    marginTop: 14,
    fontSize: 60,
    fontWeight: '200',
    fontVariant: ['tabular-nums'],
    color: colors.onDark,
  },
  text: { fontSize: 16, lineHeight: 23, maxWidth: 320, color: colors.onDark },
  button: {
    minHeight: 46,
    marginTop: 8,
    alignSelf: 'flex-start',
    justifyContent: 'center',
    paddingHorizontal: 18,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: colors.onDarkMuted,
  },
  buttonText: { fontSize: 16, fontWeight: '600', color: colors.onDark },
});
