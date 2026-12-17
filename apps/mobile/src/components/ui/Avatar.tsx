import { StyleSheet, Text, View } from 'react-native';

/** Avatar con tono derivado del username (hash → hue), como en el web. */

function hueFromName(name: string): number {
  let hash = 0;
  for (let i = 0; i < name.length; i += 1) {
    hash = (hash * 31 + name.charCodeAt(i)) >>> 0;
  }
  return hash % 360;
}

export function Avatar({ username, size = 36 }: { username: string; size?: number }): JSX.Element {
  const hue = hueFromName(username);
  const initial = username.charAt(0).toUpperCase();
  return (
    <View
      style={[
        styles.avatar,
        {
          width: size,
          height: size,
          borderRadius: size / 2,
          backgroundColor: `hsl(${hue}, 55%, 45%)`,
        },
      ]}
      accessibilityLabel={`Avatar de ${username}`}
    >
      <Text style={[styles.initial, { fontSize: Math.max(12, size * 0.42) }]}>{initial}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  avatar: { alignItems: 'center', justifyContent: 'center' },
  initial: { color: '#ffffff', fontWeight: '700' },
});
