import { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { SearchRequest } from './api';
import { City, WINDOW_GROUPS } from './City';
import { Rise, Tap } from './motion';
import { RentSlider } from './RentSlider';
import { colors } from './theme';

const SUGGESTIONS = ['1 BHK', '2 BHK', '3 BHK', 'Pet-friendly', 'Near metro', 'Furnished', 'Parking'];

type Props = {
  onSubmit: (query: SearchRequest) => void;
  submitting: boolean;
  error: string | null;
};

const digits = (text: string) => Number(text.replace(/[^\d]/g, ''));
const rupees = (value: number) => (value ? value.toLocaleString('en-IN') : '');

export function SearchForm({ onSubmit, submitting, error }: Props) {
  const insets = useSafeAreaInsets();
  const [location, setLocation] = useState('');
  const [min, setMin] = useState(15_000);
  const [max, setMax] = useState(35_000);
  const [chosen, setChosen] = useState<string[]>([]);
  const [other, setOther] = useState('');
  const [problem, setProblem] = useState<string | null>(null);

  const located = location.trim().length >= 2;
  // The city lights up as the search takes shape.
  const lit = Math.min(1 + (located ? 2 : 0) + chosen.length, WINDOW_GROUPS);

  const toggle = (item: string) =>
    setChosen((all) => (all.includes(item) ? all.filter((x) => x !== item) : [...all, item]));

  const submit = () => {
    if (!located) return setProblem('Enter a city or neighbourhood.');
    if (!max) return setProblem('Enter your maximum monthly rent.');
    if (min > max) return setProblem('Minimum rent is higher than the maximum.');
    setProblem(null);
    const extra = other.split(',').map((x) => x.trim()).filter(Boolean);
    onSubmit({
      location: location.trim(),
      budget_min: min,
      budget_max: max,
      currency: 'INR',
      preferences: [...chosen, ...extra],
    });
  };

  const message = problem ?? error;
  return (
    <KeyboardAvoidingView
      style={styles.fill}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView
        contentContainerStyle={styles.page}
        keyboardShouldPersistTaps="handled"
        bounces={false}
      >
        <View style={[styles.hero, { height: 330 + insets.top, paddingTop: insets.top + 24 }]}>
          <City lit={lit} />
          <Rise>
            <Text style={styles.title}>Find the window{'\n'}with your light on</Text>
          </Rise>
          <Rise delay={120}>
            <Text style={styles.subtitle}>Describe it. We'll go and look.</Text>
          </Rise>
        </View>

        <View style={[styles.sheet, { paddingBottom: insets.bottom + 28 }]}>
          <Rise delay={180} style={styles.group}>
            <Text style={styles.label}>Where</Text>
            <TextInput
              style={styles.input}
              value={location}
              onChangeText={(text) => {
                setLocation(text);
                setProblem(null);
              }}
              placeholder="Indiranagar, Bangalore"
              placeholderTextColor={colors.muted}
              accessibilityLabel="Location"
              maxLength={120}
            />
          </Rise>

          <Rise delay={240} style={styles.group}>
            <Text style={styles.label}>Monthly rent (₹)</Text>
            <View style={styles.row}>
              <TextInput
                style={[styles.input, styles.rent]}
                value={rupees(min)}
                onChangeText={(text) => setMin(digits(text))}
                placeholder="0"
                placeholderTextColor={colors.muted}
                keyboardType="number-pad"
                accessibilityLabel="Minimum rent"
                maxLength={11}
              />
              <Text style={styles.to}>to</Text>
              <TextInput
                style={[styles.input, styles.rent]}
                value={rupees(max)}
                onChangeText={(text) => {
                  setMax(digits(text));
                  setProblem(null);
                }}
                placeholder="0"
                placeholderTextColor={colors.muted}
                keyboardType="number-pad"
                accessibilityLabel="Maximum rent"
                maxLength={11}
              />
            </View>
            <RentSlider
              min={min}
              max={max}
              onChange={(low, high) => {
                setMin(low);
                setMax(high);
                setProblem(null);
              }}
            />
          </Rise>

          <Rise delay={300} style={styles.group}>
            <Text style={styles.label}>What matters to you</Text>
            <View style={styles.chips}>
              {SUGGESTIONS.map((item) => {
                const selected = chosen.includes(item);
                return (
                  <Tap
                    key={item}
                    onPress={() => toggle(item)}
                    accessibilityRole="checkbox"
                    accessibilityState={{ checked: selected }}
                    aria-checked={selected}
                    style={[styles.chip, selected && styles.chipOn]}
                  >
                    <View style={[styles.pane, selected && styles.paneOn]} />
                    <Text style={[styles.chipText, selected && styles.chipTextOn]}>{item}</Text>
                  </Tap>
                );
              })}
            </View>
            <TextInput
              style={styles.input}
              value={other}
              onChangeText={setOther}
              placeholder="Anything else, separated by commas"
              placeholderTextColor={colors.muted}
              accessibilityLabel="Other preferences"
              maxLength={80}
            />
          </Rise>

          {message && (
            <Rise key={message}>
              <Text style={styles.error} accessibilityLiveRegion="polite">
                {message}
              </Text>
            </Rise>
          )}
          <Rise delay={360}>
            <Tap
              onPress={submit}
              disabled={submitting}
              accessibilityRole="button"
              style={[styles.button, submitting && styles.dim]}
            >
              <Text style={styles.buttonText}>{submitting ? 'Sending…' : 'Search rentals'}</Text>
            </Tap>
          </Rise>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  page: { flexGrow: 1 },
  hero: { paddingHorizontal: 22, gap: 8 },
  title: { fontSize: 30, lineHeight: 36, fontWeight: '800', color: colors.onDark },
  subtitle: { fontSize: 16, lineHeight: 22, color: colors.onDarkMuted },
  sheet: { flex: 1, padding: 22, gap: 22, backgroundColor: colors.background },
  group: { gap: 10 },
  label: { fontSize: 16, fontWeight: '700', color: colors.text },
  input: {
    minHeight: 52,
    paddingHorizontal: 16,
    fontSize: 17,
    color: colors.text,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 12,
  },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  rent: { flex: 1, minWidth: 0, fontSize: 22, fontWeight: '700' },
  to: { fontSize: 16, color: colors.muted },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: {
    minHeight: 46,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 9,
    paddingHorizontal: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.card,
  },
  chipOn: { backgroundColor: colors.near, borderColor: colors.near },
  pane: { width: 10, height: 13, borderRadius: 2, backgroundColor: colors.border },
  paneOn: { backgroundColor: colors.window },
  chipText: { fontSize: 16, color: colors.text },
  chipTextOn: { color: colors.onDark },
  error: { fontSize: 16, color: colors.danger },
  button: {
    minHeight: 58,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 14,
    backgroundColor: colors.accent,
  },
  buttonText: { fontSize: 18, fontWeight: '700', color: colors.onDark },
  dim: { opacity: 0.6 },
});
