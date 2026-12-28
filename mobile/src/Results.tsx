import { useMemo, useState } from 'react';
import { FlatList, Linking, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { Listing, Search } from './api';
import { City, WINDOW_GROUPS } from './City';
import { MatchRing } from './MatchRing';
import { Rise, Tap } from './motion';
import { colors } from './theme';

type Item = Listing & { key: string };
type Sort = 'match' | 'rent';

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`;

function rent(value: number | null, currency: string) {
  if (value === null) return 'Rent not stated';
  const symbol = currency === 'INR' ? '₹' : `${currency} `;
  return `${symbol}${value.toLocaleString(currency === 'INR' ? 'en-IN' : undefined)}`;
}

function Points({ mark, color, items }: { mark: string; color: string; items: string[] }) {
  return items.map((text, index) => (
    <View key={index} style={styles.point}>
      <Text style={[styles.mark, { color }]}>{mark}</Text>
      <Text style={[styles.body, styles.flex]}>{text}</Text>
    </View>
  ));
}

type CardProps = { item: Item; index: number; currency: string; open: boolean; onToggle: () => void };

function Card({ item, index, currency, open, onToggle }: CardProps) {
  const delay = Math.min(index, 5) * 90;
  const facts = [
    item.bedrooms !== null && plural(item.bedrooms, 'bed'),
    item.bathrooms !== null && plural(item.bathrooms, 'bath'),
    item.area_sqft !== null && `${item.area_sqft.toLocaleString('en-IN')} sq ft`,
  ].filter(Boolean);
  const url = item.source_url;
  return (
    <Rise delay={delay} style={[styles.card, item.recommended && styles.cardTop]}>
      <Tap
        onPress={onToggle}
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        accessibilityHint="Shows or hides the details"
        style={styles.head}
      >
        <View style={styles.flex}>
          {item.recommended && <Text style={styles.badge}>Top pick</Text>}
          <Text style={styles.rent}>
            {rent(item.monthly_rent, currency)}
            {item.monthly_rent !== null && <Text style={styles.per}> a month</Text>}
          </Text>
          <Text style={styles.name}>{item.title}</Text>
          {item.address && <Text style={styles.muted}>{item.address}</Text>}
          {facts.length > 0 && <Text style={styles.facts}>{facts.join(', ')}</Text>}
        </View>
        <MatchRing score={item.score} delay={delay} />
      </Tap>
      {open && (
        <Rise style={styles.details}>
          {item.recommended && item.recommendation_reason && (
            <Text style={styles.reason}>{item.recommendation_reason}</Text>
          )}
          <Points mark="+" color={colors.skyMid} items={item.pros} />
          <Points mark="−" color={colors.danger} items={item.cons} />
          {item.amenities.length > 0 && (
            <Text style={styles.muted}>Has: {item.amenities.join(', ')}</Text>
          )}
          {item.pet_policy && <Text style={styles.muted}>Pets: {item.pet_policy}</Text>}
          {url && (
            <Tap
              onPress={() => Linking.openURL(url).catch(() => {})}
              accessibilityRole="link"
              style={styles.link}
            >
              <Text style={styles.linkText}>View listing</Text>
            </Tap>
          )}
        </Rise>
      )}
    </Rise>
  );
}

export function Results({ search, onReset }: { search: Search; onReset: () => void }) {
  const insets = useSafeAreaInsets();
  const [sort, setSort] = useState<Sort>('match');
  const [openKey, setOpenKey] = useState<string | null>(null);

  const items = useMemo(() => {
    const all: Item[] = (search.result?.listings ?? []).map((x, i) => ({ ...x, key: String(i) }));
    return all.sort((a, b) =>
      sort === 'rent'
        ? (a.monthly_rent ?? Infinity) - (b.monthly_rent ?? Infinity) || b.score - a.score
        : Number(b.recommended) - Number(a.recommended) || b.score - a.score,
    );
  }, [search.result, sort]);
  // The best match starts open, so people see that cards expand.
  const open = openKey ?? items[0]?.key;

  return (
    <FlatList
      data={items}
      extraData={open}
      keyExtractor={(item) => `${sort}-${item.key}`}
      contentContainerStyle={{ paddingBottom: insets.bottom + 28 }}
      ItemSeparatorComponent={Gap}
      renderItem={({ item, index }) => (
        <Card
          item={item}
          index={index}
          currency={search.query.currency}
          open={open === item.key}
          onToggle={() => setOpenKey(open === item.key ? '' : item.key)}
        />
      )}
      ListHeaderComponent={
        <View style={styles.top}>
          <View style={[styles.hero, { height: 280 + insets.top, paddingTop: insets.top + 16 }]}>
            <City lit={WINDOW_GROUPS} />
            <Rise>
              <Text style={styles.title}>
                {items.length ? `${plural(items.length, 'home')} found` : 'No homes found'}
              </Text>
              <Text style={styles.place}>{search.query.location}</Text>
            </Rise>
          </View>
          <View style={styles.intro}>
            <Text style={styles.summary}>{search.result?.summary}</Text>
            <View style={styles.actions}>
              {items.length > 1 &&
                (['match', 'rent'] as const).map((value) => (
                  <Tap
                    key={value}
                    onPress={() => {
                      setSort(value);
                      setOpenKey(null);
                    }}
                    accessibilityRole="button"
                    accessibilityState={{ selected: sort === value }}
                    style={[styles.pill, sort === value && styles.pillOn]}
                  >
                    <Text style={[styles.pillText, sort === value && styles.pillTextOn]}>
                      {value === 'match' ? 'Best match' : 'Lowest rent'}
                    </Text>
                  </Tap>
                ))}
              <Tap onPress={onReset} accessibilityRole="button" style={styles.again}>
                <Text style={styles.linkText}>New search</Text>
              </Tap>
            </View>
          </View>
        </View>
      }
      ListEmptyComponent={
        <Text style={[styles.muted, styles.empty]}>
          Try a wider budget or fewer preferences.
        </Text>
      }
    />
  );
}

const Gap = () => <View style={styles.gap} />;

const styles = StyleSheet.create({
  flex: { flex: 1 },
  gap: { height: 14 },
  top: { marginBottom: 16 },
  hero: { paddingHorizontal: 22 },
  title: { fontSize: 33, lineHeight: 38, fontWeight: '800', color: colors.onDark },
  place: { paddingRight: 90, fontSize: 18, lineHeight: 26, color: colors.window },
  intro: { padding: 22, paddingBottom: 4, gap: 14 },
  summary: { fontSize: 17, lineHeight: 25, color: colors.text },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  pill: {
    minHeight: 44,
    justifyContent: 'center',
    paddingHorizontal: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.card,
  },
  pillOn: { backgroundColor: colors.near, borderColor: colors.near },
  pillText: { fontSize: 15, color: colors.text },
  pillTextOn: { color: colors.onDark },
  again: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 6 },
  empty: { paddingHorizontal: 22 },
  card: {
    marginHorizontal: 16,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.card,
  },
  cardTop: { borderWidth: 2, borderColor: colors.accent },
  head: { flexDirection: 'row', gap: 12, padding: 16 },
  badge: {
    alignSelf: 'flex-start',
    marginBottom: 6,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    overflow: 'hidden',
    fontSize: 13,
    fontWeight: '700',
    color: colors.near,
    backgroundColor: colors.window,
  },
  rent: { fontSize: 25, fontWeight: '800', color: colors.text },
  per: { fontSize: 15, fontWeight: '400', color: colors.muted },
  name: { marginTop: 2, fontSize: 17, fontWeight: '600', color: colors.text },
  muted: { fontSize: 15, lineHeight: 22, color: colors.muted },
  facts: { marginTop: 4, fontSize: 15, color: colors.text },
  details: { gap: 8, paddingHorizontal: 16, paddingBottom: 16 },
  reason: {
    padding: 12,
    borderRadius: 10,
    overflow: 'hidden',
    fontSize: 15,
    lineHeight: 22,
    color: colors.text,
    backgroundColor: colors.accentSoft,
  },
  point: { flexDirection: 'row', gap: 8 },
  mark: { width: 12, fontSize: 17, lineHeight: 22, fontWeight: '800' },
  body: { fontSize: 15, lineHeight: 22, color: colors.text },
  link: {
    minHeight: 46,
    marginTop: 4,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 12,
    backgroundColor: colors.accentSoft,
  },
  linkText: { fontSize: 16, fontWeight: '700', color: colors.accent },
});
