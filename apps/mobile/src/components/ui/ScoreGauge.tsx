import { StyleSheet, Text, View } from 'react-native';
import { colors } from '../../styles/theme';

/**
 * Gauge de score 0-100 en vista pura (sin react-native-svg): 36 ticks radiales
 * (cada uno cubre 100/36 ≈ 2.8 puntos) coloreados según el score, con el
 * número al centro. Cada tick se posiciona con el truco de transform:
 * rotate(ángulo) sobre el centro + translateY(-RADIO).
 */

const TICKS = 36;
const SIZE = 180;
const RADIUS = 68;
const TICK_LENGTH = 14;

export function ScoreGauge({ score, label }: { score: number; label?: string }): JSX.Element {
  const activeTicks = Math.max(0, Math.min(TICKS, Math.round((score / 100) * TICKS)));
  const tone = score >= 70 ? colors.ok : score >= 40 ? colors.warn : colors.bad;
  const ticks = Array.from({ length: TICKS }, (_, index) => index);
  return (
    <View style={styles.wrapper} accessibilityLabel={`Score ${score} de 100${label ? `, ${label}` : ''}`}>
      <View style={styles.orbit}>
        {ticks.map((index) => {
          const deg = (index / TICKS) * 360;
          const active = index < activeTicks;
          return (
            <View
              key={index}
              style={[
                styles.tick,
                {
                  backgroundColor: active ? tone : colors.border,
                  transform: [{ rotate: `${deg}deg` }, { translateY: -(RADIUS + TICK_LENGTH / 2) }],
                },
              ]}
            />
          );
        })}
      </View>
      <View style={styles.center}>
        <Text style={[styles.score, { color: tone }]}>{score}</Text>
        {label ? <Text style={styles.label}>{label}</Text> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { width: SIZE, height: SIZE, alignItems: 'center', justifyContent: 'center' },
  orbit: { position: 'absolute', width: 0, height: 0, top: SIZE / 2, left: SIZE / 2 },
  tick: {
    position: 'absolute',
    width: 3,
    height: TICK_LENGTH,
    borderRadius: 1.5,
    left: -1.5,
    top: -TICK_LENGTH / 2,
  },
  center: { alignItems: 'center' },
  score: { fontSize: 40, fontWeight: '700' },
  label: { fontSize: 13, color: colors.textMuted, marginTop: -2 },
});
