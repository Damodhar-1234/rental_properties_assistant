import { StatusBar } from 'expo-status-bar';
import { StyleSheet, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { Results } from './src/Results';
import { SearchForm } from './src/SearchForm';
import { colors } from './src/theme';
import { useSearch } from './src/useSearch';
import { Waiting } from './src/Waiting';

export default function App() {
  const { active, search, error, offline, submitting, submit, reset } = useSearch();
  return (
    <SafeAreaProvider style={styles.backdrop}>
      <StatusBar style="light" />
      <View style={styles.screen}>
        {!active ? (
          <SearchForm onSubmit={submit} submitting={submitting} error={error} />
        ) : search?.status === 'succeeded' ? (
          <Results search={search} onReset={reset} />
        ) : (
          <Waiting search={search} offline={offline} onReset={reset} />
        )}
      </View>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  backdrop: { backgroundColor: colors.skyTop },
  // On tablets and desktops the app stays a readable column.
  screen: {
    flex: 1,
    width: '100%',
    maxWidth: 440,
    alignSelf: 'center',
    backgroundColor: colors.background,
  },
});
